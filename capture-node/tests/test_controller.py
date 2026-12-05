"""MotionController against the Marlin and grblHAL simulators.

The same test body runs for both dialects; only the config's dialect changes.
"""

import asyncio
import time
import unittest

import support
from agent import clock, errors
from agent.errors import CommandError
from agent.motion.controller import MotionController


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

    def sim_options(self):
        return {"keepalive_s": 0.2}

    async def test_busy_keepalive_extends_timeout(self):
        await self.motion.home()
        # command_timeout_s is 2 s; a 3 s move survives on keepalives alone.
        self.sim.motion.time_scale = 6.0
        position, _ = await self.motion.move({"z": 5.0})
        self.assertAlmostEqual(position["z"], 5.0, places=2)
        self.assertIsNone(self.motion.fault)

    async def test_silence_times_out_and_latches(self):
        await self.motion.home()
        self.sim.silent.add("M114")
        with self.assertRaises(CommandError) as caught:
            await self.motion.position()
        self.assertEqual(caught.exception.code, errors.TIMEOUT)
        self.assertEqual(self.motion.fault["code"], errors.TIMEOUT)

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
