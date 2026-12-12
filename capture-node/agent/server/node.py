"""Node: hardware owners, locks, preconditions and relay sequencing."""

import asyncio
import logging

from .. import errors
from ..camera.manager import CameraManager
from ..errors import CommandError
from ..hw import relay as relay_module
from ..staging.datasets import Staging
from ..motion.controller import AXES, MotionController
from ..motion.link import SerialLink


log = logging.getLogger("mfdig.node")


class Node:
    def __init__(self, config, relay=None, camera=None, link_factory=SerialLink):
        self.config = config
        self._listeners = []
        self.relay = relay or relay_module.create(config.relay)
        self.motion = MotionController(config, emit=self.emit, link_factory=link_factory)
        self.camera = camera or CameraManager(config, z_source=self._planned_z)
        self.locks = {name: asyncio.Lock() for name in ("power", "motion", "camera")}
        self.telemetry = None
        self.supervisor = None
        if config.supervisor is not None:
            from ..supervisor.supervisor import Supervisor

            self.supervisor = Supervisor(self)
        self.job = None             # the current or last job (agent.job.runner.JobRunner)
        self.staging = None
        if config.job is not None:
            self.staging = Staging(config.staging_dir)
            # A dataset left in active/ by an agent that stopped mid-job (DN-MFDIG-16 11).
            for dataset_id in self.staging.recover():
                log.warning("dataset %s was in active/ at start: moved to incomplete/ as interrupted", dataset_id)

    @property
    def job_active(self):
        """A job is preparing, capturing or paused: it owns motion, the camera and the light."""
        return self.job is not None and self.job.active

    @property
    def job_running(self):
        return self.job is not None and self.job.state in ("preparing", "capturing")

    def _planned_z(self):
        return (self.motion.planned or {}).get("z", 0.0)

    # --------------------------------------------------------------- events

    def add_listener(self, listener):
        self._listeners.append(listener)

    def remove_listener(self, listener):
        if listener in self._listeners:
            self._listeners.remove(listener)

    def start_telemetry(self, path):
        """Append every node event to path (telemetry.jsonl) until stop_telemetry."""
        from ..supervisor.telemetry import TelemetryLog

        self.stop_telemetry()
        self.telemetry = TelemetryLog(path)
        self.add_listener(self.telemetry)

    def stop_telemetry(self):
        if self.telemetry is not None:
            self.remove_listener(self.telemetry)
            self.telemetry.close()
            self.telemetry = None

    def emit(self, name, data):
        for listener in list(self._listeners):
            listener(name, data)

    # --------------------------------------------------------- preconditions

    def check(self, requirement):
        if requirement == "relay_on" and not self.relay.energized:
            raise CommandError(errors.RELAY_OFF, "the controller relay is off; run relay.on")
        if requirement == "controller_ready" and not self.motion.connected:
            raise CommandError(errors.CONTROLLER_NOT_READY, "the controller is not connected")
        if requirement == "not_faulted" and self.motion.fault:
            raise CommandError(errors.FAULTED, "a controller fault is latched; home or cycle the relay",
                               fault=self.motion.fault)
        if requirement == "homed" and set(AXES) - self.motion.homed:
            raise CommandError(errors.NOT_HOMED, "home the machine first (motion.home)")
        if requirement == "no_job" and self.job_active:
            raise CommandError(errors.JOB_ACTIVE, f"job {self.job.job['job_id']} is {self.job.state} and owns motion, "
                               "the camera and the light; use job.pause, job.resume or job.abort",
                               job_id=self.job.job["job_id"], state=self.job.state)

    # ----------------------------------------------------------------- relay

    def relay_status(self):
        return {"on": self.relay.energized, "controller_connected": self.motion.connected}

    async def relay_on(self):
        """Energize the relay, wait for boot, open serial and initialize."""
        if self.relay.energized and self.motion.connected:
            return self.relay_status()
        if not self.relay.energized:
            self.relay.set(True)
            log.info("relay energized; waiting %.1f s for the controller to boot", self.config.relay.boot_delay_s)
            self.emit("relay", {"on": True})
            await asyncio.sleep(self.config.relay.boot_delay_s)
        try:
            await self.motion.connect()
            if self.supervisor is not None:
                await self.supervisor.start()
        except BaseException:
            log.error("controller did not come up; dropping the relay")
            if self.supervisor is not None:
                self.supervisor.stop()
            await self.motion.disconnect("relay on failed")
            self.relay.set(False)
            self.emit("relay", {"on": False})
            self.emit("power", {"on": False, "cause": "relay_on_failed"})
            raise
        return self.relay_status()

    async def relay_off(self, reason="relay off", keep_fault=False, cause=None, **details):
        """Close serial first, then drop the relay. Clears homed and, unless
        keep_fault is true, the latched fault. A power event names the cause
        (DN-MFDIG-16 10); details go with it."""
        if self.supervisor is not None:
            self.supervisor.stop()
        await self.motion.disconnect(reason, keep_fault=keep_fault)
        if self.relay.energized:
            self.relay.set(False)
            log.info("relay de-energized (%s)", cause or reason)
            self.emit("relay", {"on": False})
            self.emit("power", {"on": False, "cause": cause or reason, **details})
        return self.relay_status()

    # ----------------------------------------------------------------- light

    async def light_off(self, state="off", level=None, reason="light off requested"):
        """Turn the backlight off without the motion lock (DN-MFDIG-16 9.4).

        The off line queues behind any line in flight, including a lost-reply
        recovery, and must be acknowledged within light_off_timeout_s. A fault
        latched meanwhile fails the queued line before it is sent, so it is
        queued again. If it is not acknowledged in time, or the controller is
        gone, the relay drops, which removes the light's power, and
        LIGHT_OFF_TIMEOUT is latched.
        """
        loop = asyncio.get_running_loop()
        timeout = self.config.controller.light_off_timeout_s
        deadline = loop.time() + timeout
        why = f"not acknowledged within {timeout:g} s"
        while self.motion.connected:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                result = await asyncio.wait_for(self.motion.set_output("backlight", state=state, level=level),
                                                remaining)
            except TimeoutError:
                break
            except CommandError as error:
                if error.code in (errors.INVALID_PARAMS, errors.UNKNOWN_OUTPUT):
                    raise
                if error.code == errors.CONTROLLER_ERROR:
                    why = f"rejected by the controller: {error.message}"
                    break
                log.warning("backlight off failed (%s: %s); sending it again", error.code, error.message)
                await asyncio.sleep(self.config.controller.status_poll_s)
            else:
                if self.supervisor is not None:
                    self.supervisor.light_is_off(reason)
                return result
        else:
            why = "the controller is not connected"
        message = f"backlight off {why}; relay dropped to cut the light's power"
        log.error("%s", message)
        self.motion.latch(errors.LIGHT_OFF_TIMEOUT, message)
        await self.relay_off("light-off timeout", keep_fault=True, cause="light_off_timeout",
                             code=errors.LIGHT_OFF_TIMEOUT, message=message)
        raise CommandError(errors.LIGHT_OFF_TIMEOUT, message)

    # ------------------------------------------------------------- lifecycle

    async def shutdown(self):
        try:
            if self.job is not None:
                await self.job.interrupt("the agent is shutting down")
            await self.relay_off("shutdown")
        finally:
            self.stop_telemetry()
            await self.camera.shutdown()
            self.relay.close()

    def status(self):
        return {
            "node_id": self.config.node_id,
            "relay": self.relay_status(),
            "motion": self.motion.snapshot(),
            "camera": self.camera.status(),
            "supervisor": None if self.supervisor is None else self.supervisor.status(),
            "job": None if self.job is None else self.job.status(),
        }
