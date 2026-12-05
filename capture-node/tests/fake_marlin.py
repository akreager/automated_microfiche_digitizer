"""Marlin 2.1 serial simulator on a pty, modelled on HW1's build.

Moves are accepted at once and run in simulated time. M400 and G28 block the
queue and send 'echo:busy: processing' keepalives. M410 acts immediately
(EMERGENCY_PARSER) and is acknowledged again when the queue reaches it.
With coalesce_replies set, the replies of one tick go out in one write, so a
stop's two oks reach the agent in one read (TL-MFDIG-04 finding 2).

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
        self._blocked_since = None
        self._last_busy = 0.0

    def on_line(self, line):
        if line.split()[0] == "M410":
            self.motion.quickstop()
            self.homing = False
        self.queue.append(line)

    def tick(self):
        with self.coalesced() if self.coalesce_replies else nullcontext():
            self._run_queue()

    def _run_queue(self):
        while self.queue:
            line = self.queue[0]
            if not self.execute(line):
                now = time.monotonic()
                if self._blocked_since is None:
                    self._blocked_since = self._last_busy = now
                elif now - self._last_busy >= self.keepalive_s:
                    self._last_busy = now
                    self.write_line("echo:busy: processing")
                return
            self._blocked_since = None
            self.queue.popleft()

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
            self.write_line("ok")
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
        elif command in ("G21", "M410"):
            pass
        else:
            self.write_line(f'echo:Unknown command: "{line}"')
        self.write_line("ok")
        return True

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
