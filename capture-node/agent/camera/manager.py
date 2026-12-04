"""CameraManager: the only code in the agent that opens the camera.

Modes:
- idle: nothing holds the camera.
- still_session: a persistent locked-exposure session for ROI stills. It
  closes after camera.idle_timeout_s without requests.
- full: a full-resolution tile capture through the existing HW1 procedure.

There is deliberately no streaming or preview mode on the node.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import subprocess

from .. import errors
from ..errors import CommandError
from . import backends, yuv


log = logging.getLogger("mfdig.camera")


def _picamera2_available():
    try:
        import picamera2  # noqa: F401
    except Exception as error:  # ImportError or a libcamera binding failure
        log.info("Picamera2 unavailable (%s); ROI stills fall back to rpicam-still", error)
        return False
    return True


class CameraManager:
    def __init__(self, config, z_source=None):
        self.config = config.camera
        self._z_source = z_source or (lambda: 0.0)
        self._executor = ThreadPoolExecutor(1, thread_name_prefix="camera")
        self._session = None
        self._idle_handle = None
        self.mode = "idle"
        self.backend = self._choose_backend()
        self.last_capture = None

    def _choose_backend(self):
        backend = self.config.backend
        if backend == "auto":
            backend = "picamera2" if _picamera2_available() else "rpicam"
        return backend

    def _new_session(self):
        if self.backend == "picamera2":
            return backends.Picamera2Session(self.config)
        if self.backend == "rpicam":
            return backends.RpicamSession(self.config)
        return backends.FakeSession(self.config, self._z_source)

    async def _run(self, function, *args):
        return await asyncio.get_running_loop().run_in_executor(self._executor, function, *args)

    def normalize_roi(self, roi):
        return yuv.normalize_roi(roi, self.config.sensor_size, self.config.default_roi_size)

    async def capture_roi(self, roi, fmt, not_before_ns, discard_frames):
        if fmt not in yuv.FORMATS:
            raise CommandError(errors.INVALID_PARAMS, f"format must be one of {', '.join(yuv.FORMATS)}")
        roi = self.normalize_roi(roi)
        if self._session is None:
            try:
                self._session = await self._run(self._new_session)
            except CommandError:
                raise
            except Exception as error:
                raise CommandError(errors.CAMERA_ERROR, f"cannot open the camera: {error}") from error
            self.mode = "still_session"
            log.info("camera session opened (%s)", self.backend)
        self._cancel_idle()
        try:
            frame = await self._run(self._session.capture_roi, roi, fmt, not_before_ns, discard_frames)
        except CommandError:
            raise
        except subprocess.CalledProcessError as error:
            raise CommandError(errors.CAMERA_ERROR, f"rpicam-still failed: {error.stderr!r}") from error
        except Exception as error:
            await self.close()
            raise CommandError(errors.CAMERA_ERROR, f"ROI capture failed: {error}") from error
        finally:
            self._arm_idle()
        self.last_capture = {"roi": roi, "format": fmt, "exposure_start_ns": frame.exposure_start_ns}
        return roi, frame

    async def capture_full(self, output):
        """Full-resolution PNG tile, saved node-side as the HW1 image does."""
        await self.close()
        self.mode = "full"
        try:
            if self.backend == "fake":
                return await self._run(backends.FakeSession(self.config, self._z_source).capture_full, output)
            from .. import hw1

            await self._run(hw1.capture, output)
            return output
        except FileExistsError as error:
            raise CommandError(errors.FILE_EXISTS, str(error)) from error
        except (OSError, ValueError, SyntaxError, subprocess.SubprocessError) as error:
            raise CommandError(errors.CAMERA_ERROR, f"full-resolution capture failed: {error}") from error
        finally:
            self.mode = "idle"

    def _cancel_idle(self):
        if self._idle_handle is not None:
            self._idle_handle.cancel()
            self._idle_handle = None

    def _arm_idle(self):
        self._cancel_idle()
        if self._session is not None:
            loop = asyncio.get_running_loop()
            self._idle_handle = loop.call_later(
                self.config.idle_timeout_s, lambda: asyncio.ensure_future(self.close())
            )

    async def close(self):
        self._cancel_idle()
        session, self._session = self._session, None
        if session is not None:
            await self._run(session.close)
            log.info("camera session closed")
        self.mode = "idle"

    async def shutdown(self):
        await self.close()
        self._executor.shutdown(wait=True)

    def status(self):
        locked = {
            "exposure_us": self.config.exposure_us,
            "analogue_gain": self.config.analogue_gain,
            "colour_gains": list(self.config.colour_gains) if self.config.colour_gains else None,
        }
        return {
            "backend": self.backend,
            "mode": self.mode,
            "sensor_size": list(self.config.sensor_size),
            "locked_controls": locked,
            "idle_timeout_s": self.config.idle_timeout_s,
            "default_roi": self.normalize_roi(None),
            "last_capture": self.last_capture,
        }
