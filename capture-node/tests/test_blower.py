"""TH0 setpoint control (DN-MFDIG-16 9.3) against the light-bed model.

TP-MFDIG-05 JO-08 and JO-20. The controller has no I/O, so these loops run
hours of simulated time in milliseconds: the model is stepped every 0.25 s,
TH0 is read every report interval (M155 S2) at Marlin's two decimals, and
the controller is evaluated at each report and at the end of a kick.
"""

import dataclasses
import unittest

import support
from agent import nodeconfig
from agent.supervisor.blower import Blower
from thermal_box import ThermalBox


HW1 = nodeconfig.load(support.ROOT / "config" / "hw1-marlin.yaml").supervisor.blower
# JO-08 (a) needs a gain that holds the overshoot to 1.0 C on the model. At
# HW1's placeholder kp of 30 the model overshoots 2.3 C with min_level 64 and
# 2.6 C with R1's 47 (TL-MFDIG-05 Phase A, finding 1). On the bench, R1
# measured 1.12 C at kp 30 with min_level 64: the model overstates it.
TEST_KP = 135


class Loop:
    """The controller closed around a ThermalBox, in simulated time."""

    def __init__(self, config, start=23.0, light=128, report_s=2.0):
        self.box = ThermalBox(start=start)
        self.blower = Blower(config)
        self.light = light
        self.light_on = True
        self.report_s = report_s
        self.t = 0.0
        self.next_report = 0.0
        self.th0 = round(self.box.temp, 2)
        self.reports = []       # (t, th0, decision) at each evaluation
        self.sends = []         # (t, level)

    def run(self, seconds, step=0.25):
        end = self.t + seconds
        while self.t < end:
            report = self.t >= self.next_report
            kick_end = self.blower.kick_until is not None and self.t >= self.blower.kick_until
            if report:
                self.th0 = round(self.box.temp, 2)
                self.next_report += self.report_s
            if report or kick_end:
                decision = self.blower.update(self.t, self.th0, self.light_on)
                if decision.send:
                    self.sends.append((self.t, decision.level))
                self.reports.append((self.t, self.th0, decision))
            self.box.step(step, self.light if self.light_on else 0, self.blower.level)
            self.t += step
        return self

    def since(self, t0):
        return [(t, th0, d) for t, th0, d in self.reports if t >= t0]


