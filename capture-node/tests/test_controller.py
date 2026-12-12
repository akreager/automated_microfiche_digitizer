"""MotionController against the Marlin and grblHAL simulators.

The same test body runs for both dialects; only the config's dialect changes.
"""

import asyncio
import errno
import termios
import time
import unittest

import support
from agent import clock, errors
from agent.errors import CommandError
from agent.motion.controller import MotionController
from fake_marlin import FakeMarlin


class ControllerContract:
    dialect = None

    def sim_options(self):
        return {}

    async def asyncSetUp(self):
        self.sim = support.simulator(self.dialect, **self.sim_options())
        self.addCleanup(self.sim.close)
        self.events = []
        self.config = support.config(self.dialect, self.sim.path)
        self.motion = MotionController(self.config, emit=lambda name, data: self.events.append((name, data)))
        await self.motion.connect()

    async def asyncTearDown(self):
        await self.motion.disconnect("test end")

    def motion_lines(self):
        return [line for line in self.sim.received if not line.startswith(("M115", "$I", "G21", "G90"))]

    async def test_connect_identifies_firmware(self):
        self.assertTrue(self.motion.connected)
        self.assertIn("1.1" if self.dialect == "grblhal" else "Marlin", self.motion.firmware)
        self.assertEqual(self.motion.homed, set())

    async def test_motion_refused_before_homing_never_reaches_controller(self):
        before = list(self.sim.received)
        for call in (self.motion.move({"z": 1.0}), self.motion.jog("z", 1.0)):
            with self.assertRaises(CommandError) as caught:
                await call
            self.assertEqual(caught.exception.code, errors.NOT_HOMED)
        self.assertEqual(self.sim.received, before)

    async def test_home_then_move_waits_for_arrival(self):
        await self.motion.home()
        self.assertEqual(self.motion.homed, {"x", "y", "z"})
        start = time.monotonic()
        position, completed = await self.motion.move({"z": 2.0})  # 2 mm at 600 mm/min = 0.2 s
        elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, 0.18, "returned before the simulated move could finish")
        self.assertAlmostEqual(position["z"], 2.0, places=2)
        self.assertAlmostEqual(self.sim.motion.current()["z"], 2.0, places=3)
        self.assertFalse(self.sim.motion.busy(), "completion reported while the axis was still moving")
        self.assertLessEqual(completed, clock.now_ns())

    async def test_jog_is_relative_and_limit_checked(self):
        await self.motion.home()
        await self.motion.jog("z", 1.5)
        position, _ = await self.motion.jog("z", -0.5)
        self.assertAlmostEqual(position["z"], 1.0, places=2)
        sent = len(self.sim.received)
        with self.assertRaises(CommandError) as caught:
            await self.motion.jog("z", -5.0)
        self.assertEqual(caught.exception.code, errors.OUT_OF_LIMITS)
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"x": 150.0})
        self.assertEqual(caught.exception.code, errors.OUT_OF_LIMITS)
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"z": 1.0}, feed=10_000)
        self.assertEqual(caught.exception.code, errors.OUT_OF_LIMITS)
        self.assertEqual(len(self.sim.received), sent, "a rejected move reached the controller")

    async def test_approach_from_below_ends_with_upward_travel(self):
        await self.motion.home()
        await self.motion.move({"z": 3.0})
        start = len(self.sim.received)
        await self.motion.move({"z": 2.0}, approach_below_mm=0.2)
        moves = [line for line in self.sim.received[start:] if "Z" in line and line[0] in "G$"]
        self.assertEqual(len(moves), 2, moves)
        self.assertIn("Z1.8", moves[0])
        self.assertIn("Z2", moves[1])
        self.assertEqual(self.motion.last_z_dir, 1)
        # Upward targets need no detour.
        start = len(self.sim.received)
        await self.motion.move({"z": 2.5}, approach_below_mm=0.2)
        moves = [line for line in self.sim.received[start:] if "Z" in line and line[0] in "G$"]
        self.assertEqual(len(moves), 1, moves)

    async def test_outputs_come_from_config(self):
        result = await self.motion.set_output("backlight", "on")
        self.assertEqual(result["sent"], support.BACKLIGHT_ON[self.dialect])
        with self.assertRaises(CommandError) as caught:
            await self.motion.set_output("laser", "on")
        self.assertEqual(caught.exception.code, errors.UNKNOWN_OUTPUT)

    async def test_alarm_latches_fault_until_rehomed(self):
        await self.motion.home()
        if self.dialect == "marlin":
            self.sim.kill()
        else:
            self.sim.alarm()
        await asyncio.sleep(0.1)
        self.assertIsNotNone(self.motion.fault)
        self.assertEqual(self.motion.homed, set())
        self.assertTrue(any(name == "alarm" for name, _ in self.events))
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"z": 1.0})
        self.assertIn(caught.exception.code, (errors.FAULTED, errors.NOT_HOMED))

    async def test_disconnect_latches_fault(self):
        await self.motion.home()
        self.sim.close()
        await asyncio.sleep(0.2)
        self.assertFalse(self.motion.connected)
        self.assertEqual(self.motion.fault["code"], errors.DISCONNECTED)
        with self.assertRaises(CommandError):
            await self.motion.move({"z": 1.0})

    async def test_line_sent_during_a_disconnect_fails(self):
        # A line sent while disconnect() stops the writer used to be queued
        # after the pending lines were failed, and waited forever.
        await self.motion.home()
        closing = asyncio.create_task(self.motion.disconnect("test"))
        await asyncio.sleep(0)
        self.assertTrue(self.motion.connected, "disconnect is still stopping the writer")
        with self.assertRaises(CommandError) as caught:
            await asyncio.wait_for(self.motion.position(), 1.0)
        self.assertEqual(caught.exception.code, errors.CONTROLLER_NOT_READY)
        await closing
        self.assertFalse(self.motion.connected)

    async def test_a_write_error_fails_the_line(self):
        # tcdrain()'s termios.error is not an OSError; it used to end the
        # writer task and leave the line, and every later one, unanswered.
        await self.motion.home()

        def drain():
            raise termios.error(errno.EIO, "Input/output error")

        self.motion._link._port.flush = drain
        with self.assertRaises(CommandError) as caught:
            await asyncio.wait_for(self.motion.position(), 2.0)
        self.assertEqual(caught.exception.code, errors.DISCONNECTED)
        self.assertIn("Input/output error", self.motion.fault["message"])
        self.assertFalse(self.motion.connected)

    async def test_an_unexpected_writer_error_fails_the_line(self):
        await self.motion.home()

        def write(data):
            raise RuntimeError("injected")

        self.motion._link.write = write
        with self.assertLogs("mfdig", "ERROR"), self.assertRaises(CommandError) as caught:
            await asyncio.wait_for(self.motion.position(), 2.0)
        self.assertEqual(caught.exception.code, errors.DISCONNECTED)
        self.assertIn("RuntimeError: injected", self.motion.fault["message"])

    async def test_full_home_travels_to_after_home(self):
        self.motion.positions = {"after_home": {"x": 30.0, "y": 40.0, "z": 3.0}}
        position, completed = await self.motion.home()
        self.assertEqual({axis: round(v, 2) for axis, v in position.items()}, {"x": 30.0, "y": 40.0, "z": 3.0})
        self.assertAlmostEqual(self.sim.motion.current()["y"], 40.0, places=3)
        self.assertEqual(self.motion.homed, {"x", "y", "z"})
        self.assertIsNotNone(completed)
        # A partial home, or travel=False, stays where homing left the machine.
        position, _ = await self.motion.home(("z",))
        self.assertAlmostEqual(position["y"], 40.0, places=2)
        self.assertNotAlmostEqual(position["z"], 3.0, places=2)
        position, _ = await self.motion.home(travel=False)
        self.assertNotAlmostEqual(position["x"], 30.0, places=2)

    async def test_stop_during_after_home_travel_aborts_it(self):
        self.motion.positions = {"after_home": {"x": 80.0, "y": 90.0, "z": 15.0}}  # about 1.2 s
        task = asyncio.create_task(self.motion.home())
        while self.motion.homed != {"x", "y", "z"}:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)
        await self.motion.stop()
        with self.assertRaises(CommandError) as caught:
            await task
        self.assertEqual(caught.exception.code, errors.STOPPED)
        self.assertLess(self.sim.motion.current()["x"], 80.0)


