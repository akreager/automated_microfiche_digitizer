"""The supervisor on the node: it feeds the core (core.py) with readings,
requests and time, and carries out what the core decides (DN-MFDIG-16 9).

It runs while the relay is on. It is the only code that switches the light
and the blower: io.backlight and io.output name=led_fan are requests to it.
It never takes the motion lock: blower, report and query lines queue behind
whatever line is in flight, and every light-off goes through Node.light_off,
which drops the relay if the off line is not acknowledged in time (9.4).
"""

import asyncio
import logging

from .. import errors
from ..errors import CommandError
from ..nodeconfig import BLOWER_OUTPUT, LIGHT_OUTPUT, OUTPUT_LEVEL_MAX
from .core import Core


log = logging.getLogger("mfdig.supervisor")


class Supervisor:
    def __init__(self, node, clock=None):
        self.node = node
        self.config = node.config.supervisor
        self.core = Core(node.config)
        self._clock = clock
        self._tasks = set()
        self._ticker = None
        self._kick_timer = None
        self._light_off_task = None
        self._light_off_spawned = None
        self._seen_capture = None
        node.add_listener(self._on_event)
        node.motion.temperature_listener = self._on_reading

    def now(self):
        return self._clock() if self._clock is not None else asyncio.get_running_loop().time()

    @property
    def motion(self):
        return self.node.motion

    # ------------------------------------------------------------ lifecycle

    async def start(self):
        """Called by Node.relay_on once the controller is connected. Starts the
        TH0 reports and reads TH0 once, so a reading is in when relay.on returns."""
        self.core.start(self.now())
        self._seen_capture = self.node.camera.last_capture
        self._ticker = asyncio.create_task(self._tick_loop(), name="supervisor")
        await self.motion.report_temperature(self.config.report_interval_s)
        await self.motion.query_temperature()
        blower = self.config.blower
        log.info("supervising: TH0 %s C, every %g s; setpoint %g C, kp %g, ti %g s, blower %d..255",
                 self.core.th0, self.config.report_interval_s, blower.setpoint_c, blower.kp, blower.ti_s,
                 blower.min_level)

    def stop(self):
        """The relay is going off: nothing to supervise until it comes back.
        Lines still waiting are cancelled, except the task that is dropping
        the relay, which may be this supervisor's own."""
        self.core.stop()
        for handle in (self._ticker, self._kick_timer):
            if handle is not None:
                handle.cancel()
        self._ticker = self._kick_timer = None
        current = asyncio.current_task()
        for task in list(self._tasks):
            if task is not current:
                task.cancel()

    def status(self):
        status = self.core.status(self.now())
        blower = self.config.blower
        status["config"] = {
            "report_interval_s": self.config.report_interval_s,
            "ceiling_c": self.config.ceiling_c,
            "blower": {key: getattr(blower, key) for key in blower.__dataclass_fields__},
        }
        return status

    # ---------------------------------------------------------------- inputs

    def _on_reading(self, th0):
        self._carry(self.core.reading(self.now(), th0))

    def _on_event(self, name, data):
        if name == "alarm":
            code = data.get("code")
            if code != errors.LIGHT_OFF_TIMEOUT and self.motion.connected:
                self._carry(self.core.fault(self.now(), code))
        elif name == "disconnected" and self.node.relay.energized:
            # Serial link lost with the relay on: the node can no longer switch
            # the light, so the relay drops (9.5). The controller latched DISCONNECTED.
            self.core.tripped = "serial_lost"
            self._spawn(self._drop(None, "serial_lost", f"serial link lost: {data.get('reason')}", {}))

    async def _tick_loop(self):
        while True:
            await asyncio.sleep(self.config.tick_s)
            capture = self.node.camera.last_capture
            if capture is not self._seen_capture:
                self._seen_capture = capture
                self.core.capture(self.now())
            self._carry(self.core.tick(self.now()))

    def link_activity(self, busy):
        was_up = self.core.link_up
        self.core.link_activity(self.now(), busy)
        if not was_up:
            self.node.emit("link", {"up": True})

    def link_lost(self, reason, stop_motion=False):
        if self.core.link_up:
            log.warning("server link lost: %s", reason)
        self._carry(self.core.link_lost(self.now(), reason, stop_motion=stop_motion))

    def hold_light(self, held):
        """A job holds the light while it prepares and captures: light_idle_s
        does not apply (DN-MFDIG-16 9.4). Every other light-off rule does."""
        self.core.light_held = held

    def light_off(self, reason):
        """Switch the light off now, without the motion lock or the step in
        flight (a job's pause, JO-19). Returns the light-off task, which drops
        the relay if the off line is not acknowledged in time; None if the
        light was off."""
        self._light_off_spawned = None
        self._carry(self.core.light_off(self.now(), reason))
        return self._light_off_spawned

    def light_is_off(self, reason):
        """Node.light_off acknowledged an off line."""
        self._carry([action for action in self.core.light_off(self.now(), reason) if action.kind != "light_off"])

    # -------------------------------------------------------------- requests

    async def light_on(self, state=None, level=None):
        """io.backlight on or a level above 0, under the motion lock: the
        blower is set first, then the light."""
        if state is not None:
            level = self.node.config.controller.outputs[LIGHT_OUTPUT].on_level
            if state != "on" or level is None:
                raise CommandError(errors.UNKNOWN_OUTPUT, f"output '{LIGHT_OUTPUT}' has no on_level for '{state}'")
        if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= OUTPUT_LEVEL_MAX:
            raise CommandError(errors.INVALID_PARAMS, f"level must be from 1 to {OUTPUT_LEVEL_MAX}", param="level")
        actions = self.core.light_request(self.now(), level)
        try:
            for action in actions:
                await self.motion.set_output(BLOWER_OUTPUT, level=action.args[0])
            self._arm_kick()
            result = await self.motion.set_output(LIGHT_OUTPUT, level=level)
        except BaseException:
            # The light may be on: switch it off through the usual path.
            self._spawn(self._light_off("light-on failed"))
            raise
        result["blower"] = self.core.blower.level
        log.info("light on at %d; blower %d", level, self.core.blower.level)
        return result

    async def blower_request(self, state=None, level=None):
        """io.output name=led_fan: raise the blower, never below the supervisor's level."""
        if (state is None) == (level is None):
            raise CommandError(errors.INVALID_PARAMS, "give exactly one of state or level")
        if state is not None:
            output = self.node.config.controller.outputs[BLOWER_OUTPUT]
            if state not in ("on", "off"):
                raise CommandError(errors.UNKNOWN_OUTPUT, f"output '{BLOWER_OUTPUT}' has no '{state}' state")
            level = output.on_level or OUTPUT_LEVEL_MAX if state == "on" else 0
        if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= OUTPUT_LEVEL_MAX:
            raise CommandError(errors.INVALID_PARAMS, f"level must be from 0 to {OUTPUT_LEVEL_MAX}", param="level")
        actions = self.core.blower_request(self.now(), level)
        result = {"output": BLOWER_OUTPUT, "requested": level, "sent": [], "reply": []}
        for action in actions:
            sent = await self.motion.set_output(BLOWER_OUTPUT, level=action.args[0])
            result["sent"] += sent["sent"]
            result["reply"] += sent["reply"]
        level = self.core.blower.level
        result.update(level=level, state="on" if level else "off")
        return result

    # --------------------------------------------------------------- actions

    def _spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._done)
        return task

    def _done(self, task):
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            error = task.exception()
            if isinstance(error, CommandError):
                log.warning("supervisor line failed: %s: %s", error.code, error.message)
            else:
                log.error("supervisor task failed", exc_info=error)

    def _carry(self, actions):
        """Carry out the core's actions in order. A light-off and the blower
        change after it run in one task, so the off line goes first."""
        pending = list(actions)
        while pending:
            action = pending.pop(0)
            kind = action.kind
            if kind == "thermal":
                self.node.emit("thermal", action.args[0])
            elif kind == "light_off":
                then = [a for a in pending if a.kind == "blower"]
                pending = [a for a in pending if a.kind != "blower"]
                self._light_off_spawned = self._spawn(self._light_off(action.args[0], then))
            elif kind == "blower":
                self._spawn(self.motion.set_output(BLOWER_OUTPUT, level=action.args[0]))
                self._arm_kick()
            elif kind == "query":
                self._spawn(self.motion.query_temperature())
            elif kind == "report":
                self._spawn(self.motion.report_temperature(action.args[0]))
            elif kind == "stop":
                # A running job stops itself after the move in flight, which
                # keeps position trusted (DN-MFDIG-16 11); M410 would not.
                if self.motion.moving and not self.node.job_running:
                    self._spawn(self.motion.stop(action.args[0]))
            elif kind == "link_lost":
                self.node.emit("link", {"up": False, "reason": action.args[0]})
                if self.node.job is not None:
                    self.node.job.link_lost(action.args[0])
            elif kind == "drop":
                self._spawn(self._drop(*action.args))

    async def _light_off(self, reason, then=()):
        if self._light_off_task is not None and not self._light_off_task.done():
            await asyncio.shield(self._light_off_task)
        elif self.motion.connected and self.node.relay.energized:
            log.warning("light off: %s", reason)
            self._light_off_task = asyncio.current_task()
            await self.node.light_off(reason=reason)
        for action in then:
            if self.motion.connected:
                await self.motion.set_output(BLOWER_OUTPUT, level=action.args[0])
                self._arm_kick()

    def _arm_kick(self):
        """Evaluate the blower again when its start kick ends (JO-20)."""
        kick_until = self.core.blower.kick_until
        if kick_until is None or (self._kick_timer is not None and not self._kick_timer.cancelled()
                                  and self._kick_timer.when() >= asyncio.get_running_loop().time()):
            return
        delay = max(kick_until - self.now(), 0) + 0.001
        self._kick_timer = asyncio.get_running_loop().call_later(delay, self._kick)

    def _kick(self):
        self._kick_timer = None
        self._carry(self.core.tick(self.now()))

    async def _drop(self, code, cause, message, details):
        """Drop the relay, which removes power from the light, blower and motors,
        and latch the cause. The node never restores power by itself (9.5)."""
        log.error("%s; dropping the relay", message)
        if code is not None:
            self.motion.latch(code, message, **details)
        await self.node.relay_off(cause, keep_fault=True, cause=cause, code=code or errors.DISCONNECTED,
                                  message=message, **details)
