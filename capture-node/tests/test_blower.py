"""TH0 setpoint control (DN-MFDIG-16 9.3) against the light-bed model.

TP-MFDIG-05 JO-08 and JO-20, at the gains hw1-marlin.yaml ships, so a gain
change is tested as shipped. The controller has no I/O, so these loops run
hours of simulated time in milliseconds: the model is stepped every 0.25 s,
TH0 is read every report interval (M155 S2) at Marlin's two decimals, and
the controller is evaluated at each report and at the end of a kick.

The model is fitted to TL-MFDIG-05 R1 on HW1 (tests/fit_thermal_box.py);
ModelMatchesBench checks it against R1's overshoot and settling time.
"""

import dataclasses
import unittest

import fit_thermal_box
import support
from agent import nodeconfig
from agent.supervisor.blower import Blower
from thermal_box import ThermalBox


HW1 = nodeconfig.load(support.ROOT / "config" / "hw1-marlin.yaml").supervisor.blower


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
        self.config = HW1

    def assert_sends_follow_the_rules(self, loop, config):
        light_limits = (config.min_level, 255)
        for (t0, a), (t1, b) in zip(loop.sends, loop.sends[1:]):
            with self.subTest(t=t1):
                if (t0, a) == loop.sends[0]:
                    continue        # the kick's end goes at once (JO-20)
                self.assertGreaterEqual(t1 - t0, config.send_interval_s - 1e-9, "M106 more often than every 2 s")
                self.assertTrue(abs(b - a) >= config.deadband_levels or b in light_limits,
                                f"{a} -> {b} is inside the deadband")

    def test_a_warm_up_holds_min_level_until_the_setpoint(self):
        loop = Loop(self.config).run(3600)
        setpoint = self.config.setpoint_c
        warming = [(t, th0, d) for t, th0, d in loop.reports if d.mode != "kick"
                   and t < next(t for t, th0, d in loop.reports if th0 >= setpoint)]
        self.assertTrue(warming)
        self.assertEqual({d.level for _, _, d in warming}, {self.config.min_level},
                         "the blower left min_level before TH0 reached the setpoint")
        self.assertTrue(all(d.level >= self.config.min_level for _, _, d in loop.reports))
        overshoot = max(th0 for _, th0, _ in loop.reports) - setpoint
        self.assertLess(overshoot, self.config.override_c)
        self.assertNotIn("override", {d.mode for _, _, d in loop.reports})
        held = [th0 for _, th0, _ in loop.since(2400)]
        self.assertLessEqual(max(abs(th0 - setpoint) for th0 in held), 0.3)

    @unittest.expectedFailure
    def test_a_overshoot_at_most_1_c(self):
        # Fails at the shipped placeholder gains (kp 30, ti_s 180, min_level
        # 47): the model fitted to R1 overshoots 1.45 C from 23 C, and R1 on
        # the bench overshot 1.12 C at min_level 64 (TL-MFDIG-05 Phase A,
        # finding 6). The gains are retuned on HW1.5's blower
        # (handoff-supervisor Part 2); remove the decorator when this passes.
        loop = Loop(self.config).run(1800)
        overshoot = max(th0 for _, th0, _ in loop.reports) - self.config.setpoint_c
        self.assertLessEqual(overshoot, 1.0)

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
        # Full blower's equilibrium is above this setpoint: 37.4 C at P128 on
        # the model, 37.7 C in TL-MFDIG-03 R2.
        self.assertGreater(loop.box.equilibrium(128, 255), config.setpoint_c)
        self.assertAlmostEqual(loop.th0, loop.box.equilibrium(128, 255), delta=0.1)

    def test_never_below_min_level_with_the_light_on(self):
        for kp, ti_s in ((HW1.kp, HW1.ti_s), (4 * HW1.kp, HW1.ti_s), (300, 30)):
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


class FourWireFanTests(unittest.TestCase):
    """A 4-wire fan that idles at PWM 0 (HW1.5's 9733): min_level 0, no kick."""

    def setUp(self):
        self.config = dataclasses.replace(HW1, min_level=0, kick_ms=0)

    def test_warms_with_the_fan_idling_then_holds(self):
        loop = Loop(self.config).run(3600)
        self.assertNotIn("kick", {d.mode for _, _, d in loop.reports})
        reached = next(t for t, th0, _ in loop.reports if th0 >= self.config.setpoint_c)
        self.assertEqual({d.level for t, _, d in loop.reports if t < reached - 120}, {0},
                         "the fan left idle long before TH0 neared the setpoint")
        self.assertTrue(loop.sends, "the controller never raised the fan")
        held = [th0 for _, th0, _ in loop.since(2400)]
        self.assertLessEqual(max(abs(th0 - self.config.setpoint_c) for th0 in held), 0.3)
        self.assertTrue(all(0 <= d.level <= 255 for _, _, d in loop.reports))

    def test_light_off_cools_then_returns_to_idle(self):
        loop = Loop(self.config).run(1800)
        loop.light_on = False
        loop.run(3600)
        self.assertEqual(loop.blower.level, 0)
        self.assertIn(255, [level for _, level in loop.sends])


class ModelMatchesBench(unittest.TestCase):
    """The light-bed model against TL-MFDIG-05 R1 on HW1 (2026-12-08)."""

    def test_replays_r1_within_a_quarter_degree(self):
        record = fit_thermal_box.read_r1()
        self.assertLess(fit_thermal_box.rms(record), 0.25)

    def test_r1_overshoot_and_settling_under_r1_gains(self):
        # Acceptance (handoff-supervisor Part 1, item 3): at kp 30 and ti_s
        # 180, overshoot within 0.5 C of R1's 1.12 C and settling time within
        # 25 % of R1's 23.8 min, by the JO-05 warm-up rule.
        overshoot, settled = fit_thermal_box.r1_closed_loop()
        self.assertAlmostEqual(overshoot, fit_thermal_box.R1_OVERSHOOT_C, delta=0.5)
        self.assertIsNotNone(settled)
        self.assertAlmostEqual(settled, fit_thermal_box.R1_SETTLE_S, delta=0.25 * fit_thermal_box.R1_SETTLE_S)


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
