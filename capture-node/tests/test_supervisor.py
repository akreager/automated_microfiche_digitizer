"""The supervisor on the node, through the command socket and the fake
Marlin (DN-MFDIG-16 9; TP-MFDIG-05 JO-07, JO-09 to JO-12, JO-19, JO-20).

Timers run at 1/10 of HW1's (support.supervised_config): TH0 every 0.2 s,
the M105 wait 1 s, the runaway slope 3 s, the link timeout 1.5 s, a 50 ms
kick and light_off_timeout_s 1 s. A second client, which never holds the
session, watches status and events, so watching is not link activity.
"""

import json
import tempfile
import time
import unittest
from pathlib import Path

import support
from mfdig_client import NodeError
from thermal_box import Th0Script


MIN_LEVEL = support.SUPERVISOR["blower"]["min_level"]


class SupervisorTestCase(unittest.TestCase):
    supervisor = {}
    blower = {}
    job = {}
    th0_points = None       # a Th0Script from before relay.on, instead of 23 C

    def setUp(self):
        self.sim = support.simulator("marlin")
        self.addCleanup(self.sim.close)
        if self.th0_points is not None:
            self.sim.th0_model = Th0Script(self.th0_points)
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.staging = Path(staging.name)
        self.config = support.supervised_config(self.sim.path, staging_dir=self.staging,
                                                supervisor=self.supervisor, blower=self.blower, job=self.job,
                                                camera={"buffer_count": 1})
        self.harness = support.ServerHarness(self.config, z_source=lambda: self.sim.motion.current()["z"])
        self.addCleanup(self.harness.close)
        self.client = self.harness.client()
        self.addCleanup(self.client.close)
        self.watcher = self.harness.client()
        self.addCleanup(self.watcher.close)
        self.client.claim()
        self.client.call("relay.on")

    # ----------------------------------------------------------- helpers

    def status(self):
        return self.watcher.call("system.status")[0]

    def wait_for(self, predicate, timeout=5.0, what="condition"):
        deadline = time.monotonic() + timeout
        while True:
            status = self.status()
            if predicate(status):
                return status
            if time.monotonic() > deadline:
                self.fail(f"timed out waiting for {what}: {status}")
            time.sleep(0.01)

    def events(self, name):
        self.status()       # collects the events broadcast so far
        return [event for event in self.watcher.events if event["event"] == name]

    def sent(self, prefix, since=0.0):
        """(time, line) for lines starting with prefix, received after since."""
        return [(t, line) for t, line in list(self.sim.timeline) if line.startswith(prefix) and t >= since]

    def assertCode(self, code, cmd, **params):
        with self.assertRaises(NodeError) as caught:
            self.client.call(cmd, **params)
        self.assertEqual(caught.exception.code, code, caught.exception)
        return caught.exception

    def light_on(self):
        before = time.monotonic()
        result, _ = self.client.call("io.backlight", state="on")
        self.wait_for(lambda s: self.sent(f"M106 P0 S{MIN_LEVEL}", before), what="the controller's level after the kick")
        return result

    def blower_levels_while_lit(self):
        """Every blower level the fake received while its case light was on."""
        levels, lit = [], False
        for _, line in list(self.sim.timeline):
            if line.startswith("M355"):
                lit = line.startswith("M355 S1")
            elif lit and line.startswith("M106 P0 S"):
                levels.append(int(line.rsplit("S", 1)[1]))
            elif lit and line.startswith("M107 P0"):
                levels.append(0)
        return levels


