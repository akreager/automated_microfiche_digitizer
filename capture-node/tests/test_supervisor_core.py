"""The supervisor's rules in simulated time (DN-MFDIG-16 9.4, 9.5).

TP-MFDIG-05 JO-10 and JO-11 at HW1's values, unscaled: three 2 s report
intervals, the 10 s M105 wait, the 30 s runaway slope. Also the link and
light-idle timers behind JO-07 and JO-09. The core has no clock, so each test
passes the time.
"""

import dataclasses
import unittest

import support
from agent import errors, nodeconfig
from agent.errors import CommandError
from agent.supervisor.core import Core, ceiling, runaway


HW1 = nodeconfig.load(support.ROOT / "config" / "hw1-marlin.yaml")


def kinds(actions):
    return [action.kind for action in actions]


class CoreTestCase(unittest.TestCase):
    config = HW1

    def setUp(self):
        self.core = Core(self.config)
        self.assertEqual(kinds(self.core.start(0.0)), ["report", "query"])
        self.core.reading(0.1, 23.0)
        self.core.link_activity(0.1, busy=False)

    def light_on(self, t, level=128):
        """Light on, and the end of the blower's start kick."""
        self.core.light_request(t, level)
        return self.core.tick(t + 0.6)

    def fresh(self, start, end, th0=23.0):
        """Readings every 2 s, so TH0 never goes stale."""
        t = start
        while t <= end + 1e-9:
            self.core.reading(t, th0)
            t += 2.0

    def readings(self, start, end, value, step=2.0):
        """Readings every step from start to end; value(t) gives TH0. Returns
        every action, with the time."""
        out, t = [], start
        while t <= end + 1e-9:
            out += [(t, action) for action in self.core.reading(t, value(t))]
            out += [(t, action) for action in self.core.tick(t)]
            t += step
        return out


class StaleSensorTests(CoreTestCase):
    """JO-10."""

    def go_stale(self):
        """Light on at 1 s with no reading after: stale at 6.2 s, then M105."""
        self.light_on(1.0)
        self.assertEqual(self.core.tick(6.0), [], "2 s reports: not stale at 5.9 s")
        actions = self.core.tick(6.2)
        self.assertEqual([tuple(a)[:1] if a.kind == "light_off" else tuple(a) for a in actions],
                         [("light_off",), ("blower", 255), ("query",)])
        self.assertFalse(self.core.light)
        with self.assertRaises(CommandError) as caught:
            self.core.light_request(6.5, 128)
        self.assertEqual(caught.exception.code, errors.THERMAL_SENSOR)

    def test_stale_after_three_intervals_then_m105(self):
        self.go_stale()

    def test_a_reading_after_m105_keeps_the_relay(self):
        self.go_stale()
        self.core.reading(9.0, 24.0)
        self.assertEqual([a for a in self.core.tick(20.0) if a.kind == "drop"], [])
        self.assertTrue(self.core.running)
        self.assertFalse(self.core.light, "nothing turns the light back on")

    def test_b_no_reading_drops_the_relay(self):
        self.go_stale()
        self.assertEqual([a for a in self.core.tick(16.2) if a.kind == "drop"], [], "10 s after M105, not yet")
        [drop] = [a for a in self.core.tick(16.3) if a.kind == "drop"]
        code, cause, message, details = drop.args
        self.assertEqual((code, cause), (errors.THERMAL_SENSOR, "thermal_sensor"))
        self.assertEqual(details["th0"], 23.0, "the last reading stays in the fault")
        self.assertAlmostEqual(details["th0_age_s"], 16.2, places=1)
        self.assertFalse(self.core.running)
        self.assertEqual(self.core.tick(30.0), [], "nothing more after the drop")
        self.core.stop()
        self.assertEqual(self.core.tripped, "thermal_sensor")

    def test_no_first_reading(self):
        core = Core(self.config)
        core.start(0.0)
        self.assertIn("query", kinds(core.tick(6.1)))
        self.assertIn("drop", kinds(core.tick(16.2)))


