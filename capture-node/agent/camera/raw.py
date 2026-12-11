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


def raw12_stride(width):
    """Bytes per row of a CSI-2 packed 12-bit frame: 1.5 bytes a pixel, rows
    padded to 32 bytes (HW1: 4056 pixels, 6112 bytes; TL-MFDIG-04 R2)."""
    return -(-width * 3 // 2 // 32) * 32


def payload_bytes(camera_config, payload):
    """The size of one full-frame tile payload (DN-MFDIG-16 7.3), for the
    staging-space check before a job starts."""
    if camera_config.backend == "fake":
        width, height = camera_config.fake.get("full_size", camera_config.sensor_size)
    else:
        width, height = camera_config.sensor_size
    return width * height if payload == "y8" else raw12_stride(width) * height


def black_levels(metadata, bit_depth):
    """libcamera reports SensorBlackLevels on a 16-bit scale."""
    levels = metadata.get("SensorBlackLevels")
    if levels is None or not bit_depth:
        return None
    return [level / 2 ** (16 - bit_depth) for level in levels]


def exposure_record(camera, frame):
    """The DN-MFDIG-16 7.4 exposure block of a raw frame: delivered values
    from its metadata, and the locked controls requested."""
    metadata = frame.metadata
    return {
        "exposure_us": metadata.get("ExposureTime"),
        "analogue_gain": metadata.get("AnalogueGain"),
        "digital_gain": metadata.get("DigitalGain"),
        "colour_gains": metadata.get("ColourGains"),
        "buffer_count": camera.buffer_count,
        "black_level": black_levels(metadata, frame.format.get("bit_depth")),
        "frames_discarded": frame.frames_discarded,
        "timestamp_source": frame.timestamp_source,
        "requested": {
            "exposure_us": camera.exposure_us,
            "analogue_gain": camera.analogue_gain,
            "colour_gains": list(camera.colour_gains),
        },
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
