"""Camera commands. Every exposure first proves the stage is at rest.

Capture is refused while a controller fault is latched. With the controller
connected and homed, the node runs the completion barrier and a fresh
position check before exposing. With the relay off nothing can move.
"""

from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from ... import clock, errors
from ...errors import CommandError
from ..registry import Enum, Opt, Roi, command
from ..socket_server import Reply


FORMAT = Enum("y8", "rgb888")


async def confirm_stationary(ctx):
    """Return the confirmed position, or None when no axis can be moving."""
    motion = ctx.motion
    if motion.fault:
        raise CommandError(errors.FAULTED, "capture is inhibited while a controller fault is latched",
                           fault=motion.fault)
    if not motion.connected or not motion.homed:
        # Unhomed axes cannot have been commanded, so nothing is in motion.
        return None
    return await motion.position()


def frame_result(roi, frame, position):
    return {
        "roi": roi,
        "width": frame.width,
        "height": frame.height,
        "format": frame.format,
        "t_capture": clock.wall_from_ns(frame.exposure_start_ns),
        "exposure_us": frame.exposure_us,
        "gain": frame.gain,
        "frames_discarded": frame.frames_discarded,
        "timestamp_source": frame.timestamp_source,
        "position": position,
    }


@command("camera.status", control=False)
async def camera_status(ctx):
    """Camera backend, mode, sensor size and the locked exposure settings."""
    return ctx.camera.status()


@command("still.roi", params={"roi": Opt(Roi), "format": Opt(FORMAT, "y8"), "discard_frames": Opt(int)},
         lock=("motion", "camera"))
async def still_roi(ctx, roi=None, format="y8", discard_frames=None):
    """Uncompressed full-resolution crop taken now, with no motion.

    roi is [x, y, w, h] in sensor pixels, clamped and aligned to even values;
    the default is the centred 512 x 512 region. The pixels follow the header
    as raw bytes: y8 is w*h luma, rgb888 is w*h*3.
    """
    started = clock.now_ns()
    position = await confirm_stationary(ctx)
    discard = ctx.config.focus.discard_frames if discard_frames is None else max(discard_frames, 0)
    requested = clock.now_ns()
    roi, frame = await ctx.camera.capture_roi(roi, format, requested, discard)
    finished = clock.now_ns()
    result = frame_result(roi, frame, position)
    result["timing"] = {
        "stationary_check_ms": (requested - started) / 1e6,
        "capture_ms": (finished - requested) / 1e6,
        "total_ms": (finished - started) / 1e6,
    }
    return Reply(result, frame.data)


def staged_path(staging_dir, name):
    if name is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        name = f"full-{stamp}.png"
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts or relative.suffix.lower() != ".png":
        raise CommandError(errors.INVALID_PARAMS,
                           "path must be a relative .png name inside the staging directory", param="path")
    path = Path(staging_dir, *relative.parts)
    if not path.parent.is_dir():
        raise CommandError(errors.INVALID_PARAMS, f"staging directory {path.parent} does not exist", param="path")
    return path


@command("still.full", params={"path": Opt(str)}, lock=("motion", "camera"))
async def still_full(ctx, path=None):
    """Full-resolution 4056 x 3040 PNG tile, saved on the node.

    Uses the same rpicam-still procedure as the HW1 one-shot capture. path is
    relative to the staging directory; the default is a UTC timestamp name.
    The image stays on the node, per the stage-then-transfer design.
    """
    output = staged_path(ctx.config.staging_dir, path)
    position = await confirm_stationary(ctx)
    started = clock.now_ns()
    await ctx.camera.capture_full(output)
    return {"path": str(output), "position": position, "t_start": clock.wall_from_ns(started),
            "t_saved": clock.wall_from_ns(clock.now_ns())}
