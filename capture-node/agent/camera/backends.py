"""Camera sessions. Only CameraManager creates these.

Every session runs in the manager's single camera thread and returns a Frame
whose exposure start is on the CLOCK_BOOTTIME timeline used by motion.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np

from .. import clock, errors
from ..errors import CommandError
from . import raw, yuv


@dataclass
class Frame:
    data: bytes
    width: int
    height: int
    format: str
    exposure_start_ns: int
    exposure_us: float | None
    gain: float | None
    frames_discarded: int | None
    timestamp_source: str


@dataclass
class RawFrame:
    """A full raw Bayer buffer exactly as delivered, with its frame metadata."""
    data: object               # supports the buffer protocol
    format: dict               # raw.describe() of the stream
    exposure_start_ns: int
    metadata: dict
    frames_discarded: int
    timestamp_source: str


def locked_controls(config):
    missing = [key for key in ("exposure_us", "analogue_gain", "colour_gains") if getattr(config, key) is None]
    if missing:
        raise CommandError(errors.CAMERA_NOT_CONFIGURED,
                           f"set camera.{', camera.'.join(missing)} in the node config before ROI capture")
    return {
        "AeEnable": False,
        "AwbEnable": False,
        "ExposureTime": int(config.exposure_us),
        "AnalogueGain": float(config.analogue_gain),
        "ColourGains": tuple(float(g) for g in config.colour_gains),
    }


class Picamera2Session:
    """Persistent full-resolution YUV420 still session with locked controls."""

    name = "picamera2"

    def __init__(self, config):
        from picamera2 import MappedArray, Picamera2

        self._config = config
        self._mapped = MappedArray
        self._controls = locked_controls(config)
        size = tuple(config.sensor_size)
        self._cam = Picamera2()
        try:
            still = self._cam.create_still_configuration(
                main={"size": size, "format": "YUV420"},
                # A full-size raw stream forces the unbinned 4056x3040 sensor mode.
                raw={"size": size},
                buffer_count=config.buffer_count,
                queue=False,
                controls=self._controls,
            )
            self._cam.configure(still)
            actual = self._cam.camera_configuration()
            sensor = tuple(actual.get("sensor", {}).get("output_size") or actual["raw"]["size"])
            if sensor != size or tuple(actual["main"]["size"]) != size:
                raise CommandError(errors.CAMERA_ERROR,
                                   f"camera configured {sensor} / {actual['main']['size']}, not the full {size} mode")
            stream = actual["raw"]
            self.raw_format = raw.describe(stream["format"], stream["size"], stream["stride"],
                                           stream.get("framesize"), actual.get("sensor", {}).get("bit_depth"))
            self._cam.start()
        except BaseException:
            self._cam.close()
            raise

    def _settled(self, metadata):
        exposure = metadata.get("ExposureTime")
        gain = metadata.get("AnalogueGain")
        if exposure is None or gain is None:
            return False
        want_exposure = self._controls["ExposureTime"]
        want_gain = self._controls["AnalogueGain"]
        return abs(exposure - want_exposure) <= max(50, 0.02 * want_exposure) and abs(gain - want_gain) <= 0.05 * want_gain

    def _capture(self, not_before_ns, discard_frames, take):
        """Return take(request, metadata, exposure start, frames dropped) for the
        first frame that began exposing at or after not_before_ns under the
        locked controls, once discard_frames frames have been dropped."""
        dropped = 0
        for _ in range(self._config.max_frames_per_capture):
            request = self._cam.capture_request()
            try:
                metadata = request.get_metadata()
                exposure_us = metadata.get("ExposureTime", 0)
                # SensorTimestamp is the start of frame readout (CLOCK_BOOTTIME).
                # Subtracting the exposure gives when the first row began to integrate.
                start_ns = metadata["SensorTimestamp"] - int(exposure_us * 1000)
                if dropped < discard_frames or start_ns < not_before_ns or not self._settled(metadata):
                    dropped += 1
                    continue
                return take(request, metadata, start_ns, dropped)
            finally:
                request.release()
        raise CommandError(errors.CAMERA_ERROR,
                           f"no frame with locked controls exposed after settling within "
                           f"{self._config.max_frames_per_capture} frames")

    def capture_roi(self, roi, fmt, not_before_ns, discard_frames):
        def take(request, metadata, start_ns, dropped):
            with self._mapped(request, "main") as mapped:
                y, u, v = yuv.planes_from_padded(mapped.array, self._config.sensor_size)
                data = yuv.roi_bytes(y, u, v, roi, fmt)
            return Frame(data, roi[2], roi[3], fmt, start_ns, metadata.get("ExposureTime"),
                         metadata.get("AnalogueGain"), dropped, "SensorTimestamp")

        return self._capture(not_before_ns, discard_frames, take)

    def capture_raw(self, not_before_ns, discard_frames):
        def take(request, metadata, start_ns, dropped):
            # make_buffer copies, so the request can go back to the camera at once.
            data = request.make_buffer("raw")
            return RawFrame(data, dict(self.raw_format), start_ns, dict(metadata), dropped, "SensorTimestamp")

        return self._capture(not_before_ns, discard_frames, take)

    def close(self):
        try:
            self._cam.stop()
        finally:
            self._cam.close()


class RpicamSession:
    """Fallback: one rpicam-still process per ROI request.

    Slow on a Pi 3B+ (the process opens and configures the camera each time),
    but it needs no Python camera bindings. The frame is cropped here so the
    ROI is never scaled.
    """

    name = "rpicam"

    def __init__(self, config):
        self._config = config
        self._controls = locked_controls(config)

    def capture_roi(self, roi, fmt, not_before_ns, discard_frames):
        while (wait := not_before_ns - clock.now_ns()) > 0:
            time.sleep(wait / 1e9)
        width, height = self._config.sensor_size
        workdir = "/dev/shm" if os.path.isdir("/dev/shm") else None
        with tempfile.TemporaryDirectory(dir=workdir, prefix="mfdig-roi-") as work:
            output = Path(work) / "frame.yuv"
            red, blue = self._controls["ColourGains"]
            started = clock.now_ns()
            subprocess.run(
                [
                    "rpicam-still", "--nopreview", "--immediate", "--encoding", "yuv420",
                    "--width", str(width), "--height", str(height),
                    "--shutter", str(self._controls["ExposureTime"]),
                    "--gain", str(self._controls["AnalogueGain"]),
                    "--awbgains", f"{red},{blue}",
                    "--output", str(output),
                ],
                check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            y, u, v = yuv.planes_from_packed(output.read_bytes(), (width, height))
            data = yuv.roi_bytes(y, u, v, roi, fmt)
        # The process opened the camera after `started`, so exposure began later.
        return Frame(data, roi[2], roi[3], fmt, started, self._controls["ExposureTime"],
                     self._controls["AnalogueGain"], None, "process_start")

    def capture_raw(self, not_before_ns, discard_frames):
        raise CommandError(errors.CAMERA_ERROR,
                           "still.full needs the Picamera2 backend, which is qualified on HW1. "
                           "The rpicam fallback cannot deliver the raw buffer unencoded: "
                           "rpicam-still --raw writes a DNG on the node (DN-MFDIG-16 D1).")

    def close(self):
        pass


class FakeSession:
    """Synthetic camera for offline tests: sharpest at camera.fake.peak_z.

    z_source() returns the stage Z (mm) at the moment it is called; frames are
    rendered at the end of each simulated exposure.
    """

    name = "fake"

    def __init__(self, config, z_source):
        fake = config.fake
        self._config = config
        self._z_source = z_source
        self.peak_z = float(fake.get("peak_z", 10.0))
        self.blur_per_mm = float(fake.get("blur_per_mm", 40.0))
        self.frame_s = float(fake.get("frame_ms", 30)) / 1000.0
        self.exposure_us = float(config.exposure_us or 8000)
        self.gain = float(config.analogue_gain or 1.0)
        self._rng = np.random.default_rng(1)
        self.frames = 0

    def _render(self, roi, z):
        x, y, w, h = roi
        sigma = min(abs(z - self.peak_z) * self.blur_per_mm, 30.0)
        radius = int(np.ceil(3 * sigma))
        rows, cols = np.mgrid[y - radius: y + h + radius, x - radius: x + w + radius]
        # Fine text-like texture defined in sensor coordinates, so crops agree.
        hashed = (rows * 73856093) ^ (cols * 19349663)
        texture = np.where((hashed % 7) < 3, 40.0, 210.0)
        texture *= 0.75 + 0.25 * np.sin(cols * 0.9) * np.sin(rows * 0.7)
        if radius:
            taps = np.arange(-radius, radius + 1)
            kernel = np.exp(-(taps ** 2) / (2 * sigma ** 2))
            kernel /= kernel.sum()
            texture = np.lib.stride_tricks.sliding_window_view(texture, kernel.size, axis=1) @ kernel
            texture = np.lib.stride_tricks.sliding_window_view(texture, kernel.size, axis=0) @ kernel
        texture = texture[: h, : w] + self._rng.normal(0, 1.0, (h, w))
        return np.clip(np.rint(texture), 0, 255).astype(np.uint8)

    def _next_frame(self, not_before_ns, discard_frames):
        """Simulated frames until one qualifies: (exposure start, frames dropped)."""
        dropped = 0
        while True:
            time.sleep(self.frame_s)
            self.frames += 1
            start = clock.now_ns() - int(self.exposure_us * 1000)
            if dropped < discard_frames or start < not_before_ns:
                dropped += 1
                continue
            return start, dropped

    def capture_roi(self, roi, fmt, not_before_ns, discard_frames):
        start, dropped = self._next_frame(not_before_ns, discard_frames)
        luma = self._render(roi, self._z_source())
        if fmt == "y8":
            data = luma.tobytes()
        else:
            data = np.repeat(luma[:, :, None], 3, axis=2).tobytes()
        return Frame(data, roi[2], roi[3], fmt, start, self.exposure_us, self.gain, dropped, "fake")

    def capture_raw(self, not_before_ns, discard_frames):
        """A 12-bit BGGR CSI-2 packed frame of fake.full_size, rows padded to
        32 bytes as on HW1, with metadata shaped like Picamera2's."""
        width, height = self._config.fake.get("full_size", self._config.sensor_size)
        start, dropped = self._next_frame(not_before_ns, discard_frames)
        pixels = self._render([0, 0, width, height], self._z_source()).astype(np.uint16) * 16
        stride = -(-width * 3 // 2 // 32) * 32
        data = raw.pack_csi2p12(pixels, stride)
        metadata = {
            "SensorTimestamp": start + int(self.exposure_us * 1000),
            "ExposureTime": int(self.exposure_us),
            "AnalogueGain": self.gain,
            "DigitalGain": 1.0,
            "ColourGains": list(self._config.colour_gains or (1.0, 1.0)),
            "SensorBlackLevels": [4096, 4096, 4096, 4096],
        }
        frame_format = raw.describe("SBGGR12_CSI2P", (width, height), stride, data.size, 12)
        return RawFrame(data, frame_format, start, metadata, dropped, "fake")

    def close(self):
        pass
