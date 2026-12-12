"""Scan jobs and datasets (DN-MFDIG-16 6, 8, 10, 11).

A job needs the supervisor and job sections in the node config. While it is
preparing, capturing or paused it owns motion, the camera and the light:
commands that would move, capture or switch the light reply JOB_ACTIVE.
"""

import asyncio

from ... import errors
from ...camera import raw
from ...errors import CommandError
from ...job import validate
from ...job.runner import STAGED, JobRunner
from ..registry import Json, Opt, command


def _node_jobs(ctx):
    if ctx.node.staging is None or ctx.node.supervisor is None:
        raise CommandError(errors.JOB_REJECTED, "this node has no job and supervisor sections in its config",
                           reason="not_configured")
    return ctx.node


@command("job.submit", params={"job": Json})
async def submit(ctx, job):
    """Validate a job (mfdig.job/1) and start it; returns its dataset_id.

    job is the job file's text as a JSON string, stored byte-for-byte as
    job.json, or the object itself, stored as compact JSON. Refusals are
    JOB_REJECTED with details.reason: json, schema, missing_field, node_id,
    invalid, out_of_limits, focus_window, focus_grid, pwm, job_running,
    job_staged, staging_space, faulted, relay. Nothing moves before every
    check passes. If the relay is off, the node switches it on; it homes
    when not homed. The job then runs in the background: watch job events
    or job.status.
    """
    node = _node_jobs(ctx)
    job, text = validate.parse(job)
    validate.check(job, ctx.config)
    # Under the power lock: no relay.on, relay.off or other job.submit is
    # half done while this one checks the node and starts the job.
    async with node.locks["power"]:
        if node.job_active:
            validate.reject("job_running", f"job {node.job.job['job_id']} is {node.job.state}")
        staged = node.staging.find_job(job["job_id"])
        if staged is not None:
            validate.reject("job_staged", f"dataset {staged[1]} in {staged[0]}/ already holds job "
                            f"{job['job_id']}", dataset_id=staged[1])
        payload = raw.payload_bytes(ctx.config.camera, job["camera"]["payload"])
        needed = int(1.2 * len(job["tiles"]) * payload)
        free = node.staging.free_bytes()
        if free < needed:
            validate.reject("staging_space", f"staging has {free} bytes free; this job needs 1.2 x "
                            f"{len(job['tiles'])} tiles x {payload} bytes = {needed}",
                            free_bytes=free, needed_bytes=needed)
        if node.motion.fault:
            validate.reject("faulted", "a controller fault is latched; home or cycle the relay",
                            fault=node.motion.fault)
        if not (node.relay.energized and node.motion.connected):
            try:
                await node.relay_on()
            except CommandError as error:
                validate.reject("relay", f"the relay is off and could not be switched on: {error.message}",
                                error_code=error.code)
        if node.motion.fault:
            validate.reject("faulted", "a controller fault is latched", fault=node.motion.fault)
        node.job = JobRunner.start(node, job, text)
    return {"job_id": job["job_id"], "dataset_id": node.job.dataset.id, "state": node.job.state}


def _job(ctx):
    if ctx.node.job is None:
        raise CommandError(errors.JOB_STATE, "no job has been submitted since the agent started")
    return ctx.node.job


@command("job.status", control=False)
async def status(ctx):
    """State, tile progress, elapsed time, fault, pause reason, focus mode
    used and the last warm-up of the current or last job; job is null when
    none was submitted since the agent started."""
    return {"job": None if ctx.node.job is None else ctx.node.job.status()}


@command("job.pause")
async def pause(ctx):
    """Finish the current tile (or focus step), light off, hold position with
    the motors energized. Replies once paused."""
    return await _job(ctx).pause()


@command("job.resume")
async def resume(ctx):
    """Only from paused: the completion barrier and a position check, light
    on, light_warmup_ms, then the next uncaptured tile. If TH0 is outside
    settle_band_c, the warm-up first, and the focus plan again if that times
    out. A job paused while preparing warms up and makes its focus plan
    again."""
    return await _job(ctx).resume()


@command("job.abort", params={"reason": Opt(str, "operator abort")})
async def abort(ctx, reason="operator abort"):
    """Stop after the move in flight, light off; the dataset moves to
    incomplete/. Replies once the job has failed."""
    return await _job(ctx).abort(reason)


@command("dataset.list", control=False)
async def dataset_list(ctx):
    """Datasets in ready/ and incomplete/ with their state, size and, for
    ready/, the SHA-256 of SHA256SUMS that dataset.ack quotes."""
    node = _node_jobs(ctx)
    return {"datasets": await asyncio.to_thread(node.staging.list)}


@command("dataset.ack", params={"dataset_id": str, "sums_sha256": str})
async def dataset_ack(ctx, dataset_id, sums_sha256):
    """After the server has pulled and verified a ready/ dataset (DN-MFDIG-16
    8): the node checks sums_sha256 against its own SHA256SUMS, logs the ack
    in acks.jsonl and deletes the dataset. A mismatch (ACK_MISMATCH) deletes
    nothing; incomplete/ datasets are never acknowledged (DATASET_NOT_READY).
    The delete runs off the event loop: a job may be capturing meanwhile."""
    node = _node_jobs(ctx)
    entry = await asyncio.to_thread(node.staging.ack, dataset_id, sums_sha256)
    if node.job is not None and node.job.dataset.id == dataset_id and node.job.state == STAGED:
        node.job.acknowledged()
    return entry
