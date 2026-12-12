"""CameraManager: the only code in the agent that opens the camera.

Modes:
- idle: nothing holds the camera.
- still_session: a persistent locked-exposure session for ROI stills and
  raw full-resolution tiles. It closes after camera.idle_timeout_s without
  requests.

There is deliberately no streaming or preview mode on the node.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import dataclasses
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
        self.config = self._configured = config.camera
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

    async def _capture(self, what, method, *args):
        """Run a session capture method, opening the session first if needed.
        The session stays open and closes after camera.idle_timeout_s."""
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
            return await self._run(getattr(self._session, method), *args)
        except CommandError:
            raise
        except subprocess.CalledProcessError as error:
            raise CommandError(errors.CAMERA_ERROR, f"rpicam-still failed: {error.stderr!r}") from error
        except Exception as error:
            await self.close()
            raise CommandError(errors.CAMERA_ERROR, f"{what} failed: {error}") from error
        finally:
            self._arm_idle()

    async def capture_roi(self, roi, fmt, not_before_ns, discard_frames):
        if fmt not in yuv.FORMATS:
            raise CommandError(errors.INVALID_PARAMS, f"format must be one of {', '.join(yuv.FORMATS)}")
        roi = self.normalize_roi(roi)
        frame = await self._capture("ROI capture", "capture_roi", roi, fmt, not_before_ns, discard_frames)
        self.last_capture = {"roi": roi, "format": fmt, "exposure_start_ns": frame.exposure_start_ns}
        return roi, frame

    async def capture_raw(self, not_before_ns, discard_frames):
        """The full raw Bayer frame from the locked session, unconverted."""
        # Machine values have no defaults: no auto-exposure fallback, on any backend.
        backends.locked_controls(self.config)
        frame = await self._capture("raw capture", "capture_raw", not_before_ns, discard_frames)
        size = [frame.format["width"], frame.format["height"]]
        self.last_capture = {"roi": [0, 0, *size], "format": "raw", "exposure_start_ns": frame.exposure_start_ns}
        return frame

    async def use_controls(self, exposure_us=None, analogue_gain=None, colour_gains=None):
        """Lock these controls in place of the config's, for a job (DN-MFDIG-16
        6.2), or with no arguments go back to the config's. A change closes the
        session, so the next capture opens one with the new controls."""
        if exposure_us is None:
            wanted = self._configured
        else:
            wanted = dataclasses.replace(self._configured, exposure_us=exposure_us, analogue_gain=analogue_gain,
                                         colour_gains=tuple(colour_gains))
        if wanted != self.config:
            await self.close()
            self.config = wanted
            log.info("camera controls: exposure %s us, gain %s, colour gains %s",
                     wanted.exposure_us, wanted.analogue_gain, wanted.colour_gains)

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
            "buffer_count": self.config.buffer_count,
            "locked_controls": locked,
            "idle_timeout_s": self.config.idle_timeout_s,
            "default_roi": self.normalize_roi(None),
            "last_capture": self.last_capture,
        }
