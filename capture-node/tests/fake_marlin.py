"""Marlin 2.1 serial simulator on a pty, modelled on HW1's build.

Moves are accepted at once and run in simulated time. M400 and G28 block the
queue and send 'echo:busy: processing' keepalives. M410 acts immediately
(EMERGENCY_PARSER) and is acknowledged again when the queue reaches it.
With coalesce_replies set, the replies of one tick go out in one write, so a
stop's two oks reach the agent in one read (TL-MFDIG-04 finding 2).

Lost replies (TL-MFDIG-04 finding 13) are injected per line. drop_ok, drop_in
and delay_ok are keyed by an exact line or by its command word ("M400"):
drop_ok and drop_in give how many more times the rule applies, delay_ok the
seconds to hold one ok. A held ok holds every later reply too, as a stalled
firmware or USB link would.

TH0 (DN-MFDIG-16 §9.2) is HW1's chamber sensor. M155 S<n> auto-reports
"C:<t> /0.00 @:0" every n seconds (a fraction is accepted, for scaled tests),
from Marlin's idle loop, so reports go on while a line is held. M105 answers
"ok C:<t> /0.00 @:0" in place of its ok. th0_model gives the reading
(thermal_box.py: a constant, a script or the light-bed model, which follows
the case light and the FAN0 level); th0_reports = False stops the reports,
and a reading of None is a dead sensor. M106, M107 and M84 are accepted and,
like every line, timestamped in timeline.

M18 and M84 follow Marlin's M17_M18_M84.cpp, which is the same in 2.1.2.1
and upstream 2.1.2.10 apart from a macro name (checked 2026-12-11; the HW1.5
merge was not yet pushed to akreager/Marlin, so upstream stands in for it).
"M84 S<seconds>" sets the stepper idle timeout and answers a bare ok; S0
means never. Without a value for S, the planner finishes its moves and then
the steppers are disabled. stepper_timeout_s starts at the build's
DEFAULT_STEPPER_TIMEOUT_SEC: 0 on HW1.5 (handoff-supervisor), so the
steppers stay energized until a nonzero M84 S sets one. With a timeout, the
steppers drop once that long has passed with no move queued and no M84 S,
as Marlin's idle loop does; other lines do not reset the timer.

Lines HW1 sends besides replies (FULL_REPORT_TO_HOST_FEATURE, AUTOREPORT_POS,
EXTRUDER_COUNT 0; examples from TL-MFDIG-04 R6, serve-TL04R6-1.log):

  S_XYZ:9                                              G28 starts (homing)
  echo:busy: processing                                every 2 s while blocked,
  X:13.65 Y:23.28 Z:10.48 Count X:1272 Y:2170 Z:11515    then where the stage is,
  S_XYZ:5                                                then the state
  X:0.00 Y:0.00 Z:5.00 Count X:0 Y:0 Z:5488            G28 ends, before its ok,
  S_XYZ:0                                                state 0
  S_XYZ:5                                              twice after each G1
  X:93.90 Y:160.20 Z:42.70 Count X:8733 Y:14899 Z:46863  M114: no E field,
  S_XYZ:5                                                then the state
  echo:Case light: OFF                                 after M355 (128 when on)

The state is Marlin's M_StateEnum: 0 init, 5 running, 9 homing. As stress
beyond HW1's cadence, an extra S_XYZ also goes out at random intervals while
a line blocks (seeded, so runs repeat). Like the keepalive, none of these
lines is sent when keepalive is False.

Run standalone to drive an agent offline:  python3 tests/fake_marlin.py
"""

from collections import deque
from contextlib import nullcontext
import random
import re
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
from fake_controller import Motion, PtyDevice  # noqa: E402
from thermal_box import ConstantTh0  # noqa: E402


WORD = re.compile(r"([A-Z])(-?\d+(?:\.\d+)?)")


