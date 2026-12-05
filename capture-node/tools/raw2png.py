#!/usr/bin/env python3
"""Convert a raw still.full tile to a viewable PNG, on the workstation.

  raw2png.py TILE.raw [-o TILE.png] [--sidecar TILE.json] [--no-white-balance]

The node writes the camera's raw Bayer buffer unconverted, with a .json
sidecar that gives its format (DN-MFDIG-16 D1, §7.3). This tool checks the
sidecar's SHA-256 and prints the format, the delivered exposure and gains,
and per-channel raw statistics, including the pixels at the white level
(clipped). It then writes an 8-bit sRGB PNG at full sensor resolution:
black level subtracted, white-balanced with the frame's ColourGains,
bilinear demosaic, and no colour matrix, denoise or sharpening.

The PNG is for viewing. For measurements, import this file and use load(),
which returns the linear raw values with the sidecar.

Needs Python 3 with NumPy and Pillow.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


CHANNELS = "RGB"
# Normalized-convolution weights: bilinear interpolation on a Bayer grid.
KERNELS = {
    "R": ((1, 2, 1), (2, 4, 2), (1, 2, 1)),
    "G": ((0, 1, 0), (1, 4, 1), (0, 1, 0)),
    "B": ((1, 2, 1), (2, 4, 2), (1, 2, 1)),
}


def unpack(data, fmt):
    """The (height, width) uint16 raw values of a buffer in the given format."""
    width, height, stride = fmt["width"], fmt["height"], fmt["stride"]
    if (fmt.get("packing"), fmt.get("bit_depth")) != ("CSI2P", 12):
        raise ValueError(f"unsupported raw format {fmt.get('fourcc')!r}: only 12-bit CSI-2 packing")
    buffer = np.frombuffer(data, dtype=np.uint8)
    if buffer.size < stride * height:
        raise ValueError(f"buffer has {buffer.size} bytes; {height} rows of {stride} need {stride * height}")
    # Two pixels in three bytes: the high 8 bits of each, then both low nibbles.
    triples = buffer[: stride * height].reshape(height, stride)[:, : width * 3 // 2]
    triples = triples.reshape(height, -1, 3).astype(np.uint16)
    pixels = np.empty((height, width), dtype=np.uint16)
    pixels[:, 0::2] = (triples[:, :, 0] << 4) | (triples[:, :, 2] & 0x0F)
    pixels[:, 1::2] = (triples[:, :, 1] << 4) | (triples[:, :, 2] >> 4)
    return pixels


def load(raw_path, sidecar_path=None):
    """Return (pixels, record, data) for a tile and its sidecar."""
    raw_path = Path(raw_path)
    sidecar_path = Path(sidecar_path) if sidecar_path else raw_path.with_suffix(".json")
    record = json.loads(sidecar_path.read_text(encoding="utf-8"))
    data = raw_path.read_bytes()
    return unpack(data, record["format"]), record, data


def sites(bayer):
    """{(row, col): name} of the 2 x 2 pattern, naming greens Gr and Gb as
    libcamera orders SensorBlackLevels: R, Gr, Gb, B."""
    red_row = bayer.index("R") // 2
    names = {}
    for i, colour in enumerate(bayer):
        row, col = divmod(i, 2)
        names[(row, col)] = colour if colour != "G" else ("Gr" if row == red_row else "Gb")
    return names


def _convolve3(image, kernel):
    padded = np.pad(image, 1)
    out = np.zeros_like(image)
    height, width = image.shape
    for dy, row in enumerate(kernel):
        for dx, weight in enumerate(row):
            if weight:
                out += weight * padded[dy: dy + height, dx: dx + width]
    return out


def to_linear_rgb(pixels, record, white_balance=True):
    """Full-resolution linear RGB scaled so the white level is 1."""
    fmt, exposure = record["format"], record["exposure"]
    pattern = sites(fmt["bayer"])
    levels = dict(zip(("R", "Gr", "Gb", "B"), exposure.get("black_level") or (0, 0, 0, 0)))
    span = 2 ** fmt["bit_depth"] - 1 - max(levels.values())
    linear = pixels.astype(np.float32)
    for (row, col), name in pattern.items():
        linear[row::2, col::2] -= levels[name]
    rgb = np.empty(pixels.shape + (3,), dtype=np.float32)
    for index, colour in enumerate(CHANNELS):
        mask = np.zeros(pixels.shape, dtype=np.float32)
        for (row, col), name in pattern.items():
            if name[0] == colour:
                mask[row::2, col::2] = 1.0
        kernel = KERNELS[colour]
        rgb[:, :, index] = _convolve3(linear * mask, kernel) / _convolve3(mask, kernel)
    rgb /= span
    gains = exposure.get("colour_gains")
    if white_balance and gains:
        rgb[:, :, 0] *= gains[0]
        rgb[:, :, 2] *= gains[1]
    return rgb


def to_srgb8(rgb):
    value = np.clip(rgb, 0.0, 1.0)
    value = np.where(value <= 0.0031308, 12.92 * value, 1.055 * np.power(value, 1 / 2.4) - 0.055)
    return np.rint(value * 255).astype(np.uint8)


def report(pixels, record, data):
    """Lines describing the tile; the second item is False on a checksum mismatch."""
    fmt, exposure = record["format"], record["exposure"]
    requested = exposure.get("requested") or {}
    white = 2 ** fmt["bit_depth"] - 1
    digest = hashlib.sha256(data).hexdigest()
    intact = digest == record.get("sha256")
    lines = [
        f"{record.get('file')}: {fmt['fourcc']} {fmt['width']} x {fmt['height']}, stride {fmt['stride']}, "
        f"{len(data)} bytes, sha256 {'matches the sidecar' if intact else 'DOES NOT MATCH ' + digest}",
        f"exposure {exposure.get('exposure_us')} us (requested {requested.get('exposure_us')}), "
        f"analogue gain {exposure.get('analogue_gain')}, digital gain {exposure.get('digital_gain')}, "
        f"colour gains {exposure.get('colour_gains')}, frames discarded {exposure.get('frames_discarded')}",
        f"black level {exposure.get('black_level')} DN, white level {white} DN",
    ]
    for name, (row, col) in sorted((name, site) for site, name in sites(fmt["bayer"]).items()):
        values = pixels[row::2, col::2]
        clipped = int(np.count_nonzero(values >= white))
        lines.append(f"{name:<2} min {values.min():4d}  mean {values.mean():7.1f}  max {values.max():4d}  "
                     f"clipped {clipped} ({100 * clipped / values.size:.3f} %)")
    return lines, intact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("raw", type=Path, help="tile written by still.full")
    parser.add_argument("-o", "--output", type=Path, help="PNG to write (default: the tile name with .png)")
    parser.add_argument("--sidecar", type=Path, help="sidecar JSON (default: the tile name with .json)")
    parser.add_argument("--no-white-balance", action="store_true", help="leave out the frame's ColourGains")
    args = parser.parse_args(argv)
    try:
        pixels, record, data = load(args.raw, args.sidecar)
    except (OSError, ValueError, KeyError) as error:
        print(f"raw2png: {error}", file=sys.stderr)
        return 1
    lines, intact = report(pixels, record, data)
    print("\n".join(lines))
    if not intact:
        print("raw2png: the tile does not match its sidecar; not converted", file=sys.stderr)
        return 1
    rgb = to_linear_rgb(pixels, record, white_balance=not args.no_white_balance)
    over = [int(np.count_nonzero(rgb[:, :, i] > 1.0)) for i in range(3)]
    output = args.output or args.raw.with_suffix(".png")
    from PIL import Image

    Image.fromarray(to_srgb8(rgb), "RGB").save(output)
    print(f"wrote {output}: {rgb.shape[1]} x {rgb.shape[0]} RGB, values clipped by conversion "
          f"R {over[0]} G {over[1]} B {over[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
