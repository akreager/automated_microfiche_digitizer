"""ROI handling and YUV420 conversion for uncompressed stills.

ROIs are sensor pixels [x, y, w, h] at full resolution. They are aligned to
even values so the half-resolution chroma planes line up with the crop.
"""

import numpy as np

from .. import errors
from ..errors import CommandError


FORMATS = ("y8", "rgb888")


def normalize_roi(roi, sensor_size, default_size):
    """Clamp an ROI to the sensor and align it to even pixels.

    None means the centred default_size region.
    """
    sensor_w, sensor_h = sensor_size
    if roi is None:
        w, h = default_size
        roi = [(sensor_w - w) // 2, (sensor_h - h) // 2, w, h]
    x, y, w, h = (int(v) for v in roi)
    if w <= 0 or h <= 0:
        raise CommandError(errors.INVALID_PARAMS, "ROI width and height must be positive", roi=list(roi))
    x = min(max(x, 0), sensor_w - 2) & ~1
    y = min(max(y, 0), sensor_h - 2) & ~1
    w = max(min(w, sensor_w - x) & ~1, 2)
    h = max(min(h, sensor_h - y) & ~1, 2)
    return [x, y, w, h]


def planes_from_padded(array, sensor_size):
    """Split Picamera2's padded YUV420 array, shape (h * 3 / 2, stride)."""
    width, height = sensor_size
    stride = array.shape[1]
    y = array[:height, :width]
    chroma = array[height:].reshape(-1)
    quarter = (height // 2) * (stride // 2)
    u = chroma[:quarter].reshape(height // 2, stride // 2)[:, : width // 2]
    v = chroma[quarter: 2 * quarter].reshape(height // 2, stride // 2)[:, : width // 2]
    return y, u, v


def planes_from_packed(buffer, sensor_size):
    """Split an unpadded I420 buffer, as rpicam-still writes for -e yuv420."""
    width, height = sensor_size
    data = np.frombuffer(buffer, dtype=np.uint8)
    luma = width * height
    quarter = luma // 4
    if data.size < luma + 2 * quarter:
        raise CommandError(errors.CAMERA_ERROR, f"short YUV420 frame: {data.size} bytes")
    y = data[:luma].reshape(height, width)
    u = data[luma: luma + quarter].reshape(height // 2, width // 2)
    v = data[luma + quarter: luma + 2 * quarter].reshape(height // 2, width // 2)
    return y, u, v


def roi_bytes(y, u, v, roi, fmt):
    """Return the ROI as y8 (w*h bytes) or rgb888 (w*h*3 bytes)."""
    x, top, w, h = roi
    luma = y[top: top + h, x: x + w]
    if fmt == "y8":
        return np.ascontiguousarray(luma).tobytes()
    if fmt != "rgb888":
        raise CommandError(errors.INVALID_PARAMS, f"unsupported format {fmt!r}")
    cx, cy = x // 2, top // 2
    cu = u[cy: cy + h // 2, cx: cx + w // 2].astype(np.float32) - 128.0
    cv = v[cy: cy + h // 2, cx: cx + w // 2].astype(np.float32) - 128.0
    cu = cu.repeat(2, axis=0).repeat(2, axis=1)
    cv = cv.repeat(2, axis=0).repeat(2, axis=1)
    lum = luma.astype(np.float32)
    # Full-range BT.601 (sYCC), the colour space libcamera uses for stills.
    rgb = np.stack(
        (lum + 1.402 * cv, lum - 0.344136 * cu - 0.714136 * cv, lum + 1.772 * cu), axis=-1
    )
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8).tobytes()