class FakeMarlin(PtyDevice):
    def __init__(self, time_scale=1.0, home_s=0.3, keepalive_s=2.0, stepper_timeout_s=0.0, seed=0):
        super().__init__()
        self.motion = Motion(time_scale)
        self.home_s = home_s
        self.keepalive_s = keepalive_s
        self.queue = deque()
        self.relative = False
        self.feed = 1000.0
        self.homing = False
        self.case_light_on = False         # CASE_LIGHT_DEFAULT_ON false
        self.case_light_brightness = 128   # CASE_LIGHT_DEFAULT_BRIGHTNESS
        self.silent = set()       # lines that never get a reply (timeout tests)
        self.reject = set()       # lines answered with an error
        self.coalesce_replies = False
        self.drop_ok = {}         # executed, but the ok is never sent
        self.drop_in = {}         # lost on the way in: never executed, never answered
        self.position_error = {}  # mm added to M114's position, as lost steps would (POSITION_MISMATCH)
        self.delay_ok = {}        # seconds to hold the ok, once
        self.keepalive = True     # False: no busy lines while a command blocks
        self.m118 = True          # False: M118 is an unknown command
        self.hold = False         # True: lines are queued but nothing runs or replies
        self.th0_model = ConstantTh0(23.0)
        self.th0_reports = True   # False: auto-reports stop; M105 still answers
        self.report_interval = 0.0
        self.fan_level = 0        # FAN0, the light-bed blower on HW1
        self.stepper_timeout_s = stepper_timeout_s   # DEFAULT_STEPPER_TIMEOUT_SEC
        self.steppers_enabled = False
        self.steppers_disabled = 0                   # times the steppers were disabled
        self._idle_since = time.monotonic()          # Marlin's previous_move_ms
        self.timeline = []        # (monotonic time, line) for every line received
        self.grbl_state = 0       # S_XYZ: Marlin's M_StateEnum, 0 init
        self.random = random.Random(seed)
        self._next_state_report = None
        self._next_report = None
        self._blocked_since = None
        self._last_busy = 0.0
        self._ok_due = None
        self._ok_due_text = "ok"
        self._ok_text = None

    @staticmethod
    def _take(rules, line):
        for key in (line, line.split()[0]):
            if rules.get(key):
                rules[key] -= 1
                return True
        return False

    @property
    def light_level(self):
        return self.case_light_brightness if self.case_light_on else 0

    def th0(self):
        return self.th0_model.temperature(time.monotonic(), self.light_level, self.fan_level)

    @staticmethod
    def temperature_text(value):
        return f"C:{value:.2f} /0.00 @:0"

    def on_line(self, line):
        self.timeline.append((time.monotonic(), line))
        if self._take(self.drop_in, line):
            return
        if line.split()[0] == "M410":
            self.motion.quickstop()
            self.homing = False
        self.queue.append(line)

    def tick(self):
        with self.coalesced() if self.coalesce_replies else nullcontext():
            self._auto_report()
            self._run_queue()
            self._stepper_idle()

    def _stepper_idle(self):
        now = time.monotonic()
        if self.motion.busy() or self.homing:
            self._idle_since = now
        elif self.stepper_timeout_s and self.steppers_enabled and now - self._idle_since > self.stepper_timeout_s:
            self.steppers_enabled = False
            self.steppers_disabled += 1

    def _auto_report(self):
        if not self.report_interval:
            return
        now = time.monotonic()
        if now < self._next_report:
            return
        self._next_report = now + self.report_interval
        value = self.th0()
        if self.th0_reports and value is not None:
            self.write_line(self.temperature_text(value))

    def _run_queue(self):
        if self._ok_due is not None:
            if time.monotonic() < self._ok_due:
                return
            self._ok_due = None
            self.write_line(self._ok_due_text)
        while self.queue and not self.hold:
            line = self.queue[0]
            if not self.execute(line):
                now = time.monotonic()
                if self._blocked_since is None:
                    self._blocked_since = self._last_busy = now
                    self._next_state_report = now + self.random.uniform(0, self.keepalive_s)
                elif self.keepalive and now - self._last_busy >= self.keepalive_s:
                    self._last_busy = now
                    self.write_line("echo:busy: processing")
                    self.write_line(self.report(self.motion.current()))
                    self.write_line(f"S_XYZ:{self.grbl_state}")
                elif self.keepalive and now >= self._next_state_report:
                    self._next_state_report = now + self.random.uniform(0, self.keepalive_s)
                    self.write_line(f"S_XYZ:{self.grbl_state}")
                return
            self._blocked_since = None
            self.queue.popleft()
            if not self._finish(line):
                return

    def _finish(self, line):
        """Send a completed line's ok. False while the ok is held back."""
        text, self._ok_text = self._ok_text or "ok", None
        if line in self.silent or self._take(self.drop_ok, line):
            return True
        for key in (line, line.split()[0]):
            if key in self.delay_ok:
                self._ok_due = time.monotonic() + self.delay_ok.pop(key)
                self._ok_due_text = text
                return False
        self.write_line(text)
        return True

    def report(self, p=None):
        """M114's position line, as HW1 prints it: no E with no extruder."""
        p = self.motion.planned() if p is None else p
        p = {axis: value + self.position_error.get(axis, 0.0) for axis, value in p.items()}
        return (f"X:{p['x']:.2f} Y:{p['y']:.2f} Z:{p['z']:.2f} "
                f"Count X:{round(p['x'] * 93)} Y:{round(p['y'] * 93)} Z:{round(p['z'] * 1097.5)}")

    def execute(self, line):
        command = line.split()[0]
        if line in self.silent:
            return True
        if line in self.reject:
            self.write_line(f"Error:Simulated rejection of {line}")
            return True
        if command == "M400":
            if self.motion.busy():
                return False
        elif command == "G28":
            if not self.homing:
                axes = [a.lower() for a in line.split()[1:]] or ["x", "y", "z"]
                self.motion.queue({axis: 0.0 for axis in axes}, None, duration_s=self.home_s)
                self.homing = self.steppers_enabled = True
                self.grbl_state = 9
                self.write_line("S_XYZ:9")
                return False
            if self.motion.busy():
                return False
            self.homing = False
            self.grbl_state = 0
            self.write_line(self.report(self.motion.current()))
            self.write_line("S_XYZ:0")
        elif command in ("G90", "G91"):
            self.relative = command == "G91"
        elif command in ("G0", "G1"):
            words = {key.lower(): float(value) for key, value in WORD.findall(line[len(command):])}
            if "f" in words:
                self.feed = words.pop("f")
            base = self.motion.planned()
            target = {axis: (base[axis] + value if self.relative else value)
                      for axis, value in words.items() if axis in "xyz"}
            self.motion.queue(target, self.feed)
            self.steppers_enabled = True
            self.grbl_state = 5
            self.write_line("S_XYZ:5")
            self.write_line("S_XYZ:5")
        elif command == "M114":
            self.write_line(self.report())
            self.write_line(f"S_XYZ:{self.grbl_state}")
        elif command == "M115":
            self.write_line("FIRMWARE_NAME:Marlin 2.1.2.1 (Dec 16 2023 22:16:45) SOURCE_CODE_URL:github.com/"
                            "MarlinFirmware/Marlin PROTOCOL_VERSION:1.0 MACHINE_TYPE:Microfiche Digitizer")
            self.write_line("Cap:TOGGLE_LIGHTS:1")
        elif command == "M355":
            words = {word[0]: word[1:] for word in line.split()[1:]}
            if words.get("P", "").isdigit():
                self.case_light_brightness = min(int(words["P"]), 255)
            if "S" in words:
                self.case_light_on = words["S"] not in ("", "0")
            self.write_line("echo:Case light: " + (str(self.case_light_brightness) if self.case_light_on else "OFF"))
        elif command == "M118" and self.m118:
            self.write_line(self.m118_text(line[len(command):].strip()))
        elif command == "M155":
            words = self.words(line)
            self.report_interval = float(words.get("S", 0) or 0)
            self._next_report = time.monotonic() + self.report_interval
        elif command == "M105":
            # Marlin prints the temperatures on the ok line itself.
            value = self.th0()
            self._ok_text = "ok" if value is None else "ok " + self.temperature_text(value)
        elif command in ("M106", "M107"):
            words = self.words(line)
            if int(float(words.get("P", 0) or 0)) == 0:
                self.fan_level = 0 if command == "M107" else min(int(float(words.get("S", 255) or 0)), 255)
        elif command in ("M18", "M84"):
            words = self.words(line)
            if words.get("S"):                  # parser.seenval('S')
                self.stepper_timeout_s = float(words["S"])
                self._idle_since = time.monotonic()
            else:
                if self.motion.busy():
                    return False                # planner.finish_and_disable()
                self.steppers_enabled = False
                self.steppers_disabled += 1
        elif command in ("G21", "M410"):
            pass
        else:
            self.write_line(f'echo:Unknown command: "{line}"')
        return True

    @staticmethod
    def words(line):
        return {word[0]: word[1:] for word in line.split()[1:]}

    @staticmethod
    def m118_text(text):
        """M118 prints its text; leading A1 and E1 flags add // and echo:, Pn picks a port."""
        prefix = ""
        for _ in range(3):
            if text[:2] in ("A1", "E1") or (text[:1] == "P" and text[1:2].isdigit()):
                prefix += {"A1": "//", "E1": "echo:"}.get(text[:2], "")
                text = text[2:].lstrip()
            else:
                break
        return prefix + text

    # Fault injection
    def kill(self):
        self.write_line("Error:Printer halted. kill() called!")

    def reset(self):
        self.queue.clear()
        self.motion.quickstop()
        self.report_interval = 0.0
        self.write_line("start")


if __name__ == "__main__":
    device = FakeMarlin(time_scale=float(sys.argv[1]) if len(sys.argv) > 1 else 1.0)
    device.start()
    print(device.path, flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        device.close()
