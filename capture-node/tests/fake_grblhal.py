"""grblHAL serial simulator on a pty.

UNVERIFIED AGAINST HARDWARE. This fake is written from grblHAL's documented
protocol and has never been checked against a real grblHAL board. A test
that passes against it shows that the node's code matches this fake, not
that it works with the firmware. It stays unverified until HW2's SKR Pico
runs grblHAL (DN-MFDIG-11, CR-MFDIG-02). The fake Marlin, by contrast, is
checked against HW1's logs.

Realtime bytes (?, !, 0x85, 0x18) act immediately. G-code is buffered and
run in simulated time; G4 P0 is acknowledged only once the buffer is empty.
With boot_alarm=True the controller starts in the homing-required alarm, as
grblHAL does when homing is enabled.

Run standalone to drive an agent offline:  python3 tests/fake_grblhal.py
"""

from collections import deque
import re
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
from fake_controller import Motion, PtyDevice  # noqa: E402


WORD = re.compile(r"([A-Z])(-?\d+(?:\.\d+)?)")
BANNER = "GrblHAL 1.1f ['$' or '$HELP' for help]"


class FakeGrblHal(PtyDevice):
    def __init__(self, time_scale=1.0, home_s=0.3, boot_alarm=True, report="MPos", wco=(0.0, 0.0, 0.0)):
        super().__init__()
        self.motion = Motion(time_scale)
        self.home_s = home_s
        self.state = "Alarm" if boot_alarm else "Idle"
        self.report_kind = report
        self.wco = wco
        self.queue = deque()
        self.outputs = {}
        self.homing = False
        self.reports = 0

    def status_line(self):
        p = self.motion.current()
        if self.report_kind == "MPos":
            pos = f"MPos:{p['x']:.3f},{p['y']:.3f},{p['z']:.3f}"
        else:
            w = [p[a] - o for a, o in zip("xyz", self.wco)]
            pos = f"WPos:{w[0]:.3f},{w[1]:.3f},{w[2]:.3f}"
        self.reports += 1
        extra = "|WCO:{:.3f},{:.3f},{:.3f}".format(*self.wco) if self.reports % 10 == 1 else ""
        return f"<{self.state}|{pos}|FS:0,0{extra}>"

    def realtime(self, byte):
        if byte == b"?":
            self.update_state()
            self.write_line(self.status_line())
        elif byte == b"\x85":
            if self.state == "Jog":
                self.motion.quickstop()
                self.queue = deque(line for line in self.queue if not line.startswith("$J="))
                self.state = "Idle"
        elif byte == b"!":
            if self.state in ("Run", "Jog"):
                self.motion.quickstop()
                self.state = "Hold:0"
        elif byte == b"\x18":
            moving = self.state in ("Run", "Jog", "Home")
            self.queue.clear()
            self.motion.quickstop()
            self.state = "Alarm" if moving else "Idle"
            self.homing = False
            self.write_line(BANNER)
        else:
            return False
        return True

    def update_state(self):
        if self.state in ("Run", "Jog") and not self.motion.busy():
            self.state = "Idle"

    def on_line(self, line):
        self.queue.append(line)

    def tick(self):
        self.update_state()
        while self.queue:
            if not self.execute(self.queue[0]):
                return
            self.queue.popleft()

    def execute(self, line):
        if self.state.startswith("Hold"):
            return False
        if line.startswith("$H"):
            if not self.homing:
                axes = [a.lower() for a in line[2:]] or ["x", "y", "z"]
                self.motion.queue({axis: 0.0 for axis in axes}, None, duration_s=self.home_s)
                self.homing = True
                self.state = "Home"
                return False
            if self.motion.busy():
                return False
            self.homing = False
            self.state = "Idle"
        elif line == "$I":
            self.write_line("[VER:1.1f.20250101:]")
            self.write_line("[OPT:VNMSL,35,1024,3,0]")
        elif line.startswith("$J="):
            if self.state not in ("Idle", "Jog"):
                self.write_line("error:8")
                return True
            words = {k.lower(): float(v) for k, v in WORD.findall(line[3:]) if k not in "G"}
            feed = words.pop("f")
            base = self.motion.planned()
            self.motion.queue({axis: base[axis] + value for axis, value in words.items()}, feed)
            self.state = "Jog"
        elif line.startswith("G4"):
            if self.state == "Alarm":
                self.write_line("error:9")
                return True
            if self.motion.busy():
                return False
            self.update_state()
        elif line.startswith("G"):
            if self.state == "Alarm":
                self.write_line("error:9")
                return True
            words = {k.lower(): float(v) for k, v in WORD.findall(line) if k != "G"}
            feed = words.pop("f")
            self.motion.queue(words, feed)
            self.state = "Run"
        elif line.startswith(("M64", "M65")):
            self.outputs[line.split()[1]] = line.startswith("M64")
        else:
            self.write_line("error:20")
            return True
        self.write_line("ok")
        return True

    # Fault injection
    def alarm(self, code=1):
        self.motion.quickstop()
        self.queue.clear()
        self.state = "Alarm"
        self.write_line(f"ALARM:{code}")


if __name__ == "__main__":
    device = FakeGrblHal(time_scale=float(sys.argv[1]) if len(sys.argv) > 1 else 1.0)
    device.start()
    print(device.path, flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        device.close()
