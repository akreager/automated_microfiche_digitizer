"""Camera commands. Every exposure first proves the stage is at rest.

Capture is refused while a controller fault is latched. With the controller
connected and homed, the node runs the completion barrier and a fresh
position check before exposing. With the relay off nothing can move.
"""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path, PurePosixPath

from ... import clock, errors
from ...errors import CommandError
from ...staging.publish import publish
from ..registry import Enum, Opt, Roi, command
from ..socket_server import Reply


log = logging.getLogger("mfdig.camera")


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


def staged_paths(staging_dir, name):
    """The raw tile path and its .json sidecar, inside the staging directory."""
    if name is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        name = f"full-{stamp}.raw"
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts or relative.suffix.lower() != ".raw":
        raise CommandError(errors.INVALID_PARAMS,
                           "path must be a relative .raw name inside the staging directory", param="path")
    path = Path(staging_dir, *relative.parts)
    if not path.parent.is_dir():
        raise CommandError(errors.INVALID_PARAMS, f"staging directory {path.parent} does not exist", param="path")
    sidecar = path.with_suffix(".json")
    for target in (path, sidecar):
        if target.exists() or target.is_symlink():
            raise CommandError(errors.FILE_EXISTS, f"capture destination already exists: {target}")
    return path, sidecar


def _stamp(ns):
    """A CLOCK_BOOTTIME instant as a tile-record time: UTC and boot-time ns."""
    if ns is None:
        return None
    utc = datetime.fromtimestamp(clock.wall_from_ns(ns), timezone.utc)
    return {"utc": utc.isoformat(timespec="microseconds").replace("+00:00", "Z"), "boottime_ns": ns}


def _black_levels(metadata, bit_depth):
    """libcamera reports SensorBlackLevels on a 16-bit scale."""
    levels = metadata.get("SensorBlackLevels")
    if levels is None or not bit_depth:
        return None
    return [level / 2 ** (16 - bit_depth) for level in levels]


def still_record(ctx, path, frame, digest, commanded, confirmed, timing):
    """The sidecar: the DN-MFDIG-16 §7.4 tile-record fields that apply to a
    still taken outside a job."""
    metadata = frame.metadata
    camera = ctx.config.camera
    return {
        "schema": "mfdig.still/1",
        "node_id": ctx.config.node_id,
        "file": path.name,
        "bytes": len(memoryview(frame.data).cast("B")),
        "sha256": digest,
        "format": frame.format,
        "commanded": commanded,
        "confirmed": confirmed,
        "timing": timing,
        "exposure": {
            "exposure_us": metadata.get("ExposureTime"),
            "analogue_gain": metadata.get("AnalogueGain"),
            "digital_gain": metadata.get("DigitalGain"),
            "colour_gains": metadata.get("ColourGains"),
            "buffer_count": camera.buffer_count,
            "black_level": _black_levels(metadata, frame.format.get("bit_depth")),
            "frames_discarded": frame.frames_discarded,
            "timestamp_source": frame.timestamp_source,
            "requested": {
                "exposure_us": camera.exposure_us,
                "analogue_gain": camera.analogue_gain,
                "colour_gains": list(camera.colour_gains),
            },
        },
        "metadata": metadata,
    }


def _sha256(data):
    return hashlib.sha256(memoryview(data).cast("B")).hexdigest()


@command("still.full", params={"path": Opt(str), "settle_ms": Opt(int), "discard_frames": Opt(int)},
         lock=("motion", "camera"))
async def still_full(ctx, path=None, settle_ms=None, discard_frames=None):
    """Full-resolution raw Bayer tile and a JSON sidecar, saved on the node.

    Uses the locked camera controls and the same session as still.roi, which
    stays open. The buffer is written exactly as the camera delivers it, as
    <name>.raw, with nothing sent over the socket. path is a relative .raw
    name in the staging directory; the default is a UTC timestamp name.
    After the stationary check, the frame must begin exposing at least
    settle_ms after the completion barrier, and discard_frames are dropped.
    """
    focus = ctx.config.focus
    settle_ms = focus.settle_ms if settle_ms is None else settle_ms
    discard = focus.discard_frames if discard_frames is None else discard_frames
    if settle_ms < 0 or discard < 0:
        raise CommandError(errors.INVALID_PARAMS, "settle_ms and discard_frames must not be negative")
    output, sidecar = staged_paths(ctx.config.staging_dir, path)

    started = clock.now_ns()
    position = await confirm_stationary(ctx)
    confirmed = clock.now_ns()
    # Nothing can have moved if no axis is homed, so there is nothing to settle.
    completed = ctx.motion.last_completion_ns if position is not None else None
    settle_end = confirmed if completed is None else max(confirmed, completed + settle_ms * 1_000_000)
    frame = await ctx.camera.capture_raw(settle_end, discard)
    if frame.exposure_start_ns < settle_end:
        raise CommandError(errors.CAMERA_ERROR, "frame was exposed before settling finished")
    captured = clock.now_ns()

    digest = await asyncio.to_thread(_sha256, frame.data)
    timing = {
        "t_motion_complete": _stamp(completed),
        "t_settle_end": _stamp(settle_end),
        "t_exposure_start": _stamp(frame.exposure_start_ns),
        "settle_ms": settle_ms if completed is not None else None,
    }
    commanded = dict(ctx.motion.planned) if position is not None and ctx.motion.planned else None
    record = still_record(ctx, output, frame, digest, commanded, position, timing)
    text = json.dumps(record, indent=2, default=repr) + "\n"
    try:
        await asyncio.to_thread(publish, [(output, frame.data), (sidecar, text.encode("utf-8"))])
    except FileExistsError as error:
        raise CommandError(errors.FILE_EXISTS,
                           f"capture destination already exists: {error.filename2 or error}") from error
    except OSError as error:
        raise CommandError(errors.CAMERA_ERROR, f"cannot write the tile: {error}") from error
    saved = clock.now_ns()

    log.info(
        "still.full id=%s path=%s bytes=%d motion_complete=%s settle_end=%d exposure_start=%d "
        "(+%.1f ms after settle) discarded=%s capture=%.1f ms write=%.1f ms",
        ctx.request_id, output, record["bytes"], completed, settle_end, frame.exposure_start_ns,
        (frame.exposure_start_ns - settle_end) / 1e6, frame.frames_discarded,
        (captured - confirmed) / 1e6, (saved - captured) / 1e6,
    )
    return {
        "path": str(output),
        "sidecar": str(sidecar),
        "bytes": record["bytes"],
        "sha256": digest,
        "format": frame.format,
        "position": position,
        "exposure_us": record["exposure"]["exposure_us"],
        "gain": record["exposure"]["analogue_gain"],
        "frames_discarded": frame.frames_discarded,
        "timestamp_source": frame.timestamp_source,
        "t_start": clock.wall_from_ns(started),
        "t_saved": clock.wall_from_ns(saved),
        "timing": {
            "t_motion_complete": clock.wall_from_ns(completed) if completed is not None else None,
            "t_settle_end": clock.wall_from_ns(settle_end),
            "t_exposure_start": clock.wall_from_ns(frame.exposure_start_ns),
            "settle_ms": timing["settle_ms"],
            "stationary_check_ms": (confirmed - started) / 1e6,
            "capture_ms": (captured - confirmed) / 1e6,
            "write_ms": (saved - captured) / 1e6,
            "total_ms": (saved - started) / 1e6,
        },
    }