class SupervisionTests(SupervisorTestCase):
    def test_relay_on_starts_reports_and_reads_th0(self):
        received = self.sim.received
        self.assertEqual(received[received.index("M155 S0.2") + 1], "M105", "a reading before relay.on returns")
        supervisor = self.status()["supervisor"]
        self.assertTrue(supervisor["running"])
        self.assertEqual(supervisor["th0"], 23.0)
        self.assertEqual(supervisor["config"]["blower"]["setpoint_c"], 40.0)
        self.assertEqual(supervisor["config"]["report_interval_s"], 0.2)
        self.assertEqual((supervisor["light"]["on"], supervisor["blower"]["level"]), (False, 0))
        time.sleep(0.5)
        thermal = self.events("thermal")
        self.assertGreaterEqual(len(thermal), 2)
        data = thermal[-1]["data"]
        self.assertEqual({key: data[key] for key in ("th0", "setpoint", "error", "level", "light", "mode")},
                         {"th0": 23.0, "setpoint": 40.0, "error": -17.0, "level": 0, "light": False, "mode": "off"})
        self.assertIn("limit", data)
        self.assertIn("saturated", data)
        self.assertEqual(self.sent("M106"), [], "a cold box with the light off needs no blower")

    def test_jo20_light_on_kicks_the_blower_first(self):
        before = time.monotonic()
        result, _ = self.client.call("io.backlight", state="on")
        self.assertEqual(result["sent"], ["M355 S1 P128"])
        (kick_at, kick), = self.sent("M106", before)[:1]
        self.assertEqual(kick, "M106 P0 S255", "the first M106 is kick_level")
        light_at = self.sent("M355 S1", before)[0][0]
        self.assertLess(kick_at, light_at, "the blower starts before the light")
        self.wait_for(lambda s: len(self.sent("M106", before)) >= 2, what="the end of the kick")
        end_at, level = self.sent("M106", before)[1]
        self.assertEqual(level, f"M106 P0 S{MIN_LEVEL}", "then the controller's level: min_level for a cold box")
        self.assertAlmostEqual(end_at - kick_at, 0.050, delta=0.04)
        self.client.call("io.backlight", state="off")
        self.wait_for(lambda s: self.sent("M107 P0", before), what="blower off below cool_off_c")
        self.assertGreaterEqual(min(self.blower_levels_while_lit()), MIN_LEVEL, "below min_level with the light on")

    def test_jo09_requests_go_through_the_supervisor(self):
        # A blower request may raise the blower; with the light off and a cold
        # box the supervisor's own level is 0, so a client can run it (R1 Q3).
        result, _ = self.client.call("io.output", name="led_fan", level=100)
        self.assertEqual((result["sent"], result["level"], result["requested"]), (["M106 P0 S100"], 100, 100))
        result, _ = self.client.call("io.output", name="led_fan", state="off")
        self.assertEqual((result["sent"], result["level"]), (["M107 P0"], 0))
        # io.output name=backlight is a light request like io.backlight.
        before = time.monotonic()
        result, _ = self.client.call("io.output", name="backlight", level=200)
        self.assertEqual(result["sent"], ["M355 S1 P200"])
        self.assertLess(self.sent("M106 P0 S255", before)[0][0], self.sent("M355 S1 P200", before)[0][0])
        self.wait_for(lambda s: s["supervisor"]["blower"]["level"] == MIN_LEVEL, what="min_level")
        # With the light on a request cannot lower the blower below the supervisor's level.
        result, _ = self.client.call("io.output", name="led_fan", level=20)
        self.assertEqual((result["sent"], result["level"]), ([], MIN_LEVEL))
        result, _ = self.client.call("io.output", name="led_fan", level=180)
        self.assertEqual((result["sent"], result["level"]), (["M106 P0 S180"], 180))
        result, _ = self.client.call("io.output", name="led_fan", level=0)
        self.assertEqual((result["sent"], result["level"]), ([f"M106 P0 S{MIN_LEVEL}"], MIN_LEVEL))
        self.assertGreaterEqual(min(self.blower_levels_while_lit()), MIN_LEVEL)
        for params, code in (({"level": 256}, "INVALID_PARAMS"), ({"level": -1}, "INVALID_PARAMS"),
                             ({"state": "fast"}, "UNKNOWN_OUTPUT"), ({}, "INVALID_PARAMS")):
            with self.subTest(params=params):
                self.assertCode(code, "io.output", name="led_fan", **params)

    def test_jo09_light_idle(self):
        self.harness.run(self._set_light_idle(0.4))
        self.light_on()
        for _ in range(6):                  # captures keep the light on
            self.client.call("still.roi")
            last = time.monotonic()
            time.sleep(0.1)
        self.assertTrue(self.sim.case_light_on)
        # The supervisor clears its light flag before the off line reaches the controller.
        status = self.wait_for(lambda s: not s["supervisor"]["light"]["on"] and self.sent("M355 S0"),
                               what="light idle")
        off_at = self.sent("M355 S0")[0][0]
        self.assertGreaterEqual(off_at - last, 0.4 - 0.05)
        self.assertLess(off_at - last, 0.4 + 0.25, "light-off later than one supervisor tick")
        self.assertFalse(self.sim.case_light_on)
        self.assertTrue(status["relay"]["on"])

    async def _set_light_idle(self, seconds):
        import dataclasses
        node = self.harness.node
        node.supervisor.core.job = dataclasses.replace(node.supervisor.core.job, light_idle_s=seconds)

    def test_jo09_fault_turns_the_light_off(self):
        self.client.call("motion.home")
        self.light_on()
        self.sim.kill()
        status = self.wait_for(lambda s: not self.sim.case_light_on, what="light off after the alarm")
        self.assertEqual(status["motion"]["fault"]["code"], "FAULTED")
        self.assertFalse(status["supervisor"]["light"]["on"])
        self.assertTrue(status["relay"]["on"], "a controller alarm keeps the relay on (12)")

    def test_jo10_light_needs_a_fresh_reading(self):
        self.sim.th0_reports = False
        self.sim.th0_model.value = None
        self.wait_for(lambda s: s["supervisor"]["stale"], what="stale TH0")
        error = self.assertCode("THERMAL_SENSOR", "io.backlight", state="on")
        self.assertFalse(self.sim.case_light_on)
        self.assertIsNotNone(error)


