"""The TP-MFDIG-05 simulators: the light-bed model, the TH0 script and the
fake Marlin's temperature, fan and stepper-timeout lines."""

import os
import select
import time
import unittest

import support  # noqa: F401  (puts tests/ on sys.path)
from fake_marlin import FakeMarlin
from thermal_box import ThermalBox, Th0Script


class ThermalBoxTests(unittest.TestCase):
    def run_box(self, box, seconds, light, blower, dt=1.0):
        for _ in range(int(seconds / dt)):
            box.step(dt, light, blower)
        return box.temp

    def test_full_blower_settles_near_tl03_r2(self):
        box = ThermalBox()
        self.assertAlmostEqual(box.equilibrium(128, 255), 37.7, places=1)
        self.assertAlmostEqual(self.run_box(box, 3600, 128, 255), 37.7, delta=0.05)

    def test_blower_off_passes_48_in_about_six_and_a_half_minutes(self):
        box = ThermalBox()
        temps = [box.step(1.0, 128, 0) for _ in range(600)]
        passed = next(i for i, t in enumerate(temps, 1) if t >= 48.0)
        self.assertAlmostEqual(passed, 390, delta=25)
        slope = temps[419] - temps[359]   # °C over the minute around 6.5 min
        self.assertAlmostEqual(slope, 2.4, delta=0.3)

    def test_dead_time(self):
        box = ThermalBox()             # at ambient, light off
        start = box.temp
        temps = [box.step(0.5, 128, 0) for _ in range(40)]
        self.assertAlmostEqual(temps[18], start, places=6, msg="heat arrived before the dead time")
        self.assertGreater(temps[-1], start + 0.05)

    def test_light_scales_heat(self):
        box = ThermalBox()
        self.assertAlmostEqual(box.equilibrium(0, 0), 23.0)
        self.assertAlmostEqual(box.equilibrium(255, 0) - 23.0, 2 * (box.equilibrium(128, 0) - 23.0), delta=0.4)

    def test_speed_runs_simulated_time_faster(self):
        box = ThermalBox(speed=60)
        box.temperature(0.0, 128, 255)
        reading = box.temperature(60.0, 128, 255)   # one clock minute: an hour
        self.assertAlmostEqual(reading, 37.7, delta=0.05)


class Th0ScriptTests(unittest.TestCase):
    def test_interpolates_and_drops_out(self):
        script = Th0Script([(0, 23.0), (10, 33.0), (20, None), (30, 30.0)], start=100.0)
        self.assertEqual(script.temperature(100.0), 23.0)
        self.assertEqual(script.temperature(105.0), 28.0)
        self.assertEqual(script.temperature(115.0), 33.0, "a value before a dropout holds")
        self.assertIsNone(script.temperature(125.0))
        self.assertEqual(script.temperature(140.0), 30.0)


class FakeMarlinThermalTests(unittest.TestCase):
    def setUp(self):
        self.sim = FakeMarlin(keepalive_s=0.2)
        self.sim.start()
        self.addCleanup(self.sim.close)
        self.fd = os.open(self.sim.path, os.O_RDWR | os.O_NOCTTY)
        self.addCleanup(os.close, self.fd)
        self.buffer = b""

    def send(self, line):
        os.write(self.fd, (line + "\n").encode("ascii"))

    def lines(self, seconds, until_ok=False):
        """Lines received in the next `seconds`, with their arrival times;
        with until_ok, only until an ok line arrives."""
        got, end = [], time.monotonic() + seconds
        while time.monotonic() < end and not (until_ok and got and got[-1][1].startswith("ok")):
            ready, _, _ = select.select([self.fd], [], [], max(end - time.monotonic(), 0))
            if not ready:
                break
            self.buffer += os.read(self.fd, 4096)
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                got.append((time.monotonic(), line.decode("ascii").strip()))
        return got

    def reply(self, line):
        """The lines up to and including the line's ok, without temperature reports."""
        self.send(line)
        return [text for _, text in self.lines(1.0, until_ok=True) if not text.startswith("C:")]

    def test_m105_answers_on_its_ok_line(self):
        self.sim.th0_model.value = 29.61
        self.assertEqual(self.reply("M105"), ["ok C:29.61 /0.00 @:0"])
        self.sim.th0_model.value = None
        self.assertEqual(self.reply("M105"), ["ok"], "a dead sensor gives no reading")

    def test_m155_auto_reports_at_its_interval(self):
        self.assertEqual(self.reply("M155 S0.1"), ["ok"])
        reports = [(t, text) for t, text in self.lines(0.55) if text.startswith("C:")]
        self.assertIn(len(reports), range(4, 7))
        self.assertEqual(reports[0][1], "C:23.00 /0.00 @:0")
        gaps = [b[0] - a[0] for a, b in zip(reports, reports[1:])]
        self.assertTrue(all(0.07 < gap < 0.15 for gap in gaps), gaps)
        self.sim.th0_reports = False
        self.lines(0.15)
        self.assertEqual(self.lines(0.3), [], "reports went on after th0_reports = False")
        self.assertEqual(self.reply("M105"), ["ok C:23.00 /0.00 @:0"], "M105 still answers")
        self.sim.th0_reports = True
        self.reply("M155 S0")
        self.lines(0.15)
        self.assertEqual(self.lines(0.3), [], "M155 S0 did not stop the reports")

    def test_reports_go_on_while_a_line_is_held(self):
        self.reply("M155 S0.1")
        self.sim.hold = True
        self.sim.keepalive = False
        self.send("M400")
        got = [text for _, text in self.lines(0.5)]
        self.assertNotIn("ok", got)
        self.assertGreaterEqual(sum(text.startswith("C:") for text in got), 3)

    def test_fan_case_light_and_stepper_lines_are_recorded(self):
        self.assertEqual(self.reply("M106 P0 S200"), ["ok"])
        self.assertEqual(self.sim.fan_level, 200)
        self.reply("M106 P1 S20")
        self.assertEqual(self.sim.fan_level, 200, "only FAN0 is the blower")
        self.reply("M107 P0")
        self.assertEqual(self.sim.fan_level, 0)
        self.reply("M355 S1 P128")
        self.assertEqual(self.sim.light_level, 128)
        self.reply("M84 S0")
        self.assertEqual((self.sim.stepper_timeout_s, self.sim.steppers_disabled), (0.0, 0))
        self.reply("M84")
        self.assertEqual(self.sim.steppers_disabled, 1)
        recorded = [line for _, line in self.sim.timeline]
        self.assertEqual(recorded, ["M106 P0 S200", "M106 P1 S20", "M107 P0", "M355 S1 P128", "M84 S0", "M84"])
        times = [t for t, _ in self.sim.timeline]
        self.assertEqual(times, sorted(times))

    def test_the_box_follows_the_case_light_and_the_fan(self):
        self.sim.th0_model = ThermalBox(dead_s=0.0, speed=600)
        self.reply("M105")
        self.reply("M355 S1 P128")
        self.lines(0.3)
        hot = float(self.reply("M105")[0].split("C:")[1].split()[0])
        self.assertGreater(hot, 30.0)
        self.reply("M106 P0 S255")
        self.lines(0.5)
        cooled = float(self.reply("M105")[0].split("C:")[1].split()[0])
        self.assertAlmostEqual(cooled, 37.7, delta=1.5)


if __name__ == "__main__":
    unittest.main()