class RunawayTests(CoreTestCase):
    """JO-11. Each case starts at its own temperature: the 30 s slope must
    not see the 23 C of a cold start."""

    def setUp(self):
        self.core = Core(self.config)
        self.core.start(0.0)

    def rising(self, start_c, per_s):
        return lambda t: round(start_c + per_s * (t - 10.0), 2)

    def drops(self, actions):
        return [(t, a) for t, a in actions if a.kind == "drop"]

    def test_rule(self):
        config = self.config.supervisor
        self.assertTrue(runaway(config, 55.0, 54.8, 255), "(a)")
        self.assertFalse(runaway(config, 55.0, 55.0, 255), "(b) flat")
        self.assertFalse(runaway(config, 56.0, 55.0, 200), "(c) blower below 255")
        self.assertFalse(runaway(config, 54.9, 50.0, 255), "below 55 C")
        self.assertFalse(runaway(config, 56.0, None, 255), "no reading 30 s old")
        self.assertFalse(runaway(config, 55.0, 54.81, 255), "0.19 C in 30 s")
        self.assertFalse(ceiling(config, 70.0), "(d) the ceiling is off in HW1's config")
        self.assertTrue(ceiling(dataclasses.replace(config, ceiling_c=60.0), 60.0))

    def test_a_rising_with_the_blower_at_255_drops(self):
        actions = self.readings(0.0, 200.0, self.rising(50.0, 0.05))   # 1.5 C in 30 s
        [(t, drop)] = self.drops(actions)
        code, cause, message, details = drop.args
        self.assertEqual((code, cause), (errors.THERMAL_RUNAWAY, "thermal_runaway"))
        self.assertGreaterEqual(details["th0"], 55.0)
        self.assertGreaterEqual(details["th0"] - details["th0_earlier"], 0.2)
        self.assertEqual(details["blower_level"], 255, "the override had the blower at 255")
        self.assertAlmostEqual(t, 110.0, delta=2.0)

    def test_b_flat_at_55_does_not_drop(self):
        actions = self.readings(0.0, 300.0, lambda t: 55.0)
        self.assertEqual(self.drops(actions), [])
        self.assertTrue(self.core.running)

    def test_c_blower_below_255_does_not_drop(self):
        # With a valid config the override has the blower at 255 long before
        # 55 C, so the core can reach this case only if a send is held back.
        self.core.reading(9.5, 50.0)        # the override sends 255 ...
        self.core.blower.force(9.6, 200)    # ... which this test holds back
        actions = self.core.reading(40.0, 56.0)
        self.assertNotIn("drop", kinds(actions), "the blower was commanded 200, not 255")
        self.assertIn(("blower", 255), [tuple(a) for a in actions])
        self.assertIn("drop", kinds(self.core.reading(42.0, 56.3)), "at 255 and still rising: (a)")

    def test_d_ceiling(self):
        slow = lambda t: min(round(59.0 + 0.004 * t, 2), 60.0)   # 0.12 C in 30 s, then stalls
        actions = self.readings(0.0, 600.0, slow)
        self.assertEqual(self.drops(actions), [], "ceiling off: no drop")
        config = dataclasses.replace(self.config, supervisor=dataclasses.replace(self.config.supervisor,
                                                                                 ceiling_c=60.0))
        self.core = Core(config)
        self.core.start(0.0)
        actions = self.readings(0.0, 600.0, slow)
        [(t, drop)] = self.drops(actions)
        self.assertEqual(drop.args[:2], (errors.THERMAL_RUNAWAY, "thermal_ceiling"))
        self.assertEqual(drop.args[3]["th0"], 60.0)


class LinkAndLightTests(CoreTestCase):
    """The timers behind JO-07 and JO-09."""

    def test_link_timeout_needs_no_request_in_flight(self):
        self.light_on(1.0)
        self.fresh(2.0, 60.0)
        self.core.link_activity(1.0, busy=True)       # a long command, e.g. motion.home
        self.core.capture(30.0)
        self.assertNotIn("light_off", kinds(self.core.tick(30.0)))
        self.core.link_activity(31.0, busy=False)     # its reply
        self.assertEqual(self.core.tick(46.0), [])
        actions = self.core.tick(46.1)
        self.assertEqual(kinds(actions)[0], "light_off")
        self.assertIn("stop", kinds(actions))
        self.assertFalse(self.core.link_up)
        self.assertEqual(self.core.tick(60.0), [], "once")

    def test_disconnect_turns_the_light_off_without_a_stop(self):
        self.light_on(1.0)
        self.core.blower_request(1.5, 200)
        actions = self.core.link_lost(2.0, "client disconnected")
        self.assertEqual(kinds(actions)[0], "light_off")
        self.assertNotIn("stop", kinds(actions), "the socket watchdog stops motion on disconnect")
        self.assertEqual(self.core.blower.requested, 0, "the client's request goes with the link")
        self.core.link_activity(3.0, busy=False)
        self.assertFalse(self.core.light, "reconnecting does not turn the light on")

    def test_light_idle(self):
        self.light_on(1.0)
        self.fresh(2.0, 90.0)
        self.core.capture(30.0)
        self.core.link_activity(80.0, busy=False)
        self.assertNotIn("light_off", kinds(self.core.tick(90.0)))
        self.assertEqual(kinds(self.core.tick(90.1))[0], "light_off")

    def test_fault_turns_the_light_off(self):
        self.light_on(1.0)
        self.assertEqual(kinds(self.core.fault(2.0, errors.FAULTED))[0], "light_off")
        self.core.reading(2.5, 23.0)
        self.light_on(3.0)
        self.core._drop(errors.THERMAL_RUNAWAY, "thermal_runaway", "test", {})
        self.assertEqual(self.core.fault(4.0, errors.THERMAL_RUNAWAY), [],
                         "after its own relay drop the core sends no light-off")

    def test_light_off_starts_the_cooling_rule(self):
        self.core.reading(2.0, 41.0)
        blower = self.config.supervisor.blower
        self.assertEqual([tuple(a) for a in self.light_on(2.5)], [("blower", blower.min_level + blower.kp)],
                         "min_level + kp * 1 C")
        actions = self.core.light_off(5.2, "test")
        self.assertEqual([tuple(a) for a in actions], [("light_off", "test"), ("blower", 255)])


if __name__ == "__main__":
    unittest.main()
