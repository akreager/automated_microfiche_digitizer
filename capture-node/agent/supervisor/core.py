"""The supervisor's rules, with no I/O and no clock of its own (DN-MFDIG-16 9).

Every method takes the time t in seconds and returns a list of Actions for
the adapter (supervisor.py) to carry out, in order. Tests drive it with
simulated time: the 30 s runaway slope, the stale-sensor intervals and the
link timeout run in milliseconds.

Actions:
  ("report", interval_s)     start TH0 reports (M155 S<n>)
  ("query",)                 ask for a reading now (M105)
  ("blower", level)          set the blower (M106 P0 S<level>, or off)
  ("light_off", reason)      turn the light off without the motion lock (9.4)
  ("stop", reason)           stop motion
  ("drop", code, cause, message, details)   drop the relay and latch code
  ("thermal", data)          emit a thermal event
  ("link_lost", reason)      the server link was lost: a running job pauses
"""

from collections import deque
from dataclasses import dataclass

from .. import errors
from ..errors import CommandError
from .blower import LEVEL_MAX, Blower


@dataclass(frozen=True)
class Action:
    kind: str
    args: tuple = ()

    def __getitem__(self, index):
        return (self.kind, *self.args)[index]


def runaway(config, th0, earlier, blower_level):
    """The operator's rule (D2): blower commanded 255, TH0 at or above
    runaway_c, and at least runaway_rise_c above its value runaway_window_s
    earlier. earlier is None when no reading is that old."""
    return (blower_level >= LEVEL_MAX and th0 >= config.runaway_c and earlier is not None
            and th0 - earlier >= config.runaway_rise_c)


def ceiling(config, th0):
    """The proposed absolute ceiling, when the operator enables it (9.5)."""
    return config.ceiling_c is not None and th0 >= config.ceiling_c


