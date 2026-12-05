"""Raw Bayer frames: describing the stream, and packing for the fake camera.

The node writes raw buffers exactly as libcamera delivers them (DN-MFDIG-16
D1, §7.3). It never unpacks them; the workstation does (tools/raw2png.py).
"""

import re

import numpy as np


_FOURCC = re.compile(r"S([RGB]{4})(\d+)(?:_(\w+))?")


def describe(fourcc, size, stride, framesize=None, sensor_bit_depth=None):
    """The tile-record format of a raw stream, from its actual configuration.

    For example SBGGR12_CSI2P is 12-bit BGGR in MIPI CSI-2 packing: two
    pixels in three bytes, rows stride bytes apart.
    """
    width, height = (int(v) for v in size)
    match = _FOURCC.fullmatch(fourcc)
    bayer, bits, packing = match.groups() if match else (None, None, None)
    return {
        "kind": "raw",
        "fourcc": fourcc,
        "width": width,
        "height": height,
        "stride": int(stride),
        "bytes": int(framesize) if framesize is not None else int(stride) * height,
        "bit_depth": int(bits) if bits else sensor_bit_depth,
        "bayer": bayer,
        "packing": packing,
    }


def pack_csi2p12(pixels, stride):
    """Pack a (height, width) array of 12-bit values as CSI-2 RAW12.

    Bytes 0 and 1 hold the high 8 bits of pixels 0 and 1; byte 2 holds their
    low 4 bits, pixel 0 in the low nibble. Rows are padded to stride bytes.
    """
    pixels = np.asarray(pixels, dtype=np.uint16)
    height, width = pixels.shape
    if width % 2 or stride < width * 3 // 2:
        raise ValueError("RAW12 needs an even width and stride >= 1.5 x width")
    even, odd = pixels[:, 0::2], pixels[:, 1::2]
    packed = np.zeros((height, stride), dtype=np.uint8)
    triples = packed[:, : width * 3 // 2].reshape(height, -1, 3)
    triples[:, :, 0] = even >> 4
    triples[:, :, 1] = odd >> 4
    triples[:, :, 2] = ((odd & 0x0F) << 4) | (even & 0x0F)
    return packed.reshape(-1)
