"""Composite autofocus step: move Z, confirm, settle, capture a fresh ROI."""

import logging

from ... import clock, errors
from ...errors import CommandError
from ..registry import Enum, Opt, Roi, command
from ..socket_server import Reply
from .camera import FORMAT, frame_result


log = logging.getLogger("mfdig.focus")


@command(
    "focus.step",
    params={
        "z": float,
        "settle_ms": Opt(int),
        "discard_frames": Opt(int),
        "roi": Opt(Roi),
        "format": Opt(FORMAT, "y8"),
        "approach": Opt(Enum("from_below", "direct"), "from_below"),
    },
    requires=["relay_on", "controller_ready", "not_faulted", "no_job"],
    lock=("motion", "camera"),
)
async def step(ctx, z, settle_ms=None, discard_frames=None, roi=None, format="y8", approach="from_below"):
    """Move Z, wait for completion, settle, discard frames, return an ROI still.

    The reply comes only after the whole sequence. The frame's exposure began
    after the confirmed completion plus settle_ms; the timing block reports
    both. With approach=from_below the last Z travel is upward
    (focus.backlash_mm from config).
    """
    focus = ctx.config.focus
    settle_ms = focus.settle_ms if settle_ms is None else settle_ms
    discard = focus.discard_frames if discard_frames is None else discard_frames
    if settle_ms < 0 or discard < 0:
        raise CommandError(errors.INVALID_PARAMS, "settle_ms and discard_frames must not be negative")
    if "z" not in ctx.motion.homed:
        raise CommandError(errors.NOT_HOMED, "home Z before focus.step")

    started = clock.now_ns()
    backlash = focus.backlash_mm if approach == "from_below" else None
    position, completed = await ctx.motion.move({"z": z}, approach_below_mm=backlash)
    settled = completed + settle_ms * 1_000_000
    roi, frame = await ctx.camera.capture_roi(roi, format, settled, discard)
    if frame.exposure_start_ns < settled:
        raise CommandError(errors.CAMERA_ERROR, "frame was exposed before settling finished")
    finished = clock.now_ns()

    result = frame_result(roi, frame, position)
    result["z"] = z
    result["z_reported"] = position["z"]
    result["timing"] = {
        "t_motion_complete": clock.wall_from_ns(completed),
        "t_settle_end": clock.wall_from_ns(settled),
        "t_exposure_start": clock.wall_from_ns(frame.exposure_start_ns),
        "settle_ms": settle_ms,
        "move_ms": (completed - started) / 1e6,
        "capture_after_settle_ms": (finished - settled) / 1e6,
        "total_ms": (finished - started) / 1e6,
    }
    log.info(
        "focus.step id=%s z=%.4f move=%.1f ms motion_complete=%d settle_end=%d exposure_start=%d "
        "(+%.1f ms after settle) discarded=%s capture_after_settle=%.1f ms",
        ctx.request_id, position["z"], (completed - started) / 1e6, completed, settled,
        frame.exposure_start_ns, (frame.exposure_start_ns - settled) / 1e6, frame.frames_discarded,
        (finished - settled) / 1e6,
    )
    return Reply(result, frame.data)