class FourWireFanTests(SupervisorTestCase):
    """min_level 0 and no kick: a 4-wire fan that idles at PWM 0 (HW1.5)."""
    blower = {"min_level": 0, "kick_ms": 0}

    def test_light_on_with_the_fan_idling(self):
        before = time.monotonic()
        result, _ = self.client.call("io.backlight", state="on")
        self.assertEqual(result["blower"], 0)
        self.assertEqual(self.sent("M355 S1 P128", before)[0][1], "M355 S1 P128")
        time.sleep(0.5)
        self.assertEqual(self.sent("M106", before), [], "a cold box: the fan stays at idle, no kick")
        supervisor = self.status()["supervisor"]
        self.assertTrue(supervisor["light"]["on"])
        self.assertEqual((supervisor["blower"]["level"], supervisor["config"]["blower"]["min_level"]), (0, 0))
        self.client.call("io.backlight", state="off")
        self.wait_for(lambda s: not s["supervisor"]["light"]["on"], what="light off")


class LinkLossTests(SupervisorTestCase):
    """JO-07."""

    job = {"link_timeout_s": 0.5}

    def start_move(self):
        """Home, light on, and a long unwaited move (2 s at 600 mm/min)."""
        self.client.call("motion.home")
        self.light_on()
        self.client.call("motion.move", z=20.0, wait=False)
        self.assertTrue(self.sim.motion.busy())

    def test_tcp_drop_mid_move(self):
        self.start_move()
        dropped = time.monotonic()
        self.client.close()
        status = self.wait_for(lambda s: not s["supervisor"]["light"]["on"] and not self.sim.case_light_on,
                               what="light off after the drop")
        off_at = self.sent("M355 S0")[0][0]
        self.assertLess(off_at - dropped, 0.1, "light-off waited")
        self.assertTrue(self.sent("M410"), "the watchdog stopped motion")
        self.assertFalse(status["supervisor"]["link"]["up"])
        self.assertTrue(status["relay"]["on"])
        # The cold box needs no blower once the light is off.
        self.wait_for(lambda s: s["supervisor"]["blower"]["level"] == 0, what="blower off below cool_off_c")
        # Reconnecting does not turn the light back on.
        again = self.harness.client()
        self.addCleanup(again.close)
        again.claim()
        again.call("system.status")
        time.sleep(0.3)
        self.assertFalse(self.sim.case_light_on)
        self.assertEqual(len(self.sent("M355 S1")), 1)

    def test_silent_session_holder(self):
        self.start_move()
        quiet = time.monotonic()
        self.wait_for(lambda s: not self.sim.case_light_on, what="light off after link_timeout_s")
        off_at = self.sent("M355 S0")[0][0]
        self.assertGreaterEqual(off_at - quiet, 0.5 - 0.05)
        self.assertLess(off_at - quiet, 0.5 + 0.15, "later than one supervisor tick")
        self.assertTrue(self.sent("M410"), "motion stopped on link loss")
        self.assertFalse(self.status()["supervisor"]["link"]["up"])
        # The next request restores the link; the light stays off.
        self.client.call("system.ping")
        self.assertTrue(self.status()["supervisor"]["link"]["up"])
        self.assertFalse(self.sim.case_light_on)

    def test_a_request_in_flight_is_not_silence(self):
        self.client.call("motion.home")
        self.light_on()
        started = time.monotonic()
        self.client.call("motion.move", z=20.0)     # 2 s, four link timeouts
        self.assertGreater(time.monotonic() - started, 1.5)
        self.assertTrue(self.sim.case_light_on, "the link timed out during a request in flight")
        self.assertEqual(self.sent("M410"), [])


