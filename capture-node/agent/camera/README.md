# Camera

Tile capture helpers wrapping `raspistill` / `rpicam-still`.

Handles single-tile capture, autofocus routines, and focus plane leveling across the four corners of the fiche.

## CameraManager (proposed, offline-tested)

`manager.py` holds the only code in the agent that opens the camera. It runs every camera call on one dedicated thread.

| Mode | Use |
|---|---|
| `idle` | Nothing holds the camera |
| `still_session` | Persistent Picamera2 session for ROI stills. Full 4056 × 3040 YUV420 with a full-size raw stream, which forces the unbinned sensor mode. Exposure, gain and colour gains are locked from config. Closes after `camera.idle_timeout_s`. |
| `full` | Full-resolution PNG tile through `hw1.capture`, the bench-tested `rpicam-still` procedure. Any open session is closed first. |

There is no preview or streaming mode. ROIs are cropped in NumPy from the full frame, never scaled. `backends.py` also has an `rpicam-still --immediate` fallback, used when Picamera2 cannot be imported, and a fake backend for the tests.

A frame counts only if its first row began exposing after the requested time. That time is `SensorTimestamp − ExposureTime`, on `CLOCK_BOOTTIME`. The frame's metadata must also show the locked exposure and gain in effect.

Not yet measured on the Pi 3B+: Picamera2 in the container, ROI latency (target under 500 ms for 512 × 512 y8), CMA headroom for two full-resolution buffers, and fallback latency. See [TP-MFDIG-04](../../../docs/TP-MFDIG-04.md).
