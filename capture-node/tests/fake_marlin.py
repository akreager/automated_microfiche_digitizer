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

Run standalone to drive an agent offline:  python3 tests/fake_marlin.py
"""

from collections import deque
from contextlib import nullcontext
import re
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
from fake_controller import Motion, PtyDevice  # noqa: E402


WORD = re.compile(r"([A-Z])(-?\d+(?:\.\d+)?)")


class FakeMarlin(PtyDevice):
    def __init__(self, time_scale=1.0, home_s=0.3, keepalive_s=2.0):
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
        self.delay_ok = {}        # seconds to hold the ok, once
        self.keepalive = True     # False: no busy lines while a command blocks
        self.m118 = True          # False: M118 is an unknown command
        self.hold = False         # True: lines are queued but nothing runs or replies
        self._blocked_since = None
        self._last_busy = 0.0
        self._ok_due = None

    @staticmethod
    def _take(rules, line):
        for key in (line, line.split()[0]):
            if rules.get(key):
                rules[key] -= 1
                return True
        return False

    def on_line(self, line):
        if self._take(self.drop_in, line):
            return
        if line.split()[0] == "M410":
            self.motion.quickstop()
            self.homing = False
        self.queue.append(line)

    def tick(self):
        with self.coalesced() if self.coalesce_replies else nullcontext():
            self._run_queue()

    def _run_queue(self):
        if self._ok_due is not None:
            if time.monotonic() < self._ok_due:
                return
            self._ok_due = None
            self.write_line("ok")
        while self.queue and not self.hold:
            line = self.queue[0]
            if not self.execute(line):
                now = time.monotonic()
                if self._blocked_since is None:
                    self._blocked_since = self._last_busy = now
                elif now - self._last_busy >= self.keepalive_s and self.keepalive:
                    self._last_busy = now
                    self.write_line("echo:busy: processing")
                return
            self._blocked_since = None
            self.queue.popleft()
            if not self._finish(line):
                return

    def _finish(self, line):
        """Send a completed line's ok. False while the ok is held back."""
        if line in self.silent or self._take(self.drop_ok, line):
            return True
        for key in (line, line.split()[0]):
            if key in self.delay_ok:
                self._ok_due = time.monotonic() + self.delay_ok.pop(key)
                return False
        self.write_line("ok")
        return True

    def report(self):
        p = self.motion.planned()
        return (f"X:{p['x']:.2f} Y:{p['y']:.2f} Z:{p['z']:.2f} E:0.00 "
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
                self.homing = True
                return False
            if self.motion.busy():
                return False
            self.homing = False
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
        elif command == "M114":
            self.write_line(self.report())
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
        elif command in ("G21", "M410"):
            pass
        else:
            self.write_line(f'echo:Unknown command: "{line}"')
        return True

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
