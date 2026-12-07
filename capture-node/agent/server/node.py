"""Node: hardware owners, locks, preconditions and relay sequencing."""

import asyncio
import logging

from .. import errors
from ..camera.manager import CameraManager
from ..errors import CommandError
from ..hw import relay as relay_module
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

    def _planned_z(self):
        return (self.motion.planned or {}).get("z", 0.0)

    # --------------------------------------------------------------- events

    def add_listener(self, listener):
        self._listeners.append(listener)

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
        except BaseException:
            log.error("controller did not come up; dropping the relay")
            self.relay.set(False)
            self.emit("relay", {"on": False})
            raise
        return self.relay_status()

    async def relay_off(self, reason="relay off", keep_fault=False):
        """Close serial first, then drop the relay. Clears homed and, unless
        keep_fault is true, the latched fault."""
        await self.motion.disconnect(reason, keep_fault=keep_fault)
        if self.relay.energized:
            self.relay.set(False)
            log.info("relay de-energized")
            self.emit("relay", {"on": False})
        return self.relay_status()

    # ----------------------------------------------------------------- light

    async def light_off(self, state="off", level=None):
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
                return await asyncio.wait_for(self.motion.set_output("backlight", state=state, level=level),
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
            why = "the controller is not connected"
        message = f"backlight off {why}; relay dropped to cut the light's power"
        log.error("%s", message)
        self.motion.latch(errors.LIGHT_OFF_TIMEOUT, message)
        await self.relay_off("light-off timeout", keep_fault=True)
        raise CommandError(errors.LIGHT_OFF_TIMEOUT, message)

    # ------------------------------------------------------------- lifecycle

    async def shutdown(self):
        try:
            await self.relay_off()
        finally:
            await self.camera.shutdown()
            self.relay.close()

    def status(self):
        return {
            "node_id": self.config.node_id,
            "relay": self.relay_status(),
            "motion": self.motion.snapshot(),
            "camera": self.camera.status(),
        }
