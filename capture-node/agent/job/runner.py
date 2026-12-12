"""One job on the node, from preparing to staged or failed (DN-MFDIG-16 6.4,
7, 10, 11, 12).

preparing   home if needed, else confirm the position; stepper idle timeout
            off (M84 S0, JO-16); light on; warm-up until TH0 holds the
            setpoint (or warmup_max_s); the focus plan.
capturing   each tile not yet captured: move (final Z from below), the
            completion barrier and a fresh position check, settle once,
            expose, write the payload, then its record.
paused      light off at once (not behind the step in flight, JO-19), then
            position held with the motors energized. job.resume confirms
            the position again, switches the light on and continues;
            nothing resumes by itself. A pause in preparing repeats the
            warm-up and the focus plan.
staged      light off, idle timeout restored, SHA256SUMS, then the rename
            to ready/.
failed      light off if the link allows, idle timeout restored, the
            dataset moved to incomplete/ with its fault.

While a job is active it owns motion, the camera and the light: commands
that would move, capture or switch the light are refused with JOB_ACTIVE.
A pause, an abort, a fault, the time budget and server link loss take
effect between steps, so the move in flight finishes and position stays
trusted (11). The light goes off at once on link loss (the supervisor), and
an exposure the light went off during is retaken after resume. Every node
event while the job runs goes to telemetry.jsonl.
"""

import asyncio
from contextlib import asynccontextmanager
import errno
import hashlib
import logging
import os
from pathlib import Path

import numpy as np

from .. import __version__, clock, errors
from ..camera import raw
from ..errors import CommandError
from ..motion.controller import AXES
from . import focus as focus_math
from .focus import FocusError, Grid
from ..staging.datasets import Dataset, dataset_id_for, utc_now


log = logging.getLogger("mfdig.job")

PREPARING, CAPTURING, PAUSED = "preparing", "capturing", "paused"
FAILED, STAGED, ACKNOWLEDGED = "failed", "staged", "acknowledged"
ACTIVE = (PREPARING, CAPTURING, PAUSED)
EXTENSIONS = {"raw": ".raw", "y8": ".y8"}
INTERRUPT_WAIT_S = 10.0


class _Resumed(Exception):
    """A pause ended: the step it interrupted starts again."""


def _config_sha256(source):
    try:
        return hashlib.sha256(Path(source).read_bytes()).hexdigest()
    except OSError:
        return None


