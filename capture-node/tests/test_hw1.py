import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import pty
import select
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
import hw1


class MarlinTests(unittest.TestCase):
    @contextmanager
    def controller(self, command):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        with patch.object(hw1, "SERIAL_SETTLE_SECONDS", 0), ThreadPoolExecutor(1) as worker:
            future = worker.submit(hw1.send_gcode, command, os.ttyname(slave), 250000, 1)
            self.assertTrue(select.select([master], [], [], 2)[0])
            self.assertEqual(os.read(master, 4096), (command + "\n").encode())
            yield master, future
            self.assertFalse(select.select([master], [], [], 0)[0], "unexpected retransmission")

    def test_identity_and_capabilities_before_ack(self):
        transcript = StringIO()
        with redirect_stdout(transcript), self.controller("M115") as (device, result):
            os.write(device, b"FIRMWARE_NAME:Mar")
            os.write(device, b"lin 2.1\r\nCap:AUTOREPORT_TEMP:1\r\nok P15 B3\r\n")
            result.result()
        self.assertIn("FIRMWARE_NAME:Marlin 2.1\nCap:AUTOREPORT_TEMP:1\nok P15 B3", transcript.getvalue())

    def test_bare_ack_fails_identification(self):
        with redirect_stdout(StringIO()), self.controller("M115") as (device, result):
            os.write(device, b"ok\n")
            with self.assertRaisesRegex(RuntimeError, "firmware identity"):
                result.result()

    def test_resend_and_silence_do_not_repeat_command(self):
        for response, error in [(b"Resend: 1\nok\n", "rejected"), (b"", "timed out")]:
            with self.subTest(response=response), redirect_stdout(StringIO()):
                with self.controller("G1 X1") as (device, result):
                    os.write(device, response)
                    with self.assertRaisesRegex(RuntimeError, error):
                        result.result()

    def test_invalid_commands_are_rejected_before_opening_device(self):
        for value in ("M115\nM114", "M117 " + "a" * 91, "G1 X1\x08", "M117 µ"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                hw1.command_line(value)
        self.assertEqual(len(hw1.command_line("M117 " + "a" * 90)), 95)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name) / "capture.png"

    @patch.object(hw1.subprocess, "run")
    def test_capture_survives_and_cannot_be_replaced(self, run):
        def save_png(args, **kwargs):
            self.assertEqual(args[0], "rpicam-still")
            self.assertEqual(args[args.index("--encoding") + 1], "png")
            self.assertIn("--nopreview", args)
            self.assertTrue(kwargs["check"])
            image = Image.new("L", hw1.TILE_SIZE, 42)
            image.save(args[args.index("--output") + 1])
        run.side_effect = save_png
        with redirect_stdout(StringIO()):
            hw1.capture(self.output)
        with self.assertRaises(FileExistsError):
            hw1.capture(self.output)
        run.assert_called_once()
        with Image.open(self.output) as tile:
            self.assertEqual(tile.size, hw1.TILE_SIZE)
            self.assertEqual(tile.getpixel((0, 0)), 42)

    @patch.object(hw1.subprocess, "run")
    def test_invalid_camera_output_is_not_published(self, run):
        def bad_tile(args, **kwargs):
            Path(args[args.index("--output") + 1]).write_bytes(b"partial capture")
        run.side_effect = bad_tile
        with self.assertRaises(OSError):
            hw1.capture(self.output)
        self.assertEqual(list(self.output.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
