"""Shipped node configs stay valid; machine values have no silent defaults;
ROI alignment and YUV420 cropping match the sensor layout."""

import unittest

import numpy as np

import support
from agent import nodeconfig
from agent.camera import yuv
from agent.errors import CommandError


class ConfigTests(unittest.TestCase):
    def test_camera_buffer_count(self):
        def count(**camera):
            return support.config("marlin", "/dev/null", camera=camera).camera.buffer_count

        self.assertEqual(count(), 2)
        for value in range(1, 5):
            with self.subTest(value=value):
                self.assertEqual(count(buffer_count=value), value)
        for value in (0, 5, 1.0, 1.5, True, False, "2", None):
            with self.subTest(value=value), self.assertRaisesRegex(nodeconfig.ConfigError, r"camera\.buffer_count"):
                count(buffer_count=value)

    def test_shipped_configs_load(self):
        for name in ("hw1-marlin.yaml", "hw2-grblhal.example.yaml", "offline-sim.yaml"):
            with self.subTest(name=name):
                config = nodeconfig.load(support.ROOT / "config" / name)
                self.assertIn(config.controller.dialect, nodeconfig.DIALECTS)
        hw1 = nodeconfig.load(support.ROOT / "config" / "hw1-marlin.yaml")
        self.assertFalse(hw1.relay.active_high, "HW1's GPIO22 relay is active-low")
        self.assertEqual(hw1.controller.baud, 250000)
        self.assertIsNone(hw1.camera.exposure_us, "exposure must be measured, not defaulted")
        self.assertEqual(hw1.camera.buffer_count, 2, "adopted after TL-MFDIG-04 R6")
        self.assertIn("after_home", hw1.positions)
        backlight = hw1.controller.outputs["backlight"]
        self.assertEqual((backlight.on_level, backlight.states["on"]), (128, ["M355 S1 P128"]))
        self.assertEqual(hw1.controller.outputs["led_fan"].lines_for_level(0), ["M107 P0"])
        self.assertEqual((hw1.controller.reply_silence_s, hw1.controller.light_off_timeout_s), (5, 10))

    def test_shipped_output_states_are_strings(self):
        # YAML 1.1 reads bare on/off keys as booleans (TL-MFDIG-04 R1).
        for name in ("hw1-marlin.yaml", "hw2-grblhal.example.yaml", "offline-sim.yaml"):
            config = nodeconfig.load(support.ROOT / "config" / name)
            for output, value in config.controller.outputs.items():
                with self.subTest(name=name, output=output):
                    self.assertEqual(set(value.states), {"on", "off"})

    def base(self):
        return {
            "controller": {"dialect": "marlin", "port": "/dev/x", "baud": 115200},
            "limits": {"x": [0, 1], "y": [0, 1], "z": [0, 1]},
            "feeds": {"jog_xy": 1, "jog_z": 1, "move_xy": 1, "move_z": 1, "max_xy": 1, "max_z": 1},
        }

    def test_machine_values_are_required(self):
        nodeconfig.from_dict(self.base())
        for section in ("limits", "feeds", "controller"):
            data = self.base()
            del data[section]
            with self.subTest(section=section), self.assertRaises(nodeconfig.ConfigError):
                nodeconfig.from_dict(data)

    def test_output_levels(self):
        def outputs(backlight):
            data = self.base()
            data["controller"]["outputs"] = {"backlight": backlight}
            return nodeconfig.from_dict(data).controller.outputs
        out = outputs({"level": "M355 S1 P{level}", "on_level": 40, "off": "M355 S0"})["backlight"]
        self.assertEqual(out.states, {"on": ["M355 S1 P40"], "off": ["M355 S0"]})
        self.assertEqual(out.lines_for_level(7), ["M355 S1 P7"])
        out = outputs({"level": ["M355 S1 P{level}"], "off": ["M355 S0"]})["backlight"]
        self.assertNotIn("on", out.states, "without on_level, on is not defined")
        self.assertIsNone(outputs({"on": ["M64 P0"], "off": ["M65 P0"]})["backlight"].lines_for_level(5))
        bad = [
            {"level": ["M355 S1 P10"], "off": ["M355 S0"]},                       # no {level}
            {"level": ["M355 S1 P{level}"], "on_level": 9},                        # no off state
            {"on_level": 9, "on": ["M355 S1 P9"], "off": ["M355 S0"]},              # no template
            {"level": ["M355 S1 P{level}"], "on_level": 9, "on": ["X"], "off": ["M355 S0"]},
            {"level": ["M355 S1 P{level}"], "on_level": 256, "off": ["M355 S0"]},
            {"level": ["M355 S1 P{level}"], "on_level": 0, "off": ["M355 S0"]},
            {"level": ["M355 S1 P{level}"], "on_level": 12.5, "off": ["M355 S0"]},
            {"level": ["M355 S1 P{level}"], "on_level": True, "off": ["M355 S0"]},
            {True: ["M355 S1"], False: ["M355 S0"]},                                # bare YAML on/off
        ]
        for backlight in bad:
            with self.subTest(backlight=backlight), self.assertRaises(nodeconfig.ConfigError):
                outputs(backlight)

    def test_positions(self):
        data = self.base()
        data["positions"] = {"after_home": [0.5, 1, 0.25]}
        self.assertEqual(nodeconfig.from_dict(data).positions["after_home"], {"x": 0.5, "y": 1.0, "z": 0.25})
        self.assertEqual(nodeconfig.from_dict(self.base()).positions, {})
        for bad in ({"after_home": [0.5, 2, 0.25]}, {"after_home": [0.5, 1]}, {"after_home": "home"},
                    {"after_home": [0.5, True, 0.2]}, {"load": [0, 0, 0]}):
            data = self.base()
            data["positions"] = bad
            with self.subTest(positions=bad), self.assertRaises(nodeconfig.ConfigError):
                nodeconfig.from_dict(data)

    def test_reply_silence_and_light_off_timeout(self):
        def controller(**values):
            data = self.base()
            data["controller"].update(values)
            return nodeconfig.from_dict(data).controller

        self.assertEqual((controller().reply_silence_s, controller().light_off_timeout_s), (5.0, 10.0))
        self.assertEqual(controller(reply_silence_s=4.0, light_off_timeout_s=6.5).reply_silence_s, 4.0)
        # Silence must span two of Marlin's 2 s keepalives; light-off must leave
        # time for a recovery to finish first.
        for values, key in (({"reply_silence_s": 3.9}, "reply_silence_s"),
                            ({"reply_silence_s": 0}, "reply_silence_s"),
                            ({"light_off_timeout_s": 7.0}, "light_off_timeout_s"),
                            ({"reply_silence_s": 6.0, "light_off_timeout_s": 8.0}, "light_off_timeout_s"),
                            ({"light_off_timeout_s": True}, "light_off_timeout_s")):
            with self.subTest(values=values), self.assertRaisesRegex(nodeconfig.ConfigError, key):
                controller(**values)

    def test_bad_values_are_rejected(self):
        cases = [
            ("limits", {"x": [1, 0], "y": [0, 1], "z": [0, 1]}),
            ("feeds", {"jog_xy": 5, "jog_z": 1, "move_xy": 1, "move_z": 1, "max_xy": 1, "max_z": 1}),
            ("controller", {"dialect": "klipper", "port": "/dev/x", "baud": 1}),
            ("relay", {"line": 22, "colour": "red"}),
            ("camera", {"backend": "webcam"}),
        ]
        for section, value in cases:
            data = self.base()
            data[section] = value
            with self.subTest(section=section), self.assertRaises(nodeconfig.ConfigError):
                nodeconfig.from_dict(data)