class MarlinControllerTests(ControllerContract, unittest.IsolatedAsyncioTestCase):
    dialect = "marlin"

    def lost_replies(self):
        return [data for name, data in self.events if name == "controller" and data.get("kind") == "lost_reply"]

    async def test_busy_keepalive_extends_timeout(self):
        await self.motion.home()
        # command_timeout_s is 2 s; a 3 s move survives on keepalives alone.
        # Scaled from HW1 (support.py), this is a 30 s M400 with 2 s keepalives
        # and 5 s reply_silence_s: no recovery may run.
        self.sim.motion.time_scale = 6.0
        position, _ = await self.motion.move({"z": 5.0})
        self.assertAlmostEqual(position["z"], 5.0, places=2)
        self.assertIsNone(self.motion.fault)
        self.assertEqual((self.motion.lost_replies, self.lost_replies()), (0, []))
        self.assertEqual(self.sim.received.count("M400"), 2, "home's barrier and the move's, never resent")

    async def test_line_never_answered_latches_lost_reply(self):
        # Neither the line nor its resend is answered, but the marker is: the
        # controller is alive, and the line's outcome is unknown.
        await self.motion.home()
        self.sim.silent.add("M114")
        with self.assertRaises(CommandError) as caught:
            await self.motion.position()
        self.assertEqual(caught.exception.code, errors.LOST_REPLY)
        self.assertEqual(self.motion.fault["code"], errors.LOST_REPLY)
        self.assertEqual(self.motion.homed, set())
        [event] = self.lost_replies()
        self.assertEqual((event["line"], event["resent"], event["recovered"]), ("M114", True, False))

    async def test_state_and_position_reports_are_not_replies(self):
        # HW1 sends S_XYZ and a position line with each busy keepalive, and
        # S_XYZ after G28, G1 and M114 (TL-MFDIG-04 R6). None is a reply.
        await self.motion.home()
        self.sim.motion.time_scale = 0.5        # 0.5 s for 2.5 mm at 600 mm/min: busy reports arrive
        position, _ = await self.motion.move({"z": 2.5})
        self.assertAlmostEqual(position["z"], 2.5, places=2)
        written = b"".join(self.sim.writes).decode()
        self.assertIn("S_XYZ:9", written)
        self.assertIn("S_XYZ:5", written)
        self.assertRegex(written, r"echo:busy: processing\nX:[\d.]+ Y:[\d.]+ Z:[\d.]+ Count X:")
        self.assertNotIn(" E:", written, "HW1 has no extruder")
        self.assertIsNone(self.motion.fault)
        self.assertEqual((self.motion.lost_replies, self.lost_replies()), (0, []))

    async def test_state_reports_do_not_hide_a_lost_reply(self):
        # M114 runs and prints its position and S_XYZ, but its ok is lost.
        # Those lines are not keepalives: recovery still starts at
        # reply_silence_s, and the resent M114 answers.
        await self.motion.home()
        self.sim.drop_ok["M114"] = 1
        status = await self.motion.position()
        self.assertAlmostEqual(status["z"], 0.0, places=2)
        [event] = self.lost_replies()
        self.assertEqual((event["line"], event["resent"], event["recovered"]), ("M114", True, True))
        self.assertIsNone(self.motion.fault)

    async def test_stepper_idle_timeout_and_restore(self):
        # JO-16 on HW1.5's build (DEFAULT_STEPPER_TIMEOUT_SEC 0): the job's
        # M84 S0 and the restore of the build's default are sent and accepted.
        await self.motion.home()
        for seconds in (0, 0):
            await self.motion.set_stepper_idle_timeout(seconds)
        await asyncio.sleep(0.3)
        self.assertEqual(self.sim.received[-2:], ["M84 S0", "M84 S0"])
        self.assertTrue(self.sim.steppers_enabled)
        self.assertIsNone(self.motion.fault)

    async def test_stepper_idle_timeout_on_a_build_that_has_one(self):
        # A build with a timeout (scaled: 0.3 s) drops the steppers idle
        # unless M84 S0 is in force, and the restore brings the timeout back.
        self.sim.stepper_timeout_s = 0.3
        await self.motion.home()
        await self.motion.set_stepper_idle_timeout(0)
        await asyncio.sleep(0.5)
        self.assertTrue(self.sim.steppers_enabled, "M84 S0 kept them energized")
        await self.motion.set_stepper_idle_timeout(0.3)
        await asyncio.sleep(0.5)
        self.assertEqual((self.sim.steppers_enabled, self.sim.steppers_disabled), (False, 1))
        self.assertIsNone(self.motion.fault)

    # ---------------------------------------- lost replies (TL-MFDIG-04 finding 13)

    async def test_temperature_report_is_never_a_reply(self):
        # DN-MFDIG-16 9.2: a report arriving while a line is in flight.
        readings = []
        self.motion.temperature_listener = readings.append
        self.sim.hold = True
        query = asyncio.create_task(self.motion._send("M115"))
        await asyncio.sleep(0.05)
        self.sim.write_line("C:30.00 /0.00 @:0")
        await asyncio.sleep(0.1)
        self.assertFalse(query.done(), "the report was taken as the reply")
        self.sim.hold = False
        lines = await query
        self.assertNotIn("C:30.00 /0.00 @:0", lines)
        self.assertTrue(lines[0].startswith("FIRMWARE_NAME:Marlin"))
        self.assertEqual(readings, [30.0])
        self.assertEqual(self.motion.lost_replies, 0)

    async def test_query_and_reports_reach_the_listener(self):
        readings = []
        self.motion.temperature_listener = readings.append
        self.sim.th0_model.value = 29.61
        await self.motion.query_temperature()
        self.assertEqual(readings, [29.61], "M105's reading rides on its ok line")
        await self.motion.report_temperature(0.05)
        await self.motion.home()
        self.sim.drop_ok["M400"] = 1
        await self.motion.move({"z": 1.0})
        self.assertGreater(len(readings), 5)
        [event] = [data for name, data in self.events if data.get("kind") == "lost_reply"]
        self.assertTrue(event["recovered"], "reports during a recovery upset it")
        moved = self.sim.received.index("G1 Z1 F600")
        self.assertEqual(self.sim.received[moved + 1:moved + 4], ["M400", "M400", "M118 MFDIGSYNC1"])
        await self.motion.set_stepper_idle_timeout(0)
        self.assertEqual(self.sim.stepper_timeout_s, 0.0)
        await self.motion.report_temperature(0)

    async def test_connect_proves_the_sync_marker(self):
        self.assertIn("M118 MFDIGSYNC0", self.sim.received)
        self.assertLess(self.sim.received.index("M118 MFDIGSYNC0"), self.sim.received.index("M115"))

    async def test_connect_fails_without_m118(self):
        sim = FakeMarlin(keepalive_s=support.KEEPALIVE_S)
        sim.m118 = False
        sim.start()
        self.addCleanup(sim.close)
        motion = MotionController(support.config("marlin", sim.path))
        with self.assertRaises(CommandError) as caught:
            await motion.connect()
        self.assertEqual(caught.exception.code, errors.CONTROLLER_ERROR)
        self.assertIn("M118", caught.exception.message)
        self.assertFalse(motion.connected)
        self.assertNotIn("M115", sim.received, "connect went on after the failed marker check")

    async def test_dropped_barrier_ok_is_recovered(self):
        await self.motion.home()
        self.sim.drop_ok["M400"] = 1
        position, _ = await self.motion.move({"z": 0.5})  # 0.05 s: no keepalive before the drop
        self.assertAlmostEqual(position["z"], 0.5, places=2)
        self.assertIsNone(self.motion.fault)
        [event] = self.lost_replies()
        self.assertEqual((event["line"], event["resent"], event["surplus_oks"], event["recovered"]),
                         ("M400", True, 0, True))
        # Silence, then one round trip for the resend and the marker.
        self.assertGreaterEqual(event["ms"], support.REPLY_SILENCE_S * 1000)
        self.assertLess(event["ms"], (support.REPLY_SILENCE_S + 0.25) * 1000)
        self.assertEqual(self.motion.lost_replies, 1)
        self.assertIn("M118 MFDIGSYNC1", self.sim.received)
        # The next command gets its own reply.
        result = await self.motion.set_output("backlight", "on")
        self.assertEqual(result["reply"], ["echo:Case light: 128"])
        self.assertEqual(self.motion.snapshot()["lost_replies"], 1)

    async def test_dropped_barrier_line_is_resent_and_waits_for_the_move(self):
        await self.motion.home()
        self.sim.drop_in["M400"] = 1
        started = time.monotonic()
        position, _ = await self.motion.move({"z": 15.0})  # 1.5 s, longer than the silence
        self.assertGreaterEqual(time.monotonic() - started, 1.45)
        self.assertFalse(self.sim.motion.busy(), "the resent barrier returned before the move finished")
        self.assertAlmostEqual(position["z"], 15.0, places=2)
        self.assertIsNone(self.motion.fault)
        [event] = self.lost_replies()
        self.assertEqual((event["resent"], event["surplus_oks"], event["recovered"]), (True, 0, True))
        self.assertGreater(event["ms"], 1450)

    async def test_delayed_barrier_ok_is_discarded_as_surplus(self):
        await self.motion.home()
        self.sim.delay_ok["M400"] = 0.6  # 6 s on HW1: past the silence, before the outer limit
        with self.assertLogs("mfdig.motion", "INFO") as logs:
            position, _ = await self.motion.move({"z": 0.5})
            # Had the surplus ok been taken as M114's reply, there would be no position.
            confirmed = await self.motion.position()
        self.assertAlmostEqual(position["z"], 0.5, places=2)
        self.assertAlmostEqual(confirmed["z"], 0.5, places=2)
        [event] = self.lost_replies()
        self.assertEqual((event["resent"], event["surplus_oks"], event["recovered"]), (True, 1, True))
        self.assertTrue([line for line in logs.output if "lost reply recovered" in line and "1 surplus" in line])
        self.assertFalse([line for line in logs.output if "unexpected ok" in line])
        self.assertEqual(self.motion._extra_oks, 0)

    async def test_dropped_position_ok_uses_the_resend(self):
        self.sim.drop_ok["M114"] = 1
        task = asyncio.create_task(self.motion.raw_status())
        while "M114" not in self.sim.received:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.1)                  # the first report is out
        self.sim.motion.position["z"] = 3.0       # only the resend reports this
        status = await task
        self.assertEqual(status["position"]["z"], 3.0)
        self.assertEqual(self.sim.received.count("M114"), 2)
        [event] = self.lost_replies()
        self.assertEqual((event["line"], event["resent"], event["recovered"]), ("M114", True, True))

    async def test_dropped_move_ok_latches_lost_reply(self):
        await self.motion.home()
        self.sim.drop_ok["G1"] = 1
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"z": 1.0})
        self.assertEqual(caught.exception.code, errors.LOST_REPLY)
        self.assertEqual(self.motion.fault["code"], errors.LOST_REPLY)
        self.assertEqual(self.motion.homed, set())
        self.assertEqual(self.sim.received.count("G1 Z1 F600"), 1, "a move was resent")
        self.assertIn("M118 MFDIGSYNC1", self.sim.received)
        [event] = self.lost_replies()
        self.assertEqual((event["line"], event["resent"], event["surplus_oks"], event["recovered"]),
                         ("G1 Z1 F600", False, 0, False))
        # Motion is refused until motion.home.
        sent = len(self.sim.received)
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"z": 2.0})
        self.assertIn(caught.exception.code, (errors.FAULTED, errors.NOT_HOMED))
        self.assertEqual(len(self.sim.received), sent)
        await self.motion.home()
        self.assertIsNone(self.motion.fault)
        position, _ = await self.motion.move({"z": 2.0})
        self.assertAlmostEqual(position["z"], 2.0, places=2)

    async def test_stop_during_recovery_keeps_replies_aligned(self):
        await self.motion.home()
        self.sim.drop_in["M400"] = 1
        task = asyncio.create_task(self.motion.move({"z": 15.0}))  # 1.5 s
        while "M118 MFDIGSYNC1" not in self.sim.received:
            await asyncio.sleep(0.01)
        await self.motion.stop()
        with self.assertRaises(CommandError) as caught:
            await task
        self.assertEqual(caught.exception.code, errors.STOPPED)
        [event] = self.lost_replies()
        self.assertTrue(event["recovered"])
        # The stop's ok comes after the marker's and is not taken for the next reply.
        started = time.monotonic()
        status = await self.motion.raw_status()
        self.assertLess(time.monotonic() - started, self.config.controller.command_timeout_s / 4)
        self.assertLess(status["position"]["z"], 15.0)
        self.assertEqual(self.motion._extra_oks, 0)
        self.assertIsNone(self.motion.fault)

    async def test_unanswered_marker_latches_timeout(self):
        self.sim.drop_ok["M114"] = 1
        self.sim.drop_in["M118"] = 10
        started = time.monotonic()
        with self.assertRaises(CommandError) as caught:
            await self.motion.raw_status()
        elapsed = time.monotonic() - started
        self.assertEqual(caught.exception.code, errors.TIMEOUT)
        self.assertEqual(self.motion.fault["code"], errors.TIMEOUT)
        limit = support.REPLY_SILENCE_S + self.config.controller.command_timeout_s
        self.assertGreaterEqual(elapsed, limit - 0.05)
        self.assertLess(elapsed, limit + 0.5)
        [event] = self.lost_replies()
        self.assertFalse(event["recovered"])

    async def test_unexpected_reset_latches(self):
        await self.motion.home()
        self.sim.reset()
        await asyncio.sleep(0.1)
        self.assertEqual(self.motion.fault["code"], errors.FAULTED)
        self.assertIn("reset", self.motion.fault["message"])

    async def test_rejected_move_latches(self):
        await self.motion.home()
        self.sim.reject.add("G1 Z1 F600")
        with self.assertRaises(CommandError) as caught:
            await self.motion.move({"z": 1.0})
        self.assertEqual(caught.exception.code, errors.CONTROLLER_ERROR)
        self.assertIsNotNone(self.motion.fault)

    async def test_position_mismatch_latches(self):
        await self.motion.home()
        await self.motion.move({"z": 2.0})
        self.sim.motion.position["z"] = 2.5  # steps lost behind the controller's back
        with self.assertRaises(CommandError) as caught:
            await self.motion.position()
        self.assertEqual(caught.exception.code, errors.POSITION_MISMATCH)
        self.assertEqual(self.motion.homed, set())

    async def test_stop_mid_move_aborts_and_distrusts_position(self):
        await self.motion.home()
        task = asyncio.create_task(self.motion.move({"z": 15.0}))  # 1.5 s
        await asyncio.sleep(0.3)
        result = await self.motion.stop()
        with self.assertRaises(CommandError) as caught:
            await task
        self.assertEqual(caught.exception.code, errors.STOPPED)
        self.assertFalse(result["position_trusted"])
        self.assertEqual(self.motion.homed, set())
        self.assertLess(self.sim.motion.current()["z"], 15.0)
        self.assertFalse(self.sim.motion.busy())
        # The late ok for M410 is not mistaken for the next reply.
        await asyncio.sleep(0.1)
        status = await self.motion.raw_status()
        self.assertLess(status["position"]["z"], 15.0)
        self.assertIsNone(self.motion.fault)

    async def test_stop_oks_in_one_read_do_not_stall_the_next_command(self):
        # TL-MFDIG-04 finding 2: on HW1 the oks for the pending M400 and for
        # M410 can arrive within 2 ms. The second must count as the stop's.
        self.sim.coalesce_replies = True
        await self.motion.home()
        task = asyncio.create_task(self.motion.move({"z": 15.0}))  # 1.5 s
        await asyncio.sleep(0.3)
        with self.assertLogs("mfdig.motion", "WARNING") as logs:
            await self.motion.stop()
            with self.assertRaises(CommandError) as caught:
                await task
            started = time.monotonic()
            await self.motion.raw_status()
            elapsed = time.monotonic() - started
        self.assertEqual(caught.exception.code, errors.STOPPED)
        self.assertIn(b"ok\nok\n", self.sim.writes, "the simulator did not send both oks in one write")
        self.assertLess(elapsed, self.config.controller.command_timeout_s / 4)
        self.assertEqual(self.motion._extra_oks, 0)
        self.assertFalse([line for line in logs.output if "stop acknowledgement did not arrive" in line])


    async def test_stop_while_idle_keeps_homed(self):
        await self.motion.home()
        result = await self.motion.stop()
        self.assertTrue(result["position_trusted"])
        self.assertEqual(self.motion.homed, {"x", "y", "z"})
        position, _ = await self.motion.move({"z": 1.0})
        self.assertAlmostEqual(position["z"], 1.0, places=2)