class Core:
    def __init__(self, config):
        self.config = config.supervisor
        self.job = config.job
        self.blower = Blower(self.config.blower)
        self.reset()

    # ------------------------------------------------------------- state

    def reset(self):
        """Not running: the relay is off, so the light and blower have no power."""
        self.running = False
        self.blower.reset()
        self.light = False
        self.light_level = 0
        self.light_held = False     # a job holds the light: no light_idle_s rule (9.4)
        self.light_off_reason = None
        self.light_off_code = None  # the error code of a light-off a fault caused, else None
        self.th0 = None
        self.th0_at = None
        self.started_at = None
        self.readings = deque()     # (t, th0), the last runaway_window_s and a little more
        self.stale_at = None        # when the stale rule acted, until a reading arrives
        self.link_up = False
        self.link_busy = False      # the session holder has a request in flight
        self.link_heard = None
        self.last_capture = None
        self.tripped = None         # the cause of a relay drop this core decided

    @property
    def interval(self):
        return self.config.report_interval_s

    def th0_fresh(self, t):
        return self.th0_at is not None and self.stale_at is None and \
            t - self.th0_at <= self.config.stale_reports * self.interval

    def status(self, t):
        blower = self.blower
        return {
            "running": self.running,
            "th0": self.th0,
            "th0_age_s": None if self.th0_at is None else round(t - self.th0_at, 3),
            "stale": self.stale_at is not None,
            "light": {"on": self.light, "level": self.light_level},
            "blower": {"level": blower.level, "requested": blower.requested, "cooling": blower.cooling,
                       "integral": None if blower.integral is None else round(blower.integral, 2)},
            "link": {"up": self.link_up, "busy": self.link_busy,
                     "idle_s": None if self.link_heard is None else round(t - self.link_heard, 3)},
            "tripped": self.tripped,
        }

    # ---------------------------------------------------------- lifecycle

    def start(self, t):
        """The controller is up behind an energized relay."""
        self.reset()
        self.running = True
        self.started_at = t
        return [Action("report", (self.interval,)), Action("query")]

    def stop(self):
        """The relay dropped: nothing more to supervise until it comes back."""
        tripped = self.tripped
        self.reset()
        self.tripped = tripped

    # ----------------------------------------------------------- readings

    def reading(self, t, th0):
        if not self.running:
            return []
        self.th0, self.th0_at, self.stale_at = th0, t, None
        self.readings.append((t, th0))
        keep = self.config.runaway_window_s + 2 * self.interval
        while len(self.readings) > 1 and self.readings[1][0] <= t - keep:
            self.readings.popleft()
        earlier = next((value for at, value in reversed(self.readings)
                        if at <= t - self.config.runaway_window_s), None)
        details = {"th0": th0, "blower_level": self.blower.level}
        if ceiling(self.config, th0):
            return self._drop(errors.THERMAL_RUNAWAY, "thermal_ceiling",
                              f"TH0 {th0:.2f} C reached the {self.config.ceiling_c:g} C ceiling", details)
        if runaway(self.config, th0, earlier, self.blower.level):
            details["th0_earlier"] = earlier
            return self._drop(errors.THERMAL_RUNAWAY, "thermal_runaway",
                              f"thermal runaway: TH0 {th0:.2f} C with the blower at 255, up "
                              f"{th0 - earlier:.2f} C in {self.config.runaway_window_s:g} s", details)
        actions = self._blower(t)
        decision = self._decision
        actions.append(Action("thermal", ({
            "th0": th0,
            "setpoint": self.config.blower.setpoint_c,
            "error": None if decision.error is None else round(decision.error, 2),
            "level": decision.level,
            "output": round(decision.output, 1),
            "limit": decision.limit,
            "saturated": decision.saturated,
            "mode": decision.mode,
            "light": self.light,
            "light_level": self.light_level,
        },)))
        return actions

    def _blower(self, t, at_once=False):
        self._decision = decision = self.blower.update(t, self.th0, self.light, at_once=at_once)
        return [Action("blower", (decision.level,))] if decision.send else []

    def _drop(self, code, cause, message, details):
        self.tripped = cause
        self.running = False
        return [Action("drop", (code, cause, message, details))]

    # -------------------------------------------------------------- timers

    def tick(self, t):
        if not self.running:
            return []
        actions = []
        if self.blower.kick_until is not None and t >= self.blower.kick_until:
            actions += self._blower(t)
        since = self.th0_at if self.th0_at is not None else self.started_at
        stale_after = self.config.stale_reports * self.interval
        if self.stale_at is None and t - since > stale_after:
            # Light off, blower 255, query with M105 (9.5).
            self.stale_at = t
            if self.light:
                self.light, self.light_level = False, 0
                self.light_off_reason = f"no TH0 reading for {t - since:.1f} s"
                self.light_off_code = errors.THERMAL_SENSOR
                actions.append(Action("light_off", (self.light_off_reason,)))
            self.blower.force(t, LEVEL_MAX)
            actions += [Action("blower", (LEVEL_MAX,)), Action("query")]
        elif self.stale_at is not None and t - self.stale_at > self.config.stale_query_s:
            age = None if self.th0_at is None else round(t - self.th0_at, 1)
            return actions + self._drop(
                errors.THERMAL_SENSOR, "thermal_sensor",
                f"no TH0 reading for {t - since:.1f} s, nor within {self.config.stale_query_s:g} s of M105",
                {"th0": self.th0, "th0_age_s": age})
        if self.link_up and not self.link_busy and t - self.link_heard > self.job.link_timeout_s:
            actions += self.link_lost(t, f"no request from the session holder for {t - self.link_heard:.1f} s",
                                      stop_motion=True)
        if self.light and not self.light_held and t - self.last_capture > self.job.light_idle_s:
            actions += self.light_off(t, f"no capture for {self.job.light_idle_s:g} s (light_idle_s)")
        return actions

    # ---------------------------------------------------------------- light

    def light_request(self, t, level):
        """A request to switch the light on: returns the blower actions to
        carry out before the light line (the blower goes first)."""
        if not self.running:
            raise CommandError(errors.THERMAL_SENSOR, "the supervisor is not running; run relay.on")
        if not self.th0_fresh(t):
            raise CommandError(errors.THERMAL_SENSOR, "no fresh TH0 reading; the light stays off",
                               th0=self.th0, th0_age_s=None if self.th0_at is None else round(t - self.th0_at, 1))
        self.light, self.light_level = True, level
        self.last_capture = t
        return self._blower(t)

    def light_off(self, t, reason, code=None):
        """The light is going off (any cause; code names a fault). Returns the
        light-off action, if it was on, and the blower's change to its
        light-off rule."""
        if not self.light:
            return []
        self.light, self.light_level = False, 0
        self.light_off_reason, self.light_off_code = reason, code
        actions = [Action("light_off", (reason,))]
        if self.running and self.th0 is not None:
            actions += self._blower(t)
        return actions

    def capture(self, t):
        self.last_capture = t

    # ---------------------------------------------------------------- blower

    def blower_request(self, t, level):
        """A client's blower level: it may raise the blower, never lower it
        below the supervisor's own level."""
        if not self.running:
            raise CommandError(errors.THERMAL_SENSOR, "the supervisor is not running; run relay.on")
        self.blower.request(level)
        return self._blower(t, at_once=True)

    # ------------------------------------------------------------------ link

    def link_activity(self, t, busy):
        """A request from the session holder started or ended."""
        self.link_up, self.link_busy, self.link_heard = True, busy, t

    def link_lost(self, t, reason, stop_motion=False):
        """TCP disconnect, release or timeout (DN-MFDIG-16 5, 9.5): light off at
        once, the client's blower request dropped."""
        if not self.link_up:
            return []
        self.link_up, self.link_busy = False, False
        self.blower.request(0)
        actions = self.light_off(t, f"server link lost: {reason}")
        if stop_motion:
            actions.append(Action("stop", (f"server link lost: {reason}",)))
        if self.running and self.th0 is not None and not any(a.kind == "blower" for a in actions):
            actions += self._blower(t)
        return actions + [Action("link_lost", (reason,))]

    # ---------------------------------------------------------------- faults

    def fault(self, t, code):
        """A controller fault latched: light off if the link allows (12). Not
        after a relay drop this core decided: the drop removes the light's power."""
        if not self.running:
            return []
        return self.light_off(t, f"controller fault {code}", code)