class YuvTests(unittest.TestCase):
    def test_roi_normalization(self):
        sensor, default = (4056, 3040), (512, 512)
        self.assertEqual(yuv.normalize_roi(None, sensor, default), [1772, 1264, 512, 512])
        self.assertEqual(yuv.normalize_roi([-5, 3, 101, 99], sensor, default), [0, 2, 100, 98])
        self.assertEqual(yuv.normalize_roi([4100, 3100, 64, 64], sensor, default), [4054, 3038, 2, 2])
        with self.assertRaises(CommandError):
            yuv.normalize_roi([0, 0, 0, 10], sensor, default)

    def test_padded_planes_and_crop(self):
        width, height, stride = 8, 4, 12
        array = np.zeros((height * 3 // 2, stride), dtype=np.uint8)
        array[:height, :width] = np.arange(width * height).reshape(height, width)
        chroma = array[height:].reshape(-1)
        quarter = (height // 2) * (stride // 2)
        chroma[:quarter] = 100   # U
        chroma[quarter: 2 * quarter] = 200  # V
        y, u, v = yuv.planes_from_padded(array, (width, height))
        self.assertEqual(y.shape, (4, 8))
        self.assertTrue((u == 100).all() and (v == 200).all())
        roi = [2, 2, 4, 2]
        self.assertEqual(yuv.roi_bytes(y, u, v, roi, "y8"), bytes([18, 19, 20, 21, 26, 27, 28, 29]))
        self.assertEqual(len(yuv.roi_bytes(y, u, v, roi, "rgb888")), 4 * 2 * 3)

    def test_neutral_chroma_gives_grey(self):
        y = np.full((4, 4), 77, np.uint8)
        neutral = np.full((2, 2), 128, np.uint8)
        rgb = np.frombuffer(yuv.roi_bytes(y, neutral, neutral, [0, 0, 4, 4], "rgb888"), np.uint8)
        self.assertTrue((rgb == 77).all())

    def test_packed_planes(self):
        width, height = 4, 2
        buffer = bytes(range(8)) + bytes([1, 2]) + bytes([3, 4])
        y, u, v = yuv.planes_from_packed(buffer, (width, height))
        self.assertEqual(y.tolist(), [[0, 1, 2, 3], [4, 5, 6, 7]])
        self.assertEqual((u.tolist(), v.tolist()), ([[1, 2]], [[3, 4]]))


if __name__ == "__main__":
    unittest.main()