class SetpointControlTests(unittest.TestCase):
    """JO-08: warm, hold an hour, step the setpoint, and an unreachable setpoint."""

    def setUp(self):
        self.config = dataclasses.replace(HW1, kp=TEST_KP)

    def assert_sends_follow_the_rules(self, loop, config):
        light_limits = (config.min_level, 255)
        for (t0, a), (t1, b) in zip(loop.sends, loop.sends[1:]):
            with self.subTest(t=t1):
                if (t0, a) == loop.sends[0]:
                    continue        # the kick's end goes at once (JO-20)
                self.assertGreaterEqual(t1 - t0, config.send_interval_s - 1e-9, "M106 more often than every 2 s")
                self.assertTrue(abs(b - a) >= config.deadband_levels or b in light_limits,
                                f"{a} -> {b} is inside the deadband")

    def test_a_warm_up_holds_min_level_then_overshoots_at_most_1_c(self):
        loop = Loop(self.config).run(1800)
        setpoint = self.config.setpoint_c
        warming = [(t, th0, d) for t, th0, d in loop.reports if d.mode != "kick"
                   and t < next(t for t, th0, d in loop.reports if th0 >= setpoint)]
        self.assertTrue(warming)
        self.assertEqual({d.level for _, _, d in warming}, {self.config.min_level},
                         "the blower left min_level before TH0 reached the setpoint")
        overshoot = max(th0 for _, th0, _ in loop.reports) - setpoint
        self.assertLessEqual(overshoot, 1.0)
        self.assertTrue(all(d.level >= self.config.min_level for _, _, d in loop.reports))

    def test_a_at_hw1_placeholder_gains(self):
        # Recorded for the architect (TL-MFDIG-05 Phase A, finding 1): the
        # placeholder gains warm and hold, but overshoot more than JO-08 (a)
        # allows. The high override (setpoint + 3 C) is not reached.
        loop = Loop(HW1).run(3600)
        overshoot = max(th0 for _, th0, _ in loop.reports) - HW1.setpoint_c
        self.assertGreater(overshoot, 1.0)
        self.assertLess(overshoot, HW1.override_c)
        self.assertNotIn("override", {d.mode for _, _, d in loop.reports})
        held = [th0 for _, th0, _ in loop.since(2400)]
        self.assertLessEqual(max(abs(th0 - HW1.setpoint_c) for th0 in held), 0.3)

    def test_b_holds_for_a_simulated_hour(self):
        loop = Loop(self.config).run(1800)
        start = loop.t
        sends_before = len(loop.sends)
        loop.run(3600)
        held = loop.since(start)
        band = [th0 - self.config.setpoint_c for _, th0, _ in held]
        self.assertLessEqual(max(map(abs, band)), 0.3, (min(band), max(band)))
        self.assert_sends_follow_the_rules(loop, self.config)
        self.assertLess(len(loop.sends) - sends_before, 3600 / self.config.send_interval_s)
        self.assertFalse(any(d.saturated for _, _, d in held))

    def test_c_setpoint_step_settles_without_windup(self):
        loop = Loop(self.config).run(1800)
        loop.blower.cfg = dataclasses.replace(self.config, setpoint_c=38.0)
        step = loop.t
        loop.run(3600)
        after = loop.since(step)
        self.assertTrue(all(self.config.min_level <= loop.blower.integral <= 255 for _ in after))
        settled = [th0 for t, th0, _ in after if t >= step + 1200]
        self.assertLessEqual(max(abs(th0 - 38.0) for th0 in settled), 0.3)
        undershoot = 38.0 - min(th0 for _, th0, _ in after)
        self.assertLessEqual(undershoot, 1.0, "windup: the integral overshot the new setpoint")
        self.assert_sends_follow_the_rules(loop, self.config)

    def test_d_unreachable_setpoint_saturates(self):
        # Full blower holds the box at 37.7 C at P128 (TL-MFDIG-03 R2).
        config = dataclasses.replace(HW1, setpoint_c=36.0)
        loop = Loop(config).run(3600)
        last = loop.reports[-1][2]
        self.assertEqual((last.level, last.limit), (255, "max"))
        self.assertTrue(last.saturated)
        # saturated means the output has stayed at 255 for more than ti_s.
        since = None
        for t, _, d in loop.reports:
            if d.mode == "kick":
                continue
            since = (since if since is not None else t) if d.output >= 255 else None
            with self.subTest(t=t):
                self.assertEqual(d.saturated, since is not None and t - since > config.ti_s)
        self.assertIsNotNone(since)
        self.assertAlmostEqual(loop.th0, 37.7, delta=0.1)

    def test_never_below_min_level_with_the_light_on(self):
        for kp, ti_s in ((HW1.kp, HW1.ti_s), (TEST_KP, HW1.ti_s), (300, 30)):
            with self.subTest(kp=kp, ti_s=ti_s):
                loop = Loop(dataclasses.replace(HW1, kp=kp, ti_s=ti_s)).run(3600)
                self.assertGreaterEqual(min(d.level for _, _, d in loop.reports), HW1.min_level)

    def test_light_off_runs_full_until_cool_then_stops(self):
        loop = Loop(self.config).run(1800)
        loop.light_on = False
        off = loop.t
        loop.run(3600)
        after = loop.since(off)
        cool = next(t for t, th0, _ in after if th0 < self.config.cool_off_c)
        self.assertTrue(all(d.level == 255 and d.mode == "cooling" for t, _, d in after if t < cool))
        self.assertTrue(all(d.level == 0 and d.mode == "off" for t, _, d in after if t > cool + 2.5))
        self.assertIsNone(loop.blower.integral, "the controller stops with the light")
        # It stays off: no chatter around cool_off_c.
        self.assertEqual([level for t, level in loop.sends if t >= off], [255, 0])

    def test_override_at_setpoint_plus_override_c(self):
        blower = Blower(self.config)
        blower.update(0.0, 30.0, True)
        hot = self.config.setpoint_c + self.config.override_c
        for t, th0 in ((1.0, hot - 0.01), (3.0, hot), (5.0, hot + 5.0)):
            decision = blower.update(t, th0, True)
            with self.subTest(th0=th0):
                expected = th0 >= hot
                self.assertEqual(decision.mode == "override", expected)
                if expected:
                    self.assertEqual(decision.output, 255)
        decision = blower.update(7.0, hot, False)
        self.assertEqual((decision.output, decision.mode), (255, "cooling"))
        cold = Blower(self.config)
        self.assertEqual(cold.update(0.0, 25.0, False).output, 0)
        self.assertEqual(cold.update(1.0, hot, False).output, 255, "override applies with the light off")

    def test_client_request_raises_never_lowers(self):
        blower = Blower(self.config)
        blower.update(0.0, 30.0, True)
        blower.update(1.0, 30.0, True)
        self.assertEqual(blower.level, self.config.min_level)
        blower.request(200)
        self.assertEqual(blower.update(3.0, 30.0, True).level, 200)
        blower.request(0)
        self.assertEqual(blower.update(5.0, 30.0, True).level, self.config.min_level)
        blower.request(10)
        decision = blower.update(7.0, 30.0, True)
        self.assertEqual(decision.level, self.config.min_level, "a request lowered the blower")


class KickTests(unittest.TestCase):
    """JO-20: blower start from off."""

    def test_first_m106_is_the_kick_then_the_controller(self):
        loop = Loop(HW1)
        self.assertEqual(loop.blower.level, 0)
        loop.run(10)
        (t0, first), (t1, second) = loop.sends[:2]
        self.assertEqual((t0, first), (0.0, HW1.kick_level))
        self.assertAlmostEqual(t1 - t0, HW1.kick_ms / 1000, delta=0.25)
        self.assertEqual(second, HW1.min_level, "cold box: the controller's level is min_level")
        self.assertTrue(all(level >= HW1.min_level for _, level in loop.sends))

    def test_no_kick_when_already_running_or_disabled(self):
        loop = Loop(HW1)
        loop.blower.force(-5.0, 255)        # still cooling from an earlier light-off
        loop.run(10)
        self.assertNotIn("kick", {d.mode for _, _, d in loop.reports})
        loop = Loop(dataclasses.replace(HW1, kick_ms=0)).run(10)
        self.assertEqual(loop.sends[0], (0.0, HW1.min_level), "no kick: the controller's level at once")

    def test_kick_against_a_hot_box_is_full(self):
        loop = Loop(HW1, start=HW1.setpoint_c + HW1.override_c + 1).run(1)
        self.assertEqual(loop.sends[0][1], 255)


if __name__ == "__main__":
    unittest.main()