class JobRunner:
    def __init__(self, node, job, dataset):
        self.node = node
        self.config = node.config
        self.motion = node.motion
        self.supervisor = node.supervisor
        self.job = job
        self.focus = job["focus"]
        self.tiles = job["tiles"]
        self.dataset = dataset
        self.state = PREPARING
        self.done = {}              # tile_id -> seq, the tiles recorded
        self.tile_z = {}            # tile_id -> {"z", "source"} from the focus plan
        self.focus_used = None
        self.fault = None
        self.pause_reason = None
        self.sums_sha256 = None
        self.max_pause_s = min(float(job["limits"]["max_pause_s"]), self.config.job.max_pause_s)
        self.max_duration_s = float(job["limits"]["max_duration_s"])
        self._fault = None          # (code, message, details): ends the job at the next step
        self._pause_request = None
        self._resume = None         # job.resume's future
        self._paused = asyncio.Event()
        self._signal = asyncio.Event()
        self._lit = False
        self._darkening = None      # the supervisor's light-off task after job.pause
        self._light_on_ns = None
        self._focus_ready = False
        self._rewarm = False        # resumed from capturing: check TH0 before the next tile
        self._replan = False        # that warm-up timed out: the focus plan again
        self._stepper_off = False
        self._ending = False
        self._pending_io = None
        self._task = None
        self._budget = None
        self._started = asyncio.get_running_loop().time()

    # ------------------------------------------------------------- creation

    @classmethod
    def start(cls, node, job, text):
        """Make the dataset in active/ and start the job (after validation)."""
        dataset_id = dataset_id_for(job["job_id"])
        camera = node.camera.status()
        config = node.config
        record = {
            "schema": "mfdig.dataset/1",
            "dataset_id": dataset_id,
            "job_id": job["job_id"],
            "node_id": config.node_id,
            "state": PREPARING,
            "started_utc": utc_now(),
            "ended_utc": None,
            "agent": {"version": __version__, "git_commit": os.environ.get("MFDIG_GIT_COMMIT"),
                      "image_digest": os.environ.get("MFDIG_IMAGE_DIGEST")},
            "node_config": {"source": config.source, "sha256": _config_sha256(config.source)},
            "controller_firmware": node.motion.firmware,
            "camera": {"backend": camera["backend"], "mode": camera["mode"], "sensor_size": camera["sensor_size"],
                       "buffer_count": camera["buffer_count"], "payload": job["camera"]["payload"],
                       "controls": {key: job["camera"][key] for key in ("exposure_us", "analogue_gain",
                                                                         "colour_gains")}},
            "calibration": {name: {"value": entry.value, "source": entry.source, "flag": entry.flag}
                            for name, entry in config.calibration.items()},
            "settings": {"settle_ms": config.focus.settle_ms, "discard_frames": config.focus.discard_frames,
                         "backlash_mm": config.focus.backlash_mm,
                         "position_tolerance_mm": config.controller.position_tolerance_mm,
                         "light_warmup_ms": config.job.light_warmup_ms,
                         "focus_tolerance_mm": config.job.focus_tolerance_mm,
                         "stepper_timeout_s": config.controller.stepper_timeout_s},
            "light": {"level": job["light"]["level"], "switched_on_utc": []},
            "tiles": {"total": len(job["tiles"]), "captured": 0},
            "focus": {"mode": job["focus"]["mode"], "used": None, "fallback": None,
                      "tolerance_mm": config.job.focus_tolerance_mm},
            "warmups": [],
            "pauses": [],
            "fault": None,
        }
        dataset = Dataset.create(node.staging, dataset_id, text, record)
        runner = cls(node, job, dataset)
        node.add_listener(runner._on_event)
        node.start_telemetry(dataset.telemetry_path)
        loop = asyncio.get_running_loop()
        runner._budget = loop.call_later(runner.max_duration_s, runner._over_budget)
        runner._task = asyncio.create_task(runner._run(), name=f"job-{job['job_id']}")
        log.info("job %s started: dataset %s, %d tiles, focus %s", job["job_id"], dataset_id, len(runner.tiles),
                 runner.focus["mode"])
        runner._emit()
        return runner

    # ---------------------------------------------------------------- state

    @property
    def active(self):
        return self.state in ACTIVE

    def status(self):
        return {
            "job_id": self.job["job_id"],
            "dataset_id": self.dataset.id,
            "state": self.state,
            "where": self.dataset.where,
            "tiles": {"total": len(self.tiles), "captured": len(self.done)},
            "elapsed_s": round(asyncio.get_running_loop().time() - self._started, 1),
            "fault": self.fault,
            "pause_reason": self.pause_reason,
            "focus": {"mode": self.focus["mode"], "used": self.focus_used},
            "warmup": self.dataset.record["warmups"][-1] if self.dataset.record["warmups"] else None,
            "sums_sha256": self.sums_sha256,
        }

    def _emit(self, **extra):
        self.node.emit("job", {"job_id": self.job["job_id"], "dataset_id": self.dataset.id, "state": self.state,
                               "tiles_captured": len(self.done), "tiles_total": len(self.tiles), **extra})

    def _set_state(self, state, **extra):
        if state != self.state:
            self.state = state
            self.dataset.record["state"] = state
            log.info("job %s: %s", self.job["job_id"], state)
            self._emit(**extra)

    def acknowledged(self):
        self._set_state(ACKNOWLEDGED)

    # ------------------------------------------------------------ requests

    def _set_fault(self, code, message, **details):
        if self._fault is None and not self._ending:
            self._fault = (code, message, details)
            self._signal.set()

    def _on_event(self, name, data):
        if name == "alarm":
            self._set_fault(data.get("code") or errors.FAULTED, data.get("message") or "controller fault")
        elif name == "power" and not data.get("on", True):
            self._set_fault(data.get("code") or errors.DISCONNECTED,
                            data.get("message") or f"the relay dropped ({data.get('cause')})", cause=data.get("cause"))

    def _over_budget(self):
        self._set_fault(errors.TIME_BUDGET, f"the job ran past limits.max_duration_s ({self.max_duration_s:g} s)")

    def link_lost(self, reason):
        """The server link was lost (DN-MFDIG-16 5, 9.5): pause after the step
        in flight. The supervisor has turned the light off already."""
        if self.state in (PREPARING, CAPTURING) and self._pause_request is None and not self._ending:
            self._pause_request = f"server link lost: {reason}"
            self._signal.set()

    async def pause(self):
        """job.pause: finish the current tile, then pause."""
        if self.state not in (PREPARING, CAPTURING):
            raise CommandError(errors.JOB_STATE, f"the job is {self.state}; only a running job pauses")
        self._pause_request = self._pause_request or "job.pause"
        self._signal.set()
        if self._lit:
            # Off now, even behind a stuck line; an exposure it cuts is taken again.
            self._lit = False
            self.supervisor.hold_light(False)
            self._darkening = self.supervisor.light_off("job paused: job.pause")
        await self._until(self._paused.wait())
        return self.status()

    async def resume(self):
        """job.resume: only from paused, never by itself (11)."""
        if self.state != PAUSED or self._resume is not None:
            raise CommandError(errors.JOB_STATE, f"the job is {self.state}; job.resume needs a paused job")
        self._resume = asyncio.get_running_loop().create_future()
        self._signal.set()
        try:
            return await self._resume
        finally:
            self._resume = None

    async def abort(self, reason):
        """job.abort: stop after the move in flight, light off, incomplete/."""
        if not self.active:
            raise CommandError(errors.JOB_STATE, f"the job is {self.state}; there is nothing to abort")
        self._set_fault(errors.ABORTED, f"job.abort: {reason}")
        await asyncio.wait([self._task])
        return self.status()

    async def interrupt(self, reason):
        """The agent is stopping: fail the job as interrupted (12)."""
        if not self.active:
            return
        self._set_fault(errors.INTERRUPTED, reason)
        done, _ = await asyncio.wait([self._task], timeout=INTERRUPT_WAIT_S)
        if not done:
            self._task.cancel()
            await asyncio.wait([self._task])

    async def _until(self, awaitable):
        """Wait for awaitable or the end of the job, whichever is first."""
        waiter = asyncio.ensure_future(awaitable)
        try:
            await asyncio.wait([waiter, self._task], return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()

    # ------------------------------------------------------------- the run

    async def _run(self):
        try:
            await self._prepare()
            while not self._focus_ready:
                try:
                    await self._warm_up_and_focus()
                except _Resumed:
                    continue
            while len(self.done) < len(self.tiles):
                try:
                    await self._capture_remaining()
                except _Resumed:
                    continue
            await self._finish()
        except CommandError as error:
            # The first cause wins: a relay drop, say, fails the move in flight
            # with DISCONNECTED after the fault that dropped it.
            await self._end_failed(*(self._fault or (error.code, error.message, error.details)))
        except FocusError as error:
            await self._end_failed(errors.FOCUS_FAILED, str(error))
        except OSError as error:
            await self._end_failed(errors.STAGING_ERROR, f"cannot write the dataset: {error}",
                                   {"errno": error.errno, "disk_full": error.errno == errno.ENOSPC})
        except asyncio.CancelledError:
            await self._end_failed(*(self._fault or (errors.INTERRUPTED, "the job task was cancelled"))[:2])
        except Exception as error:   # a bug: keep the dataset for diagnosis
            log.exception("job %s failed", self.job["job_id"])
            await self._end_failed(errors.INTERNAL, f"{type(error).__name__}: {error}")

    @asynccontextmanager
    async def _locks(self):
        async with self.node.locks["motion"], self.node.locks["camera"]:
            yield

    async def _io(self, function, *args):
        """Run file I/O in a thread; an end of the job waits for it to finish."""
        self._pending_io = asyncio.ensure_future(asyncio.to_thread(function, *args))
        return await asyncio.shield(self._pending_io)

    async def _wait(self, seconds):
        self._signal.clear()
        try:
            await asyncio.wait_for(self._signal.wait(), max(seconds, 0))
        except TimeoutError:
            pass

    async def _prepare(self):
        self.dataset.record["controller_firmware"] = self.motion.firmware
        camera = self.job["camera"]
        await self.node.camera.use_controls(camera["exposure_us"], camera["analogue_gain"], camera["colour_gains"])
        async with self._locks():
            if set(AXES) - self.motion.homed:
                await self.motion.home(travel=False)
            else:
                await self.motion.position()        # the completion barrier and a fresh position check
            # Holding current through a pause (11, JO-16); restored at the end.
            await self.motion.set_stepper_idle_timeout(0)
            self._stepper_off = True

    async def _warm_up_and_focus(self):
        self._set_state(PREPARING)
        await self._checkpoint()        # a pause or link loss while homing: not even a brief light-on
        await self._light_on()
        await self._warm_up()
        await self._plan_focus()
        self._focus_ready = True

    # ---------------------------------------------------------- checkpoints

    async def _checkpoint(self):
        """Between steps: end the job on a fault, pause on a request."""
        if self._fault is not None:
            code, message, details = self._fault
            raise CommandError(code, message, **details)
        core = self.supervisor.core
        if self._lit and not core.light and self._pause_request is None:
            raise CommandError(core.light_off_code or errors.FAULTED,
                               f"the supervisor turned the light off: {core.light_off_reason}")
        if self._pause_request is not None:
            await self._pause()
            raise _Resumed()

    async def _after_exposure(self):
        """An exposure the light went off during is not kept: pause (and take
        it again after resume) or fail, as the checkpoint decides."""
        if not (self._lit and self.supervisor.core.light):
            await self._checkpoint()
            raise CommandError(errors.FAULTED, "the light went off during an exposure")

    async def _pause(self):
        reason, self._pause_request = self._pause_request, None
        resume_to = self.state
        self.pause_reason = reason
        entry = {"started_utc": utc_now(), "reason": reason, "from": resume_to}
        self.dataset.record["pauses"].append(entry)
        self._set_state(PAUSED, reason=reason)
        await self._io(self.dataset.write_record)
        if self._darkening is not None:
            await asyncio.wait([self._darkening])      # its failure drops the relay: a fault, below
            self._darkening = None
        await self._light_off(f"job paused: {reason}")
        self._paused.set()
        loop = asyncio.get_running_loop()
        paused_at = loop.time()
        try:
            while self._resume is None:
                if self._fault is not None:
                    code, message, details = self._fault
                    raise CommandError(code, message, **details)
                remaining = paused_at + self.max_pause_s - loop.time()
                if remaining <= 0:
                    entry.update(ended_utc=utc_now(), outcome="max_pause_s")
                    raise CommandError(errors.PAUSE_TIMEOUT, f"paused for more than {self.max_pause_s:g} s "
                                       "(limits.max_pause_s, job.max_pause_s)", reason=reason)
                await self._wait(remaining)
            resume = self._resume
            try:
                async with self._locks():
                    position = await self.motion.position()     # barrier and position check
                entry.update(ended_utc=utc_now(), outcome="resumed", position=position,
                             duration_s=round(loop.time() - paused_at, 1))
                self.pause_reason = None
                if resume_to == CAPTURING:
                    await self._light_on()
                    self._rewarm = True
                self._set_state(resume_to)
                await self._io(self.dataset.write_record)
            except CommandError as error:
                resume.set_exception(error)
                raise
            resume.set_result(self.status())
        finally:
            self._paused.clear()

    # ------------------------------------------------------------- the light

    async def _light_on(self):
        async with self.node.locks["motion"]:
            await self.supervisor.light_on(level=self.job["light"]["level"])
        self.supervisor.hold_light(True)
        self._lit = True
        self._light_on_ns = clock.now_ns()
        self.dataset.record["light"]["switched_on_utc"].append(utc_now())

    async def _light_off(self, reason):
        self._lit = False
        self.supervisor.hold_light(False)
        if self.motion.connected and self.node.relay.energized and self.supervisor.core.light:
            await self.node.light_off(reason=reason)

    def _not_before(self, settle_end):
        """The earliest exposure start: the settle end, and light_warmup_ms after
        the light came on (9.4)."""
        warm = (self._light_on_ns or 0) + self.config.job.light_warmup_ms * 1_000_000
        return max(settle_end, warm)

    # -------------------------------------------------------------- warm-up

    def _th0_in_band(self):
        core, job = self.supervisor.core, self.config.job
        th0 = core.th0 if core.th0_fresh(self.supervisor.now()) else None
        return th0 is not None and abs(th0 - self.config.supervisor.blower.setpoint_c) <= job.settle_band_c

    async def _warm_up(self, trigger="start"):
        """Wait until TH0 has stayed within settle_band_c of the setpoint for
        settle_s, or warmup_max_s (6.4, JO-05). Returns whether it settled."""
        job, setpoint = self.config.job, self.config.supervisor.blower.setpoint_c
        core, loop = self.supervisor.core, asyncio.get_running_loop()
        started, started_utc, within, th0 = loop.time(), utc_now(), None, None
        while True:
            await self._checkpoint()
            now = loop.time()
            th0 = core.th0 if core.th0_fresh(self.supervisor.now()) else None
            if th0 is not None and abs(th0 - setpoint) <= job.settle_band_c:
                within = now if within is None else within
            else:
                within = None
            settled = within is not None and now - within >= job.settle_s
            if settled or now - started >= job.warmup_max_s:
                break
            await self._wait(self.config.supervisor.tick_s)
        record = {"trigger": trigger, "started_utc": started_utc, "ended_utc": utc_now(),
                  "duration_s": round(now - started, 1),
                  "settled": settled, "timed_out": not settled, "th0": th0, "setpoint_c": setpoint,
                  "settle_band_c": job.settle_band_c, "settle_s": job.settle_s, "warmup_max_s": job.warmup_max_s}
        self.dataset.record["warmups"].append(record)
        await self._io(self.dataset.write_record)
        log.info("job %s: warm-up (%s) %s after %.0f s, TH0 %s C", self.job["job_id"], trigger,
                 "settled" if settled else "timed out", now - started, th0)
        return settled

    # ---------------------------------------------------------------- focus

    def _thermal(self):
        core = self.supervisor.core
        age = None if core.th0_at is None else round(self.supervisor.now() - core.th0_at, 2)
        return {"th0": core.th0, "age_s": age, "blower_level": core.blower.level}

    async def _focus_step(self, z):
        await self._checkpoint()
        focus = self.config.focus
        async with self._locks():
            _, completed = await self.motion.move({"z": z}, approach_below_mm=focus.backlash_mm)
            settled = completed + focus.settle_ms * 1_000_000
            _, frame = await self.node.camera.capture_roi(self.focus.get("roi"), "y8", self._not_before(settled),
                                                          focus.discard_frames)
        if frame.exposure_start_ns < settled:
            raise CommandError(errors.CAMERA_ERROR, "a focus frame was exposed before settling finished")
        await self._after_exposure()
        return focus_math.score(np.frombuffer(frame.data, dtype=np.uint8).reshape(frame.height, frame.width))

    async def _sweep_at(self, x, y, **where):
        """Move XY, then the two-stage sweep; the record goes to focus.jsonl."""
        async with self._locks():
            await self.motion.move({"x": x, "y": y})
        context = {"kind": "sweep", "x": x, "y": y, **where, "utc": utc_now(), "thermal": self._thermal()}
        try:
            record = await focus_math.sweep(self._focus_step, self.focus)
        except FocusError as error:
            await self._io(self.dataset.append, "focus.jsonl", {**context, **(error.record or {}), "error": str(error)})
            raise
        record = {**context, **record}
        await self._io(self.dataset.append, "focus.jsonl", record)
        return record

    async def _plan_focus(self):
        """Every tile's Z, or per_tile (6.4, JO-04)."""
        mode, focus = self.focus["mode"], self.focus
        tolerance = self.config.job.focus_tolerance_mm
        summary = self.dataset.record["focus"]
        summary["fallback"] = None          # a plan made again replaces the last one
        used, plan = mode, {"kind": "plan", "mode": mode, "utc": utc_now()}
        if mode == "fixed":
            self.tile_z = {tile["tile_id"]: {"z": focus["z_start"], "source": "fixed"} for tile in self.tiles}
            plan["z"] = focus["z_start"]
        elif mode in ("map", "plane"):
            points = [(float(x), float(y)) for x, y in focus["points_xy"]]
            peaks = {}
            for x, y in points:
                peaks[(x, y)] = (await self._sweep_at(x, y, node=[x, y]))["peak_z"]
            if mode == "map":
                grid = Grid.from_points(points)
                checks = grid.leave_one_out(peaks)
                worst = max((abs(check["difference_mm"]) for check in checks), default=0.0)
                plan["leave_one_out"] = checks

                def z_at(x, y):
                    return grid.interpolate(peaks, x, y)
            else:
                (a, b, c), residuals = focus_math.fit_plane(points, [peaks[point] for point in points])
                worst = max(abs(residual) for residual in residuals)
                plan.update(plane={"a": a, "b": b, "c": c}, residuals_mm=residuals)

                def z_at(x, y):
                    return a * x + b * y + c
            plan.update(nodes=[[x, y, peaks[(x, y)]] for x, y in points], worst_mm=round(worst, 5),
                        tolerance_mm=tolerance, accepted=worst <= tolerance)
            if worst <= tolerance:
                self.tile_z = {tile["tile_id"]: {"z": round(z_at(tile["x"], tile["y"]), 4), "source": mode}
                               for tile in self.tiles}
            else:
                used = "per_tile"
                summary["fallback"] = {"from": mode, "worst_mm": round(worst, 5), "tolerance_mm": tolerance,
                                       "reason": f"the {mode} misses a node by {worst * 1000:.0f} um, over the "
                                                 f"{tolerance * 1000:.0f} um tolerance: a sweep at every tile"}
        plan["used"] = used
        await self._io(self.dataset.append, "focus.jsonl", plan)
        self.focus_used = summary["used"] = used
        await self._io(self.dataset.write_record)
        log.info("job %s: focus %s%s", self.job["job_id"], used,
                 f" (fallback from {mode})" if used != mode else "")

    # -------------------------------------------------------------- capture

    async def _capture_remaining(self):
        self._set_state(CAPTURING)
        await self._after_a_pause()
        for seq, tile in enumerate(self.tiles):
            if tile["tile_id"] in self.done:
                continue
            await self._checkpoint()
            await self._capture_tile(seq, tile)

    async def _after_a_pause(self):
        """After a pause the bed may have cooled, and tiles taken off
        temperature would miss the focus plan (6.4): if TH0 is outside
        settle_band_c of the setpoint, the warm-up rule again; if that times
        out, the focus plan again. A pause during either repeats the check."""
        if self._rewarm:
            if not self._th0_in_band() and not await self._warm_up("resume"):
                self._replan = True
            self._rewarm = False
        if self._replan:
            await self._plan_focus()
            self._replan = False

    async def _capture_tile(self, seq, tile):
        tile_id, payload = tile["tile_id"], self.job["camera"]["payload"]
        if self.focus_used == "per_tile":
            sweep = await self._sweep_at(tile["x"], tile["y"], tile_id=tile_id)
            focus = {"z": sweep["peak_z"], "source": "sweep", "peak_score": sweep["peak_score"]}
        else:
            focus = self.tile_z[tile_id]
        settings = self.config.focus
        commanded = {"x": float(tile["x"]), "y": float(tile["y"]), "z": float(focus["z"])}
        async with self._locks():
            confirmed, completed = await self.motion.move(commanded, approach_below_mm=settings.backlash_mm)
            settle_end = completed + settings.settle_ms * 1_000_000
            not_before = self._not_before(settle_end)
            if payload == "raw":
                frame = await self.node.camera.capture_raw(not_before, settings.discard_frames)
            else:
                width, height = self.node.camera.config.sensor_size
                _, frame = await self.node.camera.capture_roi([0, 0, width, height], "y8", not_before,
                                                              settings.discard_frames)
        if frame.exposure_start_ns < settle_end:
            raise CommandError(errors.CAMERA_ERROR, f"tile {tile_id} was exposed before settling finished")
        await self._after_exposure()
        written = await self._io(self.dataset.write_tile, tile_id, EXTENSIONS[payload], frame.data)
        record = {
            "schema": "mfdig.tile/1",
            "tile_id": tile_id,
            "seq": seq,
            **{key: tile[key] for key in ("row", "col") if key in tile},
            **written,
            "format": frame.format if payload == "raw" else
            {"kind": "y8", "width": frame.width, "height": frame.height, "stride": frame.width},
            "commanded": commanded,
            "confirmed": confirmed,
            "timing": {"t_motion_complete": clock.stamp(completed), "t_settle_end": clock.stamp(settle_end),
                       "t_exposure_start": clock.stamp(frame.exposure_start_ns),
                       "settle_ms": settings.settle_ms},
            "exposure": raw.exposure_record(self.node.camera.config, frame) if payload == "raw" else
            {"exposure_us": frame.exposure_us, "analogue_gain": frame.gain,
             "frames_discarded": frame.frames_discarded, "timestamp_source": frame.timestamp_source},
            "light": {"level": self.job["light"]["level"], "on_since": clock.stamp(self._light_on_ns)},
            "thermal": self._thermal(),
            "focus": focus,
            "metadata": getattr(frame, "metadata", {}),
        }
        await self._io(self.dataset.append, "tiles.jsonl", record)
        self.done[tile_id] = seq
        self._emit(tile={"tile_id": tile_id, "seq": seq, "z": commanded["z"], "source": focus["source"]})

    # ------------------------------------------------------------------ end

    def _end(self):
        self._ending = True
        if self._budget is not None:
            self._budget.cancel()

    async def _restore_steppers(self):
        if self._stepper_off and self.motion.connected:
            try:
                await self.motion.set_stepper_idle_timeout(self.config.controller.stepper_timeout_s)
            except CommandError as error:
                log.warning("stepper idle timeout not restored: %s: %s", error.code, error.message)
        self._stepper_off = False

    async def _finish(self):
        self._end()
        await self._light_off("job end")
        await self._restore_steppers()
        await self.node.camera.use_controls()
        self.dataset.record.update(state=STAGED, ended_utc=utc_now())
        self.dataset.record["tiles"]["captured"] = len(self.done)
        self.node.stop_telemetry()
        self.node.remove_listener(self._on_event)
        self.sums_sha256 = await self._io(self.dataset.finish)
        self._set_state(STAGED, sums_sha256=self.sums_sha256)

    async def _end_failed(self, code, message, details=None):
        """Light off if the link allows, the idle timeout restored, and the
        dataset to incomplete/ with its fault. Never raises."""
        self._end()
        if self._pending_io is not None and not self._pending_io.done():
            await asyncio.wait([self._pending_io])
        self.fault = {"code": code, "message": message, **(details or {})}
        log.error("job %s failed: %s: %s", self.job["job_id"], code, message)
        if self._resume is not None and not self._resume.done():
            self._resume.set_exception(CommandError(code, message))
        self._paused.set()
        try:
            await self._light_off(f"job failed: {code}")
        except CommandError as error:
            log.warning("light off after the failure: %s: %s", error.code, error.message)
        await self._restore_steppers()
        try:
            await self.node.camera.use_controls()
        except CommandError as error:
            log.warning("camera controls not restored: %s", error.message)
        self.node.stop_telemetry()
        self.node.remove_listener(self._on_event)
        self.dataset.record.update(state=FAILED, ended_utc=utc_now(), fault=self.fault)
        self.dataset.record["tiles"]["captured"] = len(self.done)
        try:
            await asyncio.to_thread(self.dataset.fail)
        except OSError as error:
            log.error("dataset %s not moved to incomplete/: %s", self.dataset.id, error)
        self._set_state(FAILED, fault=self.fault)
