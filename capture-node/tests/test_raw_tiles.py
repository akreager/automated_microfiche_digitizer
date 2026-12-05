"""Raw tiles: packing, atomic publication and the workstation converter."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image

import support
from agent.camera import raw
from agent.staging.publish import publish
import raw2png


def random_pixels(shape, seed=0):
    return np.random.default_rng(seed).integers(0, 4096, shape, dtype=np.uint16)


class PackingTests(unittest.TestCase):
    def test_csi2p12_round_trip_with_row_padding(self):
        pixels = random_pixels((6, 20))
        fmt = raw.describe("SBGGR12_CSI2P", (20, 6), 32)
        self.assertEqual((fmt["bayer"], fmt["bit_depth"], fmt["packing"], fmt["bytes"]), ("BGGR", 12, "CSI2P", 192))
        data = raw.pack_csi2p12(pixels, 32)
        self.assertEqual(data.size, 192)
        self.assertEqual(bytes(data[:3]), bytes([pixels[0, 0] >> 4, pixels[0, 1] >> 4,
                                                 (pixels[0, 1] & 0xF) << 4 | (pixels[0, 0] & 0xF)]))
        np.testing.assert_array_equal(raw2png.unpack(data.tobytes(), fmt), pixels)

    def test_unknown_formats_are_refused(self):
        fmt = raw.describe("SRGGB10_CSI2P", (20, 6), 32)
        with self.assertRaises(ValueError):
            raw2png.unpack(bytes(192), fmt)
        with self.assertRaises(ValueError):
            raw2png.unpack(bytes(100), raw.describe("SBGGR12_CSI2P", (20, 6), 32))


class PublishTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dir = Path(work.name)

    def test_files_are_published_whole_and_readable(self):
        published = publish([(self.dir / "a.raw", np.arange(10, dtype=np.uint8)), (self.dir / "a.json", b"{}")])
        self.assertEqual(published, [self.dir / "a.raw", self.dir / "a.json"])
        self.assertEqual((self.dir / "a.raw").read_bytes(), bytes(range(10)))
        self.assertEqual(os.stat(self.dir / "a.raw").st_mode & 0o777, 0o644)
        self.assertEqual(sorted(path.name for path in self.dir.iterdir()), ["a.json", "a.raw"])

    def test_all_or_nothing(self):
        (self.dir / "b.json").write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            publish([(self.dir / "b.raw", b"new"), (self.dir / "b.json", b"new")])
        self.assertEqual(sorted(path.name for path in self.dir.iterdir()), ["b.json"])
        self.assertEqual((self.dir / "b.json").read_bytes(), b"old")


class Raw2PngTests(unittest.TestCase):
    def write_tile(self, directory, pixels, gains=(2.0, 1.5)):
        height, width = pixels.shape
        stride = -(-width * 3 // 2 // 32) * 32
        data = raw.pack_csi2p12(pixels, stride).tobytes()
        record = {
            "file": "t.raw", "sha256": hashlib.sha256(data).hexdigest(),
            "format": raw.describe("SBGGR12_CSI2P", (width, height), stride, len(data), 12),
            "exposure": {"exposure_us": 7986, "colour_gains": list(gains), "black_level": [256.0] * 4},
        }
        (directory / "t.raw").write_bytes(data)
        (directory / "t.json").write_text(json.dumps(record))
        return directory / "t.raw"

    def test_grey_card_converts_to_neutral_grey(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        # A grey that the colour gains balance: R and B read low, as on HW1.
        pixels = np.full((8, 12), 256 + 1000, dtype=np.uint16)
        pixels[1::2, 1::2] = 256 + 500   # R sites of BGGR
        pixels[0::2, 0::2] = 256 + 667   # B sites
        tile = self.write_tile(Path(work.name), pixels)
        with mock.patch("sys.stdout"):
            self.assertEqual(raw2png.main([str(tile)]), 0)
        image = np.asarray(Image.open(tile.with_suffix(".png")))
        self.assertEqual(image.shape, (8, 12, 3))
        self.assertLessEqual(int(image.max()) - int(image.min()), 1)

    def test_mismatched_checksum_is_not_converted(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        tile = self.write_tile(Path(work.name), random_pixels((8, 12)))
        tile.write_bytes(b"\0" + tile.read_bytes()[1:])
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertEqual(raw2png.main([str(tile)]), 1)
        self.assertFalse(tile.with_suffix(".png").exists())

    def test_black_levels_follow_libcamera_order(self):
        self.assertEqual(raw2png.sites("BGGR"), {(0, 0): "B", (0, 1): "Gb", (1, 0): "Gr", (1, 1): "R"})
        self.assertEqual(raw2png.sites("RGGB"), {(0, 0): "R", (0, 1): "Gr", (1, 0): "Gb", (1, 1): "B"})


if __name__ == "__main__":
    unittest.main()