class GrblHalControllerTests(ControllerContract, unittest.IsolatedAsyncioTestCase):
    dialect = "grblhal"

    async def test_power_up_alarm_is_not_a_fault(self):
        status = await self.motion.raw_status()
        self.assertEqual(status["state"], "Alarm")
        self.assertIsNone(self.motion.fault)
        await self.motion.home()
        self.assertEqual(self.sim.state, "Idle")

    async def test_wpos_reports_are_converted(self):
        self.sim.report_kind = "WPos"
        self.sim.wco = (1.0, 2.0, 3.0)
        await self.motion.home()
        position, _ = await self.motion.move({"z": 4.0})
        self.assertAlmostEqual(position["z"], 4.0, places=3)

    async def test_jog_cancel_keeps_homed(self):
        await self.motion.home()
        task = asyncio.create_task(self.motion.jog("z", 15.0))
        await asyncio.sleep(0.3)
        result = await self.motion.stop()
        with self.assertRaises(CommandError) as caught:
            await task
        self.assertEqual(caught.exception.code, errors.STOPPED)
        self.assertTrue(result["position_trusted"])
        self.assertEqual(self.motion.homed, {"x", "y", "z"})
        position = await self.motion.position()
        self.assertLess(position["z"], 15.0)

    async def test_stop_during_move_discards_hold(self):
        await self.motion.home()
        task = asyncio.create_task(self.motion.move({"z": 15.0}))
        await asyncio.sleep(0.3)
        await self.motion.stop()
        with self.assertRaises(CommandError) as caught:
            await task
        self.assertEqual(caught.exception.code, errors.STOPPED)
        await asyncio.sleep(0.1)
        self.assertEqual(self.sim.state, "Idle")
        self.assertIsNone(self.motion.fault)
        position = await self.motion.position()
        self.assertLess(position["z"], 15.0)


if __name__ == "__main__":
    unittest.main()
