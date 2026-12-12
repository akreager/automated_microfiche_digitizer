"""TH0 setpoint control of the light-bed blower (DN-MFDIG-16 9.3).

No I/O. Blower.update() is a function of the time, the latest TH0 reading,
whether the light is on and the controller's own state, so a test can run an
hour of simulated time against a model of the box in milliseconds. The
supervisor sends the levels it returns.

More blower cools, so the control is inverted: the error is TH0 minus the
setpoint, and the level rises when TH0 is above the setpoint.

- Light on: proportional plus integral, never below min_level and never
  above 255. The integral starts from min_level when the light comes on and
  stops accumulating while the output sits at a limit. Starting from off, the
  blower first gets kick_level for kick_ms.
- At or above setpoint_c + override_c: 255, light on or off.
- Light off: 255 until TH0 is below cool_off_c, then off.
- A client may raise the blower (request), never lower it below this output;
  a request is sent at once.
- Sends: only changes of at least deadband_levels, or reaching a limit, and
  at most once every send_interval_s. Starting from off with the light on,
  and the end of the kick, go at once: the blower is never off while the
  light is on, and the kick lasts kick_ms.
"""

from dataclasses import dataclass


LEVEL_MAX = 255
# After a gap in readings, integrate at most this much time at once.
DT_MAX_S = 10.0


@dataclass(frozen=True)
class Decision:
    level: int              # the level the blower is at after this decision
    send: bool              # True: send level now
    output: float           # the controller's (or the light-off rule's) level, before the deadband
    error: float | None     # TH0 minus the setpoint
    limit: str | None       # "min" or "max" while the output sits at a limit with the light on
    saturated: bool         # at 255 for more than ti_s with the light on
    mode: str               # "control", "kick", "override", "cooling", "off" or "no_reading"


class Blower:
    def __init__(self, config):
        self.cfg = config
        self.reset()

    def reset(self):
        """Forget everything: the controller has no power (relay off)."""
        self.level = 0              # the level last sent (0 is off)
        self.sent_at = None
        self.integral = None
        self.light = False
        self.cooling = False
        self.kick_until = None
        self.max_since = None
        self.last_t = None
        self.requested = 0          # a client's request, which can only raise the level

    def request(self, level):
        """A client's blower request (io.output name=led_fan)."""
        self.requested = int(level)

    def force(self, t, level):
        """Record a level the supervisor sent outside the controller (stale TH0)."""
        self.level = int(level)
        self.sent_at = t

    def update(self, t, th0, light_on, at_once=False):
        """Evaluate at time t with the latest reading. at_once sends any change
        now (a client's request), bypassing the deadband and the interval."""
        cfg = self.cfg
        started = light_on and not self.light
        if started:
            self.integral = float(cfg.min_level)
            self.max_since = None
            if self.level == 0 and cfg.kick_ms > 0:
                self.kick_until = t + cfg.kick_ms / 1000
        elif self.light and not light_on:
            self.integral = None
            self.kick_until = None
            self.max_since = None
            self.cooling = True
        self.light = light_on
        dt = 0.0 if self.last_t is None or started else min(max(t - self.last_t, 0.0), DT_MAX_S)
        self.last_t = t

        error = None if th0 is None else th0 - cfg.setpoint_c
        hot = th0 is not None and th0 >= cfg.setpoint_c + cfg.override_c
        limit = None
        kick_ended = False
        if not light_on:
            if hot:
                self.cooling = True
            elif self.cooling and th0 is not None and th0 < cfg.cool_off_c:
                self.cooling = False
            output = LEVEL_MAX if self.cooling else 0
            mode = "cooling" if self.cooling else "off"
        elif self.kick_until is not None and t < self.kick_until:
            output = LEVEL_MAX if hot else cfg.kick_level
            mode = "override" if hot else "kick"
        else:
            kick_ended = self.kick_until is not None
            self.kick_until = None
            if th0 is None:
                output, mode = LEVEL_MAX, "no_reading"
            else:
                unclamped = self.integral + cfg.kp * error
                output = min(max(unclamped, cfg.min_level), LEVEL_MAX)
                if cfg.min_level < unclamped < LEVEL_MAX:
                    # Anti-windup: the integral moves only while the output is inside its limits.
                    self.integral += cfg.kp * error * dt / cfg.ti_s
                    self.integral = min(max(self.integral, cfg.min_level), LEVEL_MAX)
                mode = "control"
                if hot:
                    output, mode = LEVEL_MAX, "override"
            if output >= LEVEL_MAX:
                limit = "max"
            elif output <= cfg.min_level:
                limit = "min"

        if light_on and output >= LEVEL_MAX and mode != "kick":
            if self.max_since is None:
                self.max_since = t
        else:
            self.max_since = None
        saturated = self.max_since is not None and t - self.max_since > cfg.ti_s

        level = max(int(round(output)), self.requested)
        send = False
        if level != self.level:
            limits = (cfg.min_level, LEVEL_MAX) if light_on else (0, LEVEL_MAX)
            at_once = at_once or (light_on and self.level == 0) or kick_ended or mode == "kick"
            due = self.sent_at is None or t - self.sent_at >= cfg.send_interval_s
            worth = abs(level - self.level) >= cfg.deadband_levels or level in limits
            send = at_once or (due and worth)
        if send:
            self.level = level
            self.sent_at = t
        return Decision(level=self.level, send=send, output=output, error=error, limit=limit,
                        saturated=saturated, mode=mode)
