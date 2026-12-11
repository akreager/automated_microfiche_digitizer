"""The controller power relay (agent/hw/relay.py) against a stubbed gpiod.

HW1's relay is on BCM GPIO22, active-low. The relay is safety-relevant: it
is how the node removes the light's and the motors' power (DN-MFDIG-16 9.5).
These tests stub both libgpiod Python bindings, v2 (request_lines) and v1
(Chip.get_line), so they run without a Pi.
"""

import asyncio
import dataclasses
import sys
import time
import types
import unittest
from unittest import mock

import support
from agent.hw import relay as relay_module
from agent.server.node import Node


class FakeGpiodV2:
    """The gpiod 2.x module: request_lines, LineSettings, line.Direction/Value."""

    def __init__(self, fail=None):
        self.fail = fail
        self.requests = []
        line = types.ModuleType("gpiod.line")
        line.Direction = types.SimpleNamespace(OUTPUT="output", INPUT="input")
        line.Value = types.SimpleNamespace(INACTIVE="inactive", ACTIVE="active")
        self.line = line
        self.module = types.ModuleType("gpiod")
        self.module.line = line
        self.module.LineSettings = lambda **settings: dict(settings)
        self.module.request_lines = self.request_lines

    def request_lines(self, path, consumer, config):
        if self.fail is not None:
            raise self.fail
        request = FakeRequestV2(path, consumer, config)
        self.requests.append(request)
        return request

    def install(self, test):
        patcher = mock.patch.dict(sys.modules, {"gpiod": self.module, "gpiod.line": self.line})
        patcher.start()
        test.addCleanup(patcher.stop)
        return self


class FakeRequestV2:
    def __init__(self, path, consumer, config):
        self.path, self.consumer, self.config = path, consumer, config
        [(self.line, self.settings)] = config.items()
        self.values = []            # (line, value, time) for every write
        self.released = False

    def set_value(self, line, value):
        if self.released:
            raise RuntimeError("request released")
        self.values.append((line, value, time.monotonic()))

    def release(self):
        self.released = True


class FakeGpiodV1:
    """The gpiod 1.x module: Chip(path).get_line(n).request(...)."""

    LINE_REQ_DIR_OUT = 3
    LINE_REQ_FLAG_ACTIVE_LOW = 4

    def __init__(self, fail_chip=None, fail_line=None):
        self.fail_chip, self.fail_line = fail_chip, fail_line
        self.chips = []
        self.module = types.ModuleType("gpiod")
        self.module.Chip = self.chip
        self.module.LINE_REQ_DIR_OUT = self.LINE_REQ_DIR_OUT
        self.module.LINE_REQ_FLAG_ACTIVE_LOW = self.LINE_REQ_FLAG_ACTIVE_LOW

    def chip(self, path):
        if self.fail_chip is not None:
            raise self.fail_chip
        chip = FakeChipV1(path, self.fail_line)
        self.chips.append(chip)
        return chip

    def install(self, test):
        patcher = mock.patch.dict(sys.modules, {"gpiod": self.module})
        patcher.start()
        test.addCleanup(patcher.stop)
        return self


class FakeChipV1:
    def __init__(self, path, fail_line):
        self.path, self.fail_line = path, fail_line
        self.lines = {}
        self.closed = False

    def get_line(self, offset):
        if self.fail_line is not None:
            raise self.fail_line
        return self.lines.setdefault(offset, FakeLineV1(offset))

    def close(self):
        self.closed = True


class FakeLineV1:
    def __init__(self, offset):
        self.offset = offset
        self.request_args = None
        self.values = []
        self.released = False

    def request(self, consumer, type, flags, default_val):
        self.request_args = {"consumer": consumer, "type": type, "flags": flags, "default_val": default_val}

    def set_value(self, value):
        self.values.append(value)

    def release(self):
        self.released = True


def relay_config(**values):
    """HW1's relay section: gpiochip0 line 22, active-low."""
    hw1 = support.config("marlin", "/dev/null").relay
    return dataclasses.replace(hw1, **{"backend": "gpiod", "chip": "gpiochip0", "line": 22, "active_high": False,
                                       "boot_delay_s": 0, **values})


