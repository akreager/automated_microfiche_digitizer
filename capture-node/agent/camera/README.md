# Camera

Tile capture helpers wrapping `raspistill` / `rpicam-still`.

Handles single-tile capture, autofocus routines, and focus plane leveling across the four corners of the fiche.

## CameraManager (proposed, offline-tested)

`manager.py` holds the only code in the agent that opens the camera. It runs every camera call on one dedicated thread.

| Mode | Use |
|---|---|
| `idle` | Nothing holds the camera |
| `still_session` | Persistent Picamera2 session for ROI stills and `still.full` raw tiles. Full 4056 × 3040 YUV420 with a full-size raw stream, which forces the unbinned sensor mode. Exposure, gain and colour gains are locked from config. ROIs come from the YUV stream, and `still.full` writes the raw stream's buffer unconverted (DN-MFDIG-16 D1). Closes after `camera.idle_timeout_s`. |

There is no preview or streaming mode. ROIs are cropped in NumPy from the full frame, never scaled. `backends.py` also has an `rpicam-still --immediate` fallback, used when Picamera2 cannot be imported, and a fake backend for the tests. The fallback serves ROIs only: `still.full` needs Picamera2. `raw.py` describes the raw stream for the tile sidecar. The one-shot `capture` in `hw1.py` still runs `rpicam-still` with auto exposure, as the CS-02 bring-up regression.

A frame counts only if its first row began exposing after the requested time. That time is `SensorTimestamp − ExposureTime`, on `CLOCK_BOOTTIME`. The frame's metadata must also show the locked exposure and gain in effect.

The Picamera2 session requests `camera.buffer_count` buffer sets (1–4, default 2). Read the configured count in `camera.status` or `exposure.buffer_count` in a still sidecar. With two sets HW1 dropped two frames that predated each ROI request, giving a median of 890 ms for 512 × 512 y8 in R1. In R3 free contiguous memory reached zero. See [TL-04, finding 3 and CS-13](../../../docs/TL-MFDIG-04.md). HW1 now runs two sets with a 384 MiB CMA pool (`dtoverlay=vc4-kms-v3d,cma-384`). CS-15 passed on that setting in TL-04 R6: 200 full tiles and ten session reopens under a full page cache, with no allocation failure. Fallback latency remains unqualified.