class StaleSensorTests(SupervisorTestCase):
    """JO-10."""

    def test_a_reading_after_m105(self):
        self.light_on()
        self.sim.th0_reports = False        # reports stop; M105 still answers
        stopped = time.monotonic()
        self.wait_for(lambda s: not self.sim.case_light_on, what="light off")
        off_at = self.sent("M355 S0")[0][0]
        self.assertAlmostEqual(off_at - stopped, 3 * 0.2, delta=0.2)
        self.wait_for(lambda s: self.sent("M106 P0 S255", off_at) and self.sent("M105", off_at - 0.05),
                      what="blower 255 and M105 after the light-off")
        time.sleep(1.5)                     # past stale_query_s
        status = self.status()
        self.assertTrue(status["relay"]["on"], "M105 answered, so the relay stays on")
        self.assertIsNone(status["motion"]["fault"])
        self.assertFalse(self.sim.case_light_on, "nothing turned the light back on")
        self.assertEqual(self.events("power"), [])

    def test_b_no_reading_drops_the_relay(self):
        telemetry = self.staging / "telemetry.jsonl"
        self.harness.run(self._telemetry(telemetry))
        self.light_on()
        time.sleep(0.3)
        self.sim.th0_model.value = None     # dead sensor: no reports, M105 answers bare ok
        dead = time.monotonic()
        status = self.wait_for(lambda s: not s["relay"]["on"], what="relay drop")
        self.assertAlmostEqual(time.monotonic() - dead, 3 * 0.2 + 1.0, delta=0.4)
        fault = status["motion"]["fault"]
        self.assertEqual(fault["code"], "THERMAL_SENSOR")
        self.assertEqual(fault["th0"], 23.0, "the last reading stays in the fault")
        self.assertGreater(fault["th0_age_s"], 1.4)
        [power] = self.events("power")
        self.assertEqual((power["data"]["on"], power["data"]["cause"], power["data"]["th0"]),
                         (False, "thermal_sensor", 23.0))
        self.assertTrue(self.sent("M355 S0"), "the light went off before the relay dropped")
        time.sleep(0.5)
        self.assertFalse(self.status()["relay"]["on"], "nothing re-energizes the relay")
        self.harness.run(self._stop_telemetry())
        records = [json.loads(line) for line in telemetry.read_text().splitlines()]
        thermal = [r for r in records if r["event"] == "thermal"]
        self.assertEqual(thermal[-1]["data"]["th0"], 23.0)
        self.assertIn("thermal_sensor", [r["data"].get("cause") for r in records if r["event"] == "power"])
        self.assertIn("THERMAL_SENSOR", [r["data"].get("code") for r in records if r["event"] == "alarm"])

    async def _telemetry(self, path):
        self.harness.node.start_telemetry(path)

    async def _stop_telemetry(self):
        self.harness.node.stop_telemetry()


class RunawayTests(SupervisorTestCase):
    """JO-11 on the node; the four cases are also in test_supervisor_core."""

    def test_a_runaway_drops_the_relay(self):
        self.light_on()
        # 50 C, then 1 C a second: the override has the blower at 255 by 55 C.
        self.sim.th0_model = Th0Script([(0, 50.0), (10, 60.0)])
        status = self.wait_for(lambda s: not s["relay"]["on"], timeout=10, what="relay drop")
        fault = status["motion"]["fault"]
        self.assertEqual(fault["code"], "THERMAL_RUNAWAY")
        self.assertGreaterEqual(fault["th0"], 55.0)
        self.assertGreaterEqual(fault["th0"] - fault["th0_earlier"], 0.2)
        [power] = self.events("power")
        self.assertEqual(power["data"]["cause"], "thermal_runaway")
        self.assertIn("M106 P0 S255", [line for _, line in self.sent("M106")])