class GpiodV2Tests(unittest.TestCase):
    def setUp(self):
        self.gpiod = FakeGpiodV2().install(self)

    def test_requests_the_line_as_an_output_at_its_inactive_level(self):
        relay = relay_module.GpiodRelay(relay_config())
        [request] = self.gpiod.requests
        self.assertEqual((request.path, request.consumer, request.line), ("/dev/gpiochip0", "mfdig-relay", 22))
        self.assertEqual(request.settings, {"direction": "output", "active_low": True, "output_value": "inactive"})
        self.assertEqual(request.values, [], "starting the agent never energizes the controller")
        self.assertFalse(relay.energized)

    def test_on_then_off(self):
        relay = relay_module.GpiodRelay(relay_config())
        relay.set(True)
        self.assertTrue(relay.energized)
        relay.set(False)
        self.assertFalse(relay.energized)
        self.assertEqual([value for _, value, _ in self.gpiod.requests[0].values], ["active", "inactive"])

    def test_off_when_already_off(self):
        relay = relay_module.GpiodRelay(relay_config())
        relay.set(False)
        relay.set(False)
        self.assertFalse(relay.energized)
        self.assertEqual([value for _, value, _ in self.gpiod.requests[0].values], ["inactive", "inactive"])

    def test_active_high_from_config(self):
        relay_module.GpiodRelay(relay_config(active_high=True, chip="/dev/gpiochip4"))
        request = self.gpiod.requests[0]
        self.assertEqual((request.path, request.settings["active_low"]), ("/dev/gpiochip4", False))

    def test_close_turns_off_then_releases(self):
        relay = relay_module.GpiodRelay(relay_config())
        relay.set(True)
        relay.close()
        request = self.gpiod.requests[0]
        self.assertEqual(request.values[-1][1], "inactive")
        self.assertTrue(request.released)
        self.assertFalse(relay.energized)

    def test_line_that_cannot_be_requested(self):
        # A missing chip, a line another process holds, or no permission: the
        # relay cannot be driven, so the node must not start.
        for error in (FileNotFoundError(2, "No such file or directory"), OSError(16, "Device or resource busy"),
                      PermissionError(13, "Permission denied")):
            with self.subTest(error=error):
                self.gpiod.fail = error
                with self.assertRaises(OSError):
                    relay_module.create(relay_config())


class GpiodV1Tests(unittest.TestCase):
    def test_on_then_off_and_close(self):
        gpiod = FakeGpiodV1().install(self)
        relay = relay_module.GpiodRelay(relay_config())
        [chip] = gpiod.chips
        line = chip.lines[22]
        self.assertEqual(chip.path, "/dev/gpiochip0")
        self.assertEqual(line.request_args, {"consumer": "mfdig-relay", "type": FakeGpiodV1.LINE_REQ_DIR_OUT,
                                             "flags": FakeGpiodV1.LINE_REQ_FLAG_ACTIVE_LOW, "default_val": 0})
        relay.set(True)
        relay.set(False)
        relay.set(False)
        relay.close()
        self.assertEqual(line.values, [1, 0, 0, 0])
        self.assertTrue(line.released and chip.closed)
        self.assertFalse(relay.energized)

    def test_active_high_has_no_flag(self):
        gpiod = FakeGpiodV1().install(self)
        relay_module.GpiodRelay(relay_config(active_high=True))
        self.assertEqual(gpiod.chips[0].lines[22].request_args["flags"], 0)

    def test_chip_or_line_that_cannot_be_opened(self):
        for gpiod in (FakeGpiodV1(fail_chip=FileNotFoundError(2, "No such file or directory")),
                      FakeGpiodV1(fail_line=OSError(22, "Invalid argument"))):
            with self.subTest(chip=gpiod.fail_chip, line=gpiod.fail_line):
                gpiod.install(self)
                with self.assertRaises(OSError):
                    relay_module.GpiodRelay(relay_config())


class CreateTests(unittest.TestCase):
    def test_backend_from_config(self):
        FakeGpiodV2().install(self)
        self.assertIsInstance(relay_module.create(relay_config(backend="fake")), relay_module.FakeRelay)
        self.assertIsInstance(relay_module.create(relay_config()), relay_module.GpiodRelay)

    def test_fake_relay(self):
        relay = relay_module.FakeRelay()
        relay.set(1)
        self.assertIs(relay.energized, True)
        relay.close()
        self.assertFalse(relay.energized)


class BootDelayTests(unittest.IsolatedAsyncioTestCase):
    """relay.on energizes, then waits relay.boot_delay_s before opening serial."""

    async def test_serial_opens_after_the_boot_delay(self):
        gpiod = FakeGpiodV2().install(self)
        sim = support.simulator("marlin")
        self.addCleanup(sim.close)
        config = support.config("marlin", sim.path, relay={"backend": "gpiod", "chip": "gpiochip0", "line": 22,
                                                           "active_high": False, "boot_delay_s": 0.3})
        node = Node(config)
        try:
            await node.relay_on()
            [(_, value, energized_at)] = gpiod.requests[0].values
            self.assertEqual(value, "active")
            first_line_at = sim.timeline[0][0]
            self.assertGreaterEqual(first_line_at - energized_at, 0.3, "serial opened before the boot delay")
            self.assertTrue(node.motion.connected)
        finally:
            await node.shutdown()
        self.assertEqual(gpiod.requests[0].values[-1][1], "inactive")
        self.assertTrue(gpiod.requests[0].released)

    async def test_failed_boot_drops_the_relay(self):
        gpiod = FakeGpiodV2().install(self)
        config = support.config("marlin", "/dev/nonexistent-mfdig-tty",
                                relay={"backend": "gpiod", "chip": "gpiochip0", "line": 22, "active_high": False,
                                       "boot_delay_s": 0})
        node = Node(config)
        try:
            with self.assertRaises(Exception), self.assertLogs("mfdig.node", "ERROR"):
                await node.relay_on()
            self.assertFalse(node.relay.energized)
            self.assertEqual([value for _, value, _ in gpiod.requests[0].values], ["active", "inactive"])
        finally:
            await node.shutdown()


if __name__ == "__main__":
    unittest.main()
