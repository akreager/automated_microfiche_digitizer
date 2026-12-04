"""Shipped node configs stay valid; machine values have no silent defaults;
ROI alignment and YUV420 cropping match the sensor layout."""

import unittest

import numpy as np

import support
from agent import nodeconfig
from agent.camera import yuv
from agent.errors import CommandError


class ConfigTests(unittest.TestCase):
    def test_shipped_configs_load(self):
        for name in ("hw1-marlin.yaml", "hw2-grblhal.example.yaml", "offline-sim.yaml"):
            with self.subTest(name=name):
                config = nodeconfig.load(support.ROOT / "config" / name)
                self.assertIn(config.controller.dialect, nodeconfig.DIALECTS)
        hw1 = nodeconfig.load(support.ROOT / "config" / "hw1-marlin.yaml")
        self.assertFalse(hw1.relay.active_high, "HW1's GPIO22 relay is active-low")
        self.assertEqual(hw1.controller.baud, 250000)
        self.assertIsNone(hw1.camera.exposure_us, "exposure must be measured, not defaulted")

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