class FlatTests(SupervisorTestCase):
    th0_points = [(0, 55.0)]

    def test_b_flat_at_55_does_not_drop(self):
        time.sleep(4.0)                     # past the 3 s slope
        status = self.status()
        self.assertTrue(status["relay"]["on"])
        self.assertEqual(status["supervisor"]["blower"]["level"], 255, "the override")
        self.assertEqual(self.events("power"), [])


class CeilingTests(SupervisorTestCase):
    supervisor = {"ceiling_c": 60.0}
    # 0.15 C per 3 s window, too slow for the runaway rule, then a stall at 60 C.
    th0_points = [(0, 59.7), (6, 60.0)]

    def test_d_slow_climb_stalls_at_the_ceiling(self):
        status = self.wait_for(lambda s: not s["relay"]["on"], timeout=8, what="relay drop at 60 C")
        self.assertEqual(status["motion"]["fault"]["code"], "THERMAL_RUNAWAY")
        [power] = self.events("power")
        self.assertEqual((power["data"]["cause"], power["data"]["th0"]), ("thermal_ceiling", 60.0))


class CeilingOffTests(SupervisorTestCase):
    th0_points = CeilingTests.th0_points

    def test_d_without_the_ceiling_no_drop(self):
        time.sleep(7.0)                     # through 60 C and into the stall
        self.assertTrue(self.status()["relay"]["on"])
        self.assertEqual(self.status()["supervisor"]["th0"], 60.0)


class SerialLossTests(SupervisorTestCase):
    """JO-12."""

    def test_serial_loss_drops_the_relay(self):
        self.client.call("motion.home")
        self.light_on()
        self.sim.close()
        status = self.wait_for(lambda s: not s["relay"]["on"], what="relay drop")
        self.assertEqual(status["motion"]["fault"]["code"], "DISCONNECTED")
        [power] = self.events("power")
        self.assertEqual(power["data"]["cause"], "serial_lost")
        self.assertFalse(status["supervisor"]["running"])


class StuckCommandTests(SupervisorTestCase):
    """JO-19: the supervisor's light-off ignores the motion lock."""

    supervisor = {"stale_query_s": 3.0}     # so the light-off timeout decides the stale case

    def hold_a_move(self):
        self.client.call("motion.home")
        self.light_on()
        self.sim.hold = True
        self.sim.keepalive = False
        sent = len(self.sim.received)
        move = self.client.send("motion.move", z=0.5)
        while len(self.sim.received) == sent:
            time.sleep(0.005)
        return move

    def assert_light_off_timeout(self, started):
        status = self.wait_for(lambda s: not s["relay"]["on"], what="relay drop")
        elapsed = time.monotonic() - started
        self.assertEqual(status["motion"]["fault"]["code"], "LIGHT_OFF_TIMEOUT")
        causes = [event["data"]["cause"] for event in self.events("power")]
        self.assertEqual(causes, ["light_off_timeout"])
        return elapsed

    def test_link_loss_behind_a_held_line(self):
        self.hold_a_move()
        dropped = time.monotonic()
        self.client.close()
        elapsed = self.assert_light_off_timeout(dropped)
        # It waited for the acknowledgement, not for the motion lock, which the
        # move holds until its marker times out (silence + command timeout).
        self.assertAlmostEqual(elapsed, support.LIGHT_OFF_TIMEOUT_S, delta=0.3)
        self.assertLess(elapsed, support.REPLY_SILENCE_S + 2.0)

    def test_stale_th0_behind_a_held_line(self):
        self.hold_a_move()
        self.sim.th0_reports = False
        stopped = time.monotonic()
        elapsed = self.assert_light_off_timeout(stopped)
        self.assertAlmostEqual(elapsed, 3 * 0.2 + support.LIGHT_OFF_TIMEOUT_S, delta=0.3)


if __name__ == "__main__":
    unittest.main()
