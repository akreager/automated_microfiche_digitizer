"""Scan jobs through the command socket, the fake Marlin and the fake camera
(DN-MFDIG-16 6 to 12; TP-MFDIG-05 Phase A, the job outcomes).

Timers run at 1/10 of HW1's as in test_supervisor, the fake moves at ten
times the commanded feed, and sweeps are shorter than HW1's (5 coarse and
9 fine steps) with the same logic. TH0 sits at the setpoint unless a test
scripts it, so the warm-up ends after job.settle_s. The session holder
polls job.status while it waits, which keeps the server link up, as the
server's system.ping does.
"""

import asyncio
import copy
from datetime import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import yaml

import support
from agent import errors
from agent.errors import CommandError
from agent.job.focus import Grid
from agent.job.runner import JobRunner
import mfdig_client  # noqa: E402 (support puts tools/ on the path)
from mfdig_client import NodeError
from test_main import free_port
from thermal_box import ConstantTh0, Th0Script, ThermalBox


SETPOINT = support.SUPERVISOR["blower"]["setpoint_c"]
FAST_JOB = {"settle_s": 0.2, "warmup_max_s": 3.0, "light_warmup_ms": 20}
FAST_FOCUS = {"settle_ms": 5, "discard_frames": 0, "backlash_mm": 0.2}
FAST_CAMERA = {"buffer_count": 1, "idle_timeout_s": 5,
               "fake": {"peak_z": support.PEAK_Z, "blur_per_mm": 25.0, "frame_ms": 5, "full_size": [64, 48]}}
GRID = (20.0, 50.0, 80.0)
TILE_XY = (30.0, 50.0, 70.0)
SWEEP = {"z_start": 5.0, "window_mm": 0.4, "coarse_step_mm": 0.1, "fine_mm": 0.16, "step_mm": 0.02,
         "roi": [1772, 1264, 64, 64]}
MOTION_LINES = ("G0", "G1", "G28", "M355", "M106", "M107", "M84")


def tiles(xs=TILE_XY, ys=TILE_XY):
    return [{"tile_id": f"r{row:03d}c{col:03d}", "row": row, "col": col, "x": x, "y": y}
            for row, y in enumerate(ys) for col, x in enumerate(xs)]


def twist(x, y):
    """Bilinear, HW1-like tilt and twist (test_focus); node peaks fall on the
    0.02 mm fine levels, so the sweep's own error stays out of JO-04."""
    return 5.0 + 0.04 * (x - 50) / 30 - 0.02 * (y - 50) / 30 + 0.02 * (x - 50) * (y - 50) / 900


class JobTestCase(unittest.TestCase):
    job_config = {}
    supervisor = {}
    sections = {}
    th0 = 40.0                  # a number, or a TH0 model
    surface = None              # f(x, y): where the fake camera is in focus; PEAK_Z without it

    def setUp(self):
        self.sim = support.simulator("marlin", time_scale=0.1)
        self.addCleanup(self.sim.close)
        self.sim.th0_model = ConstantTh0(self.th0) if isinstance(self.th0, (int, float)) else self.th0
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.staging = Path(staging.name) / "captures"
        sections = copy.deepcopy(self.sections)
        self.config = support.supervised_config(
            self.sim.path, staging_dir=self.staging, supervisor=self.supervisor,
            job={**FAST_JOB, **self.job_config}, focus={**FAST_FOCUS, **sections.pop("focus", {})},
            camera={**FAST_CAMERA, **sections.pop("camera", {})}, **sections)
        self.harness = support.ServerHarness(self.config, z_source=self.camera_z)
        self.addCleanup(self.harness.close)
        self.client = self.harness.client()
        self.addCleanup(self.client.close)
        self.watcher = self.harness.client()
        self.addCleanup(self.watcher.close)
        self.client.claim()

    @property
    def node(self):
        return self.harness.node

    def camera_z(self):
        """Z as the fake camera sees it: the scene is in focus on the surface."""
        position = self.sim.motion.current()
        if self.surface is None:
            return position["z"]
        return position["z"] - self.surface(position["x"], position["y"]) + support.PEAK_Z

    def job(self, job_id="J-0001", focus=None, **changes):
        job = {
            "schema": "mfdig.job/1", "job_id": job_id, "created_utc": "2026-12-11T00:00:00Z",
            "server_id": "tests", "retry_of": None, "node_id": "test",
            "fiche": {"fiche_id": "TEST-1", "title": "", "polarity": "negative", "orientation_deg": 0, "notes": ""},
            "region_mm": {"x": [25, 75], "y": [25, 75]},
            "tiles": tiles(), "order": "as_listed",
            "focus": {"mode": "fixed", "z_start": support.PEAK_Z, **(focus or {})},
            "light": {"level": 128},
            "camera": {"payload": "raw", "exposure_us": 2000, "analogue_gain": 1.0, "colour_gains": [1.5, 1.5]},
            "limits": {"max_duration_s": 120, "max_pause_s": 60},
        }
        job.update(copy.deepcopy(changes))
        return job

    def map_focus(self, points=None, **changes):
        return {"mode": "map", **SWEEP, "points_xy": points or [[x, y] for y in GRID for x in GRID], **changes}

    def submit(self, job=None, as_text=True):
        job = job or self.job()
        result, _ = self.client.call("job.submit", job=json.dumps(job, indent=1) if as_text else job)
        return result

    def status(self):
        """job.status from the session holder: also keeps the link up."""
        return self.client.call("job.status")[0]["job"]

    def wait_state(self, *states, timeout=30.0):
        deadline = time.monotonic() + timeout
        while True:
            status = self.status()
            if status is not None and status["state"] in states:
                return status
            if time.monotonic() > deadline:
                self.fail(f"timed out waiting for {states}: {status}")
            time.sleep(0.02)

    def wait_until(self, predicate, timeout=10.0, what="condition"):
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() > deadline:
                self.fail(f"timed out waiting for {what}")
            self.client.call("system.ping")
            time.sleep(0.01)

    def run_job(self, job=None, as_text=True):
        result = self.submit(job, as_text)
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["dataset_id"], result["dataset_id"])
        return status

    def dataset(self, status, where=None):
        path = self.staging / (where or status["where"]) / status["dataset_id"]
        self.assertTrue(path.is_dir(), path)
        return path

    @staticmethod
    def lines(path):
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def record(self, status, where=None):
        return json.loads((self.dataset(status, where) / "dataset.json").read_text())

    def events(self, name):
        self.watcher.call("system.ping")
        return [event["data"] for event in self.watcher.events if event["event"] == name]

    def sent(self, prefix, since=0.0):
        return [(t, line) for t, line in list(self.sim.timeline) if line.startswith(prefix) and t >= since]

    def z_targets(self):
        """Every Z the fake was sent, in order."""
        targets = []
        for line in list(self.sim.received):
            if line.startswith(("G0", "G1")):
                words = dict(self.sim.words(line))
                if "Z" in words:
                    targets.append(float(words["Z"]))
        return targets

    def assertFailed(self, status, code, where="incomplete"):
        self.assertEqual(status["state"], "failed", status)
        self.assertEqual(status["fault"]["code"], code, status)
        self.assertEqual(status["where"], where)
        record = self.record(status)
        self.assertEqual((record["state"], record["fault"]["code"]), ("failed", code))
        self.assertFalse((self.staging / "active" / status["dataset_id"]).exists())
        self.assertFalse((self.staging / "ready" / status["dataset_id"]).exists())
        self.assertFalse(self.node.supervisor.core.light)
        return record

    def assertRejected(self, reason, job=None, as_text=True):
        before = len(self.sim.received)
        with self.assertRaises(NodeError) as caught:
            self.submit(job, as_text)
        error = caught.exception
        self.assertEqual((error.code, error.details.get("reason")), (errors.JOB_REJECTED, reason), error)
        time.sleep(0.05)
        after = [line for line in list(self.sim.received)[before:] if line.startswith(MOTION_LINES)]
        self.assertEqual(after, [], "no motion, light or blower line after a refused submit")
        self.assertEqual(list(self.staging.glob("*/*")), [], "no dataset directory")
        return error


class ValidationTests(JobTestCase):
    """JO-01: one case per reason (DN-16 6.2, 6.3, 9.6)."""

    sections = {"illumination": {"pwm_period_us": 998},
                "calibration": {"line_time_us": {"value": 27.6, "source": "TL-MFDIG-04 R2", "flag": "measured"}}}

    def test_reasons_from_the_job_file(self):
        self.client.call("relay.on")
        no_camera = self.job()
        del no_camera["camera"]
        cases = [
            ("schema", self.job(schema="mfdig.job/2")),
            ("schema", self.job(schema="job/1")),
            ("missing_field", no_camera),
            ("node_id", self.job(node_id="hw1")),
            ("out_of_limits", self.job(tiles=[{"tile_id": "t0", "x": 150.0, "y": 50.0}])),
            ("out_of_limits", self.job(focus=self.map_focus(points=[[0, 0], [120, 0], [0, 100], [120, 100]]))),
            ("focus_window", self.job(focus=self.map_focus(z_start=6.9))),
            ("focus_window", self.job(focus={"z_start": 2.5})),
            ("focus_grid", self.job(focus=self.map_focus(points=[[20, 20], [80, 20], [20, 80]]))),
            ("focus_grid", self.job(focus=self.map_focus(points=[[40, 40], [60, 40], [40, 60], [60, 60]]))),
            ("pwm", self.job(camera={"payload": "raw", "exposure_us": 15000, "analogue_gain": 1.0,
                                     "colour_gains": [2.5, 2.1]})),
            ("invalid", self.job(light={"level": 0})),
            ("invalid", self.job(tiles=[{"tile_id": "a/b", "x": 50, "y": 50}])),
            ("json", None),
        ]
        for reason, job in cases:
            with self.subTest(reason=reason):
                if job is None:
                    before = len(self.sim.received)
                    with self.assertRaises(NodeError) as caught:
                        self.client.call("job.submit", job="{not json")
                    self.assertEqual(caught.exception.details["reason"], "json")
                    self.assertEqual(len(self.sim.received), before)
                else:
                    self.assertRejected(reason, job)
        # 16 PWM periods are accepted: 15 980 us is 12 us from 15 968 (TL-MFDIG-03 R2).
        self.submit(self.job(camera={"payload": "raw", "exposure_us": 15980, "analogue_gain": 1.0,
                                     "colour_gains": [2.5, 2.1]}))
        self.client.call("job.abort")

    def test_job_running(self):
        running = self.submit(self.job(job_id="J-run"))
        self.wait_state("preparing", "capturing")
        with self.assertRaises(NodeError) as caught:
            self.submit(self.job(job_id="J-other"))
        self.assertEqual(caught.exception.details["reason"], "job_running")
        self.assertEqual([p.name for p in self.staging.glob("*/*")], [running["dataset_id"]])
        self.assertEqual(self.status()["job_id"], "J-run")
        self.client.call("job.abort")

    def test_staged_dataset_with_the_same_job_id(self):
        status = self.run_job(self.job(job_id="J-twice", tiles=tiles((50.0,), (50.0,))))
        self.assertEqual(status["state"], "staged")
        before = sorted(self.staging.glob("*/*"))
        with self.assertRaises(NodeError) as caught:
            self.submit(self.job(job_id="J-twice"))
        self.assertEqual(caught.exception.details["reason"], "job_staged")
        self.assertEqual(sorted(self.staging.glob("*/*")), before)

    def test_staging_space(self):
        self.client.call("relay.on")
        self.node.staging.free_bytes = lambda: 10_000
        error = self.assertRejected("staging_space")
        # 1.2 x 9 tiles x (96 bytes a row x 48 rows) of 12-bit packed raw.
        self.assertEqual(error.details["needed_bytes"], int(1.2 * 9 * 96 * 48))

    def test_controller_faulted(self):
        self.client.call("relay.on")
        self.sim.kill()
        self.wait_until(lambda: self.node.motion.fault is not None, what="the fault")
        self.assertRejected("faulted")

    def test_two_submits_at_once(self):
        # Requests run concurrently. The second must not start a job of its own
        # while the first is switching the relay on.
        self.assertFalse(self.node.relay.energized)
        first = self.client.send("job.submit", job=json.dumps(self.job()))
        second = self.client.send("job.submit", job=json.dumps(self.job(job_id="J-0002")))
        replies = {}
        while len(replies) < 2:
            header, _ = self.client.read_message()
            if header.get("id") in (first, second):
                replies[header["id"]] = header
        self.assertTrue(replies[first]["ok"], replies[first])
        self.assertEqual(replies[first]["result"]["job_id"], "J-0001")
        error = NodeError(replies[second].get("error", {}))
        self.assertEqual((error.code, error.details.get("reason")), (errors.JOB_REJECTED, "job_running"),
                         replies[second])
        self.assertEqual(self.status()["job_id"], "J-0001")
        self.assertEqual([path.name.startswith(self.status()["dataset_id"]) for path in
                          (self.staging / "active").iterdir()], [True], "one dataset in active/")

    def test_submit_during_relay_on(self):
        # The serial link is up before relay.on has started the supervisor. A
        # job submitted in that window starts once relay.on has finished.
        events, real_start, supervisor = [], JobRunner.start, self.node.supervisor
        real_supervise = supervisor.start

        async def slow_supervise():
            await asyncio.sleep(0.5)
            await real_supervise()
            events.append("supervisor started")

        def start(node, job, text):
            events.append("job started")
            return real_start(node, job, text)

        supervisor.start = slow_supervise
        with mock.patch.object(JobRunner, "start", staticmethod(start)):
            relay = self.client.send("relay.on")
            deadline = time.monotonic() + 5      # no requests here: a reply read now would be lost
            while not self.node.motion.connected:
                self.assertLess(time.monotonic(), deadline, "the serial link")
                time.sleep(0.005)
            submit = self.client.send("job.submit", job=json.dumps(self.job()))
            self.client.wait(relay)
            self.assertEqual(self.client.wait(submit)[0]["job_id"], "J-0001")
        self.assertEqual(events, ["supervisor started", "job started"])

    def test_relay_off_and_cannot_switch_on(self):
        async def fail():
            raise CommandError(errors.CONTROLLER_NOT_READY, "no controller on the port")

        self.node.motion.connect = fail
        self.assertRejected("relay")
        self.assertFalse(self.node.relay.energized)


class HappyPathTests(JobTestCase):
    """JO-02, JO-03 and JO-16: a 3 x 3 map job to staged."""

    surface = staticmethod(lambda x, y: 5.013)      # off the fine levels: the fit, not the grid, finds it

    def test_map_job_to_staged(self):
        job = self.job(focus=self.map_focus())
        text = json.dumps(job, indent=1).encode()
        started = time.monotonic()
        status = self.run_job(job)
        self.assertEqual(status["state"], "staged", status)
        path = self.dataset(status)
        self.assertEqual([p.name for p in self.staging.glob("*/*")], [status["dataset_id"]], "in ready/ only")
        self.assertEqual(path.parent.name, "ready")
        self.assertEqual(sorted(p.name for p in path.iterdir()),
                         ["SHA256SUMS", "dataset.json", "focus.jsonl", "job.json", "telemetry.jsonl", "tiles",
                          "tiles.jsonl"])
        self.assertEqual((path / "job.json").read_bytes(), text, "byte-identical to the submitted job")
        if shutil.which("sha256sum"):
            check = subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=path, capture_output=True,
                                   text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertEqual(status["sums_sha256"], hashlib.sha256((path / "SHA256SUMS").read_bytes()).hexdigest())
        records = self.lines(path / "tiles.jsonl")
        self.assertEqual([r["tile_id"] for r in records], [t["tile_id"] for t in tiles()])
        self.assertEqual([r["seq"] for r in records], list(range(9)))
        tolerance = self.config.controller.position_tolerance_mm
        for record in records:
            timing = record["timing"]
            self.assertGreater(timing["t_exposure_start"]["boottime_ns"], timing["t_settle_end"]["boottime_ns"])
            for axis in "xyz":
                self.assertLessEqual(abs(record["confirmed"][axis] - record["commanded"][axis]), tolerance)
            self.assertEqual(record["focus"]["source"], "map")
            self.assertEqual(record["schema"], "mfdig.tile/1")
            self.assertEqual(record["format"]["fourcc"], "SBGGR12_CSI2P")
            payload = (path / record["file"]).read_bytes()
            self.assertEqual((len(payload), hashlib.sha256(payload).hexdigest()), (record["bytes"], record["sha256"]))
            self.assertEqual(record["light"]["level"], 128)
            self.assertIsNotNone(record["thermal"]["th0"])
            self.assertEqual(record["exposure"]["requested"]["exposure_us"], 2000)
        dataset = self.record(status)
        self.assertEqual((dataset["state"], dataset["job_id"], dataset["tiles"]), ("staged", "J-0001",
                                                                                   {"total": 9, "captured": 9}))
        self.assertEqual(dataset["focus"]["used"], "map")
        self.assertTrue(dataset["calibration"])
        for name, entry in dataset["calibration"].items():
            self.assertTrue(entry["source"], name)
            self.assertIn(entry["flag"], ("measured", "placeholder"), name)
        self.assertEqual(dataset["controller_firmware"], self.node.motion.firmware)
        self.assertTrue(dataset["warmups"][0]["settled"])
        # The light is off at the end (JO-09) and the stepper timeout restored (JO-16).
        self.assertFalse(self.sim.case_light_on)
        self.assertEqual([line for _, line in self.sent("M84")], ["M84 S0", f"M84 S{support.STEPPER_TIMEOUT_S}"])
        first_move = next(t for t, line in self.sent("G1") if t >= self.sent("G28")[0][0])
        self.assertLess(self.sent("M84 S0")[0][0], first_move, "the idle timeout is off before the first move")
        self.assertGreater(self.sent("M84 S120")[0][0], self.sent("M355 S0")[-1][0] - 0.001)
        telemetry = self.lines(path / "telemetry.jsonl")
        thermal = [line["data"] for line in telemetry if line["event"] == "thermal"]
        self.assertTrue(any(data["light"] for data in thermal), "light state in telemetry.jsonl")
        self.assertTrue(any(line["event"] == "job" for line in telemetry))
        self.assertLess(time.monotonic() - started, 20)

    def test_sweeps(self):
        # JO-03: coarse, then fine, peak within 5 um of the scene's focus, the
        # 90 % depth recorded, and every final Z move from below.
        status = self.run_job(self.job(focus=self.map_focus(points=[[20, 20], [80, 20], [20, 80], [80, 80]]),
                                       tiles=tiles((50.0,), (50.0,))))
        self.assertEqual(status["state"], "staged", status)
        sweeps = [r for r in self.lines(self.dataset(status) / "focus.jsonl") if r["kind"] == "sweep"]
        self.assertEqual(len(sweeps), 4)
        for sweep in sweeps:
            self.assertEqual(sweep["coarse"]["z"], [4.8, 4.9, 5.0, 5.1, 5.2])
            fine = sweep["fine"]["z"]
            self.assertEqual(len(fine), 9)
            self.assertAlmostEqual(fine[4], 5.0, places=4, msg="fine sweep centred on the coarse best")
            self.assertLessEqual(abs(sweep["peak_z"] - 5.013), 0.005)
            self.assertGreater(sweep["depth90"]["mm"], 0)
            self.assertIn("th0", sweep["thermal"])
        targets = self.z_targets()
        for before, target, after in zip(targets, targets[1:], targets[2:]):
            if target < before - 1e-9:
                self.assertGreater(after, target, f"Z {target} reached from above, then exposed: {targets}")


class SettleOnceTests(JobTestCase):
    """Handoff Part 2 item 5: a job tile pays settle_ms once. With 200 ms, a
    second settle would put the exposure 400 ms after the completion."""

    sections = {"focus": {"settle_ms": 200}}

    def test_no_double_settle(self):
        status = self.run_job(self.job(tiles=tiles((40.0, 60.0), (50.0,))))
        self.assertEqual(status["state"], "staged", status)
        for record in self.lines(self.dataset(status) / "tiles.jsonl"):
            timing = record["timing"]
            completed = timing["t_motion_complete"]["boottime_ns"]
            settled = timing["t_settle_end"]["boottime_ns"]
            exposed = timing["t_exposure_start"]["boottime_ns"]
            self.assertEqual(settled - completed, 200 * 1_000_000)
            self.assertGreaterEqual(exposed, settled)
            self.assertLess(exposed - completed, 1.5 * 200 * 1_000_000, "settled twice")


class FocusMapTests(JobTestCase):
    """JO-04: bilinear interpolation and leave-one-out in a job."""

    raise_centre = 0.0

    def surface(self, x, y):
        nodes = {(gx, gy): twist(gx, gy) for gx in GRID for gy in GRID}
        nodes[(50.0, 50.0)] += self.raise_centre
        return Grid(GRID, GRID).interpolate(nodes, x, y)

    def run_map(self, raised, tile_list=None):
        self.raise_centre = raised
        status = self.run_job(self.job(focus=self.map_focus(), tiles=tile_list or tiles()))
        self.assertEqual(status["state"], "staged", status)
        path = self.dataset(status)
        focus = self.lines(path / "focus.jsonl")
        [plan] = [r for r in focus if r["kind"] == "plan"]
        self.assertEqual(len(plan["leave_one_out"]), 5, "every leave-one-out difference is recorded")
        self.assertEqual(len([r for r in focus if r["kind"] == "sweep" and "node" in r]), 9)
        return status, plan, self.lines(path / "tiles.jsonl"), self.record(status)

    def assertTilesOnSurface(self, records):
        for record in records:
            x, y = record["commanded"]["x"], record["commanded"]["y"]
            self.assertLessEqual(abs(record["commanded"]["z"] - self.surface(x, y)), 0.001, record["tile_id"])
            self.assertEqual(record["focus"]["source"], "map")

    def test_a_bilinear_surface(self):
        status, plan, records, dataset = self.run_map(0.0)
        self.assertTrue(plan["accepted"])
        self.assertLess(plan["worst_mm"], 0.001)
        self.assertEqual(dataset["focus"], {"mode": "map", "used": "map", "fallback": None, "tolerance_mm": 0.075})
        self.assertTilesOnSurface(records)

    def test_b_a_node_raised_100_um(self):
        status, plan, records, dataset = self.run_map(0.100, tiles((30.0, 70.0), (30.0, 70.0)))
        self.assertFalse(plan["accepted"])
        self.assertAlmostEqual(plan["worst_mm"], 0.100, delta=0.002)
        self.assertEqual((dataset["focus"]["used"], dataset["focus"]["fallback"]["from"]), ("per_tile", "map"))
        self.assertEqual(status["focus"], {"mode": "map", "used": "per_tile"})
        for record in records:
            self.assertEqual(record["focus"]["source"], "sweep")
            x, y = record["commanded"]["x"], record["commanded"]["y"]
            self.assertLessEqual(abs(record["commanded"]["z"] - self.surface(x, y)), 0.005)
        sweeps = [r for r in self.lines(self.dataset(status) / "focus.jsonl") if r.get("tile_id")]
        self.assertEqual(len(sweeps), 4, "a sweep at every tile")

    def test_c_a_node_raised_60_um(self):
        status, plan, records, dataset = self.run_map(0.060)
        self.assertTrue(plan["accepted"])
        self.assertAlmostEqual(plan["worst_mm"], 0.060, delta=0.002)
        self.assertEqual(dataset["focus"]["used"], "map")
        self.assertTilesOnSurface(records)


class WarmUpTests(JobTestCase):
    """JO-05: mapping waits for TH0 to hold the setpoint, or warmup_max_s."""

    job_config = {"settle_s": 0.5, "warmup_max_s": 1.5}

    def map_one_tile(self):
        status = self.run_job(self.job(focus=self.map_focus(points=[[20, 20], [80, 20], [20, 80], [80, 80]]),
                                       tiles=tiles((50.0,), (50.0,))))
        self.assertEqual(status["state"], "staged", status)
        path = self.dataset(status)
        [warmup] = self.record(status)["warmups"]
        first_sweep = next(r for r in self.lines(path / "focus.jsonl") if r["kind"] == "sweep")
        telemetry = self.lines(path / "telemetry.jsonl")
        return warmup, first_sweep, telemetry

    def test_a_reaches_and_holds_the_setpoint(self):
        self.sim.th0_model = Th0Script([(0, 23.0), (0.4, SETPOINT), (60, SETPOINT)])
        warmup, first_sweep, telemetry = self.map_one_tile()
        self.assertTrue(warmup["settled"])
        self.assertFalse(warmup["timed_out"])
        self.assertGreaterEqual(warmup["duration_s"], 0.5)
        self.assertLess(warmup["duration_s"], 1.5)
        self.assertGreaterEqual(first_sweep["utc"], warmup["ended_utc"], "mapping starts after the warm-up")
        self.assert_lit_throughout(telemetry, warmup)

    def test_b_never_settles(self):
        self.sim.th0_model = ConstantTh0(SETPOINT - 2.0)
        warmup, first_sweep, telemetry = self.map_one_tile()
        self.assertFalse(warmup["settled"])
        self.assertTrue(warmup["timed_out"])
        self.assertAlmostEqual(warmup["duration_s"], 1.5, delta=0.2)
        self.assertGreaterEqual(first_sweep["utc"], warmup["ended_utc"])
        self.assert_lit_throughout(telemetry, warmup)

    def assert_lit_throughout(self, telemetry, warmup):
        # By time stamp, not by second: a warm-up of under a second often
        # falls within one second of the clock.
        started, ended = (datetime.fromisoformat(warmup[key].replace("Z", "+00:00")).timestamp()
                          for key in ("started_utc", "ended_utc"))
        during = [line["data"] for line in telemetry if line["event"] == "thermal" and started <= line["t"] <= ended]
        self.assertGreaterEqual(len(during), 3, "TH0 reports every 0.2 s through the warm-up")
        for data in during:
            self.assertTrue(data["light"], data)
            self.assertGreater(data["level"], 0, "the blower runs with the light")


class LightIdleTests(JobTestCase):
    """JO-09: the job holds the light; light_idle_s does not end a warm-up."""

    job_config = {"light_idle_s": 0.3, "settle_s": 1.0, "warmup_max_s": 2.0}

    def test_warm_up_longer_than_light_idle(self):
        status = self.run_job(self.job(tiles=tiles((50.0,), (50.0,))))
        self.assertEqual(status["state"], "staged", status)
        self.assertEqual(len(self.sent("M355 S0")), 1, "one light-off: at the job's end")


class PauseResumeTests(JobTestCase):
    """JO-06: pause and resume; a pause past max_pause_s."""

    job_config = {"light_warmup_ms": 100}

    def test_pause_and_resume(self):
        self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 2, what="two tiles")
        paused = self.client.call("job.pause")[0]
        self.assertEqual(paused["state"], "paused")
        self.assertEqual(paused["pause_reason"], "job.pause")
        captured = paused["tiles"]["captured"]
        self.assertLess(captured, 15)
        self.assertFalse(self.sim.case_light_on, "light off on pause")
        moves = len(self.sent("G1"))
        time.sleep(0.3)
        self.assertEqual(len(self.sent("G1")), moves, "position held")
        self.assertTrue(self.sim.steppers_enabled, "motors energized")
        self.assertEqual(self.status()["tiles"]["captured"], captured)
        with self.assertRaises(NodeError) as caught:
            self.client.call("motion.move", z=6.0)
        self.assertEqual(caught.exception.code, errors.JOB_ACTIVE)
        resumed_at = time.monotonic()
        resumed = self.client.call("job.resume")[0]
        self.assertEqual(resumed["state"], "capturing")
        # Barrier and position check, then the light.
        light_on = self.sent("M355 S1", resumed_at)[0][0]
        self.assertTrue(self.sent("M400", resumed_at) and self.sent("M400", resumed_at)[0][0] < light_on)
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        records = self.lines(self.dataset(status) / "tiles.jsonl")
        self.assertEqual(sorted(r["seq"] for r in records), list(range(15)), "none missing or duplicated")
        after = records[captured]
        self.assertGreaterEqual(after["timing"]["t_exposure_start"]["boottime_ns"],
                                after["light"]["on_since"]["boottime_ns"] + 100_000_000, "light_warmup_ms")
        [pause] = self.record(status)["pauses"]
        self.assertEqual((pause["reason"], pause["outcome"], pause["from"]), ("job.pause", "resumed", "capturing"))
        self.assertEqual([w["trigger"] for w in self.record(status)["warmups"]], ["start"],
                         "TH0 in band at resume: no second warm-up")

    def test_pause_past_max_pause(self):
        self.submit(self.job(limits={"max_duration_s": 60, "max_pause_s": 0.4}))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        self.client.call("job.pause")
        status = self.wait_state("failed")
        record = self.assertFailed(status, errors.PAUSE_TIMEOUT)
        [pause] = record["pauses"]
        self.assertEqual(pause["outcome"], "max_pause_s")
        with self.assertRaises(NodeError) as caught:
            self.client.call("job.resume")
        self.assertEqual(caught.exception.code, errors.JOB_STATE)


def when(utc):
    return datetime.fromisoformat(utc.replace("Z", "+00:00"))


class JumpingClock:
    """The fake clock a TH0 model reads: the monotonic clock plus jumps, so a
    test can skip simulated time while the job waits."""

    def __init__(self, model):
        self.model, self.offset, self.lock = model, 0.0, threading.Lock()

    def temperature(self, now, light_level=0, blower_level=0):
        with self.lock:
            return self.model.temperature(now + self.offset, light_level, blower_level)

    def jump(self, simulated_s):
        with self.lock:
            self.offset += simulated_s / self.model.speed


class RewarmTests(JobTestCase):
    """After a long pause the bed has cooled (handoff Part 2 item 6, DN-16
    6.4): resume warms up again before the next tile if TH0 is outside
    settle_band_c, and makes the focus plan again if that warm-up times out."""

    def pause_after_a_tile(self, job):
        self.submit(job)
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        return self.client.call("job.pause")[0]["tiles"]["captured"]

    def test_twenty_minute_pause(self):
        # ThermalBox at ten times real time, like the supervisor's timers;
        # the pause jumps its clock 20 minutes. The bed cools to about 24 C,
        # and 3 s (30 simulated) of warm-up cannot bring it back.
        clock = JumpingClock(ThermalBox(start=SETPOINT, speed=10))
        self.sim.th0_model = clock
        job = self.job(focus=self.map_focus(points=[[20, 20], [80, 20], [20, 80], [80, 80]]),
                       tiles=tiles((30.0, 50.0, 70.0), (50.0,)))
        captured = self.pause_after_a_tile(job)
        clock.jump(20 * 60)
        self.wait_until(lambda: self.node.supervisor.core.th0 < SETPOINT - 10, what="the bed cooling")
        self.client.call("job.resume")
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        record, path = self.record(status), self.dataset(status)
        [pause] = record["pauses"]
        first, again = record["warmups"]
        self.assertEqual((first["trigger"], first["settled"]), ("start", True))
        self.assertEqual((again["trigger"], again["timed_out"]), ("resume", True), again)
        self.assertGreaterEqual(when(again["started_utc"]), when(pause["ended_utc"]))
        self.assertLess(again["th0"], SETPOINT - 1.0, "still cool when the warm-up timed out")
        focus = self.lines(path / "focus.jsonl")
        plans = [line for line in focus if line["kind"] == "plan"]
        self.assertEqual(len(plans), 2, "the focus plan again after the timed-out warm-up")
        self.assertGreaterEqual(when(plans[1]["utc"]), when(again["ended_utc"]))
        swept = [line for line in focus if line["kind"] == "sweep" and when(line["utc"]) >= when(again["ended_utc"])]
        self.assertEqual(len(swept), 4, "every map node swept again")
        records = self.lines(path / "tiles.jsonl")
        self.assertEqual(sorted(r["seq"] for r in records), [0, 1, 2], "none missing or duplicated")
        for line in records[captured:]:
            self.assertGreaterEqual(when(line["timing"]["t_exposure_start"]["utc"]), when(plans[1]["utc"]),
                                    "tiles after the pause use the new plan")

    def test_cooled_bed_warms_up_again(self):
        captured = self.pause_after_a_tile(self.job(tiles=tiles((30.0, 50.0, 70.0), (50.0,))))
        self.sim.th0_model = ConstantTh0(SETPOINT - 4.0)
        self.wait_until(lambda: self.node.supervisor.core.th0 < SETPOINT - 3.0, what="the bed cooling")
        self.client.call("job.resume")      # TH0 is checked before this replies
        self.sim.th0_model = Th0Script([(0, SETPOINT - 4.0), (0.5, SETPOINT), (600, SETPOINT)])
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        record, path = self.record(status), self.dataset(status)
        _, again = record["warmups"]
        self.assertEqual((again["trigger"], again["settled"]), ("resume", True), again)
        self.assertGreaterEqual(again["duration_s"], 0.5)
        plans = [line for line in self.lines(path / "focus.jsonl") if line["kind"] == "plan"]
        self.assertEqual(len(plans), 1, "a settled warm-up keeps the focus plan")
        records = self.lines(path / "tiles.jsonl")
        self.assertEqual(sorted(r["seq"] for r in records), [0, 1, 2])
        for line in records[captured:]:
            self.assertGreaterEqual(when(line["timing"]["t_exposure_start"]["utc"]), when(again["ended_utc"]))


class LinkLossJobTests(JobTestCase):
    """JO-07 job outcomes: paused, dataset in active/, no resume on reconnect."""

    job_config = {"link_timeout_s": 0.5}

    def start(self):
        result = self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        return result

    def assert_paused_by_link_loss(self, result, since):
        status = self.watcher.call("job.status")[0]["job"]
        deadline = time.monotonic() + 3
        while status["state"] != "paused" and time.monotonic() < deadline:
            time.sleep(0.01)
            status = self.watcher.call("job.status")[0]["job"]
        self.assertEqual(status["state"], "paused", status)
        self.assertTrue(status["pause_reason"].startswith("server link lost"))
        self.assertFalse(self.sim.case_light_on)
        self.assertEqual(self.sent("M410"), [], "the job stops after the move in flight, position kept")
        self.assertTrue((self.staging / "active" / result["dataset_id"]).is_dir())
        self.assertEqual(self.watcher.call("system.status")[0]["motion"]["homed"], ["x", "y", "z"])
        # The blower follows the light-off rule: 255 while TH0 is above cool_off_c.
        self.assertGreater(self.sim.th0_model.value, self.config.supervisor.blower.cool_off_c)
        self.assertEqual([line for _, line in self.sent("M106", since)][-1:], ["M106 P0 S255"])
        link = self.events("link")
        self.assertIn(False, [event["up"] for event in link])
        return status

    def test_tcp_drop_mid_capture(self):
        result = self.start()
        dropped = time.monotonic()
        self.client.close()
        self.wait_until_watched(lambda: not self.sim.case_light_on)
        self.assertLess(self.sent("M355 S0", dropped)[0][0] - dropped, 0.1 + self.config.supervisor.tick_s)
        self.assert_paused_by_link_loss(result, dropped)
        again = self.harness.client()
        self.addCleanup(again.close)
        again.claim()
        time.sleep(0.3)
        self.assertEqual(again.call("job.status")[0]["job"]["state"], "paused", "reconnecting does not resume")
        again.call("job.resume")
        self.client = again
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        records = self.lines(self.dataset(status) / "tiles.jsonl")
        self.assertEqual(sorted(r["seq"] for r in records), list(range(15)))
        [pause] = self.record(status)["pauses"]
        self.assertTrue(pause["reason"].startswith("server link lost"))

    def test_silent_session_holder(self):
        result = self.start()
        quiet = time.monotonic()
        self.wait_until_watched(lambda: not self.sim.case_light_on, timeout=3)
        off_at = self.sent("M355 S0", quiet)[0][0]
        self.assertLess(off_at - quiet, 0.5 + 0.15)
        self.assert_paused_by_link_loss(result, quiet)
        self.assertEqual(self.status()["state"], "paused", "the next request restores the link, not the job")

    def test_link_lost_while_preparing(self):
        # The light never comes on after the loss, even if the job was still
        # homing; resume repeats the warm-up and the focus plan.
        self.submit(self.job(focus=self.map_focus(points=[[20, 20], [80, 20], [20, 80], [80, 80]]),
                             tiles=tiles((50.0,), (50.0,))))
        dropped = time.monotonic()
        self.client.close()
        deadline = time.monotonic() + 5
        status = self.watcher.call("job.status")[0]["job"]
        while status["state"] != "paused":
            self.assertLess(time.monotonic(), deadline, status)
            time.sleep(0.01)
            status = self.watcher.call("job.status")[0]["job"]
        self.assertEqual(self.sent("M355 S1", dropped), [], "no light-on after the link was lost")
        self.assertFalse(self.sim.case_light_on)
        again = self.harness.client()
        self.addCleanup(again.close)
        again.claim()
        again.call("job.resume")
        self.client = again
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        record = self.record(status)
        [pause] = record["pauses"]
        self.assertEqual((pause["from"], pause["outcome"]), ("preparing", "resumed"))
        self.assertGreaterEqual(record["warmups"][-1]["started_utc"], pause["ended_utc"],
                                "the warm-up runs after the pause, again if it had started")

    def wait_until_watched(self, predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        while not predicate():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.005)


class FailureTests(JobTestCase):
    """JO-13: every row of DN-16 12, one test each; with JO-09's light-off on
    a fault and JO-16's restore after a failure."""

    def running(self, **changes):
        result = self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0)), **changes))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        return result

    def outcome(self, code, relay=True):
        status = self.wait_state("failed", "staged")
        record = self.assertFailed(status, code)
        self.assertEqual(self.node.relay.energized, relay)
        self.assertLess(record["tiles"]["captured"], 15)
        if relay:
            self.assertFalse(self.sim.case_light_on)
        return status, record

    def test_controller_alarm(self):
        self.running()
        self.sim.kill()
        self.outcome(errors.FAULTED)

    def test_controller_reset(self):
        self.running()
        self.sim.reset()
        self.outcome(errors.FAULTED)

    def test_command_timeout(self):
        self.running()
        self.sim.drop_ok["M114"] = 1
        self.sim.drop_in["M118"] = 10
        self.outcome(errors.TIMEOUT)

    def test_position_mismatch(self):
        self.running()
        self.sim.position_error["x"] = 0.5
        self.outcome(errors.POSITION_MISMATCH)

    def test_camera_error(self):
        camera = self.node.camera
        real = camera.capture_raw
        calls = []

        async def capture_raw(not_before_ns, discard_frames):
            calls.append(1)
            if len(calls) == 2:
                raise CommandError(errors.CAMERA_ERROR, "raw capture failed: injected")
            return await real(not_before_ns, discard_frames)

        camera.capture_raw = capture_raw
        self.running()
        _, record = self.outcome(errors.CAMERA_ERROR)
        self.assertEqual(record["tiles"]["captured"], 1)
        self.assertEqual(self.sent("M84")[-1][1], f"M84 S{support.STEPPER_TIMEOUT_S}", "restored after a failure")

    def test_settle_violation(self):
        camera = self.node.camera
        real = camera.capture_raw

        async def capture_raw(not_before_ns, discard_frames):
            frame = await real(not_before_ns, discard_frames)
            frame.exposure_start_ns = not_before_ns - 1_000_000     # exposed 1 ms early
            return frame

        camera.capture_raw = capture_raw
        self.submit()
        _, record = self.outcome(errors.CAMERA_ERROR)
        self.assertIn("settling", record["fault"]["message"])
        self.assertEqual(record["tiles"]["captured"], 0)

    def write_error(self, number):
        self.running()
        dataset = self.node.job.dataset
        dataset.write_tile = mock.Mock(side_effect=OSError(number, os.strerror(number)))
        return self.outcome(errors.STAGING_ERROR)

    def test_staging_write_error(self):
        _, record = self.write_error(errno.EIO)
        self.assertEqual((record["fault"]["errno"], record["fault"]["disk_full"]), (errno.EIO, False))

    def test_disk_full(self):
        _, record = self.write_error(errno.ENOSPC)
        self.assertEqual((record["fault"]["errno"], record["fault"]["disk_full"]), (errno.ENOSPC, True))
        self.assertIn("No space left on device", record["fault"]["message"])

    def test_operator_abort(self):
        self.running()
        status = self.client.call("job.abort", reason="wrong fiche")[0]
        self.assertEqual(status["state"], "failed")
        _, record = self.outcome(errors.ABORTED)
        self.assertIn("wrong fiche", record["fault"]["message"])

    def test_time_budget(self):
        self.running(limits={"max_duration_s": 0.6, "max_pause_s": 60})
        self.outcome(errors.TIME_BUDGET)

    def test_serial_loss(self):
        # JO-12: relay dropped, DISCONNECTED latched, job failed.
        self.running()
        self.sim.close()
        status, record = self.outcome(errors.DISCONNECTED, relay=False)
        self.assertEqual(self.node.motion.fault["code"], errors.DISCONNECTED)

    def test_stale_th0(self):
        # JO-10 in a job: light off, M105; reports resume, but the job failed.
        self.running()
        self.sim.th0_reports = False
        _, record = self.outcome(errors.THERMAL_SENSOR)
        self.assertIn("no TH0 reading", record["fault"]["message"])


class RunawayJobTests(JobTestCase):
    """JO-11 (a) in a job: relay dropped, THERMAL_RUNAWAY, job failed. Tiles
    take 300 ms here, so the job outlasts the 3 s runaway slope."""

    sections = {"focus": {"settle_ms": 300}}

    def test_runaway(self):
        self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        self.sim.th0_model = Th0Script([(0, 55.0), (10, 60.0)])
        status = self.wait_state("failed", "staged", timeout=15)
        self.assertFailed(status, errors.THERMAL_RUNAWAY)
        self.assertFalse(self.node.relay.energized)
        self.assertEqual([e["cause"] for e in self.events("power")], ["thermal_runaway"])


class StuckLineTests(JobTestCase):
    """JO-19 in a job: the light-off after link loss, a pause or a stale TH0
    does not wait for a line held with no reply or keepalive. Unacknowledged
    at light_off_timeout_s, it drops the relay and latches LIGHT_OFF_TIMEOUT."""

    supervisor = {"stale_query_s": 3.0}     # so the light-off timeout decides the stale case

    def hold_a_line(self):
        self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 1, what="a tile")
        self.sim.keepalive = False
        self.sim.hold = True
        sent = len(self.sim.received)
        while len(self.sim.received) == sent:
            time.sleep(0.002)

    def assert_light_off_timeout(self, started, expected_s):
        deadline = time.monotonic() + 10
        while self.node.relay.energized:
            self.assertLess(time.monotonic(), deadline, "the relay did not drop")
            time.sleep(0.005)
        elapsed = time.monotonic() - started
        self.assertEqual(self.node.motion.fault["code"], errors.LIGHT_OFF_TIMEOUT)
        self.assertAlmostEqual(elapsed, expected_s, delta=0.3)
        # Not behind the held line, whose marker times out at silence + command timeout.
        self.assertLess(elapsed, support.REPLY_SILENCE_S + self.config.controller.command_timeout_s)
        status = self.watcher.call("job.status")[0]["job"]
        deadline = time.monotonic() + 5
        while status["state"] != "failed":
            self.assertLess(time.monotonic(), deadline, status)
            time.sleep(0.01)
            status = self.watcher.call("job.status")[0]["job"]
        self.assertFailed(status, errors.LIGHT_OFF_TIMEOUT)
        self.assertEqual([e["cause"] for e in self.events("power")], ["light_off_timeout"])

    def test_link_loss(self):
        self.hold_a_line()
        dropped = time.monotonic()
        self.client.close()
        self.assert_light_off_timeout(dropped, support.LIGHT_OFF_TIMEOUT_S)

    def test_pause(self):
        self.hold_a_line()
        paused = time.monotonic()
        self.client.send("job.pause")
        self.assert_light_off_timeout(paused, support.LIGHT_OFF_TIMEOUT_S)

    def test_stale_th0(self):
        self.hold_a_line()
        self.sim.th0_reports = False
        stopped = time.monotonic()
        # The last report may be up to one interval old when they stop.
        self.assert_light_off_timeout(stopped, 3 * 0.2 + support.LIGHT_OFF_TIMEOUT_S - 0.1)


class LostReplyTests(JobTestCase):
    """JO-18: a lost reply during a job."""

    def running(self):
        result = self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_until(lambda: self.status()["tiles"]["captured"] >= 2, what="two tiles")
        return result

    def assert_recovered(self, line):
        status = self.wait_state("staged", "failed")
        self.assertEqual(status["state"], "staged", status)
        path = self.dataset(status)
        records = self.lines(path / "tiles.jsonl")
        self.assertEqual(sorted(r["seq"] for r in records), list(range(15)), "none missing or duplicated")
        lost = [entry["data"] for entry in self.lines(path / "telemetry.jsonl")
                if entry["event"] == "controller" and entry["data"].get("kind") == "lost_reply"]
        self.assertEqual([(event["line"], event["recovered"]) for event in lost], [(line, True)])

    def test_lost_ok_of_a_tile_barrier(self):
        self.running()
        self.sim.drop_ok["M400"] = 1
        self.assert_recovered("M400")

    def test_lost_incoming_barrier(self):
        self.running()
        self.sim.drop_in["M400"] = 1
        self.assert_recovered("M400")

    def test_lost_ok_of_a_move(self):
        self.running()
        self.sim.drop_ok["G1"] = 1
        status = self.wait_state("failed", "staged")
        self.assertFailed(status, errors.LOST_REPLY)


class DatasetCommandTests(JobTestCase):
    """JO-15: list, pull, verify and acknowledge."""

    def test_transfer_and_ack(self):
        status = self.run_job(self.job(tiles=tiles((40.0, 60.0), (50.0,))))
        dataset_id = status["dataset_id"]
        self.client.call("job.abort") if self.status()["state"] in ("preparing", "capturing") else None
        failed = self.submit(self.job(job_id="J-0002", tiles=tiles((50.0,), (50.0,))))
        self.wait_state("preparing", "capturing")
        self.client.call("job.abort")
        listed = {d["dataset_id"]: d for d in self.watcher.call("dataset.list")[0]["datasets"]}
        self.assertEqual(sorted(listed), sorted([dataset_id, failed["dataset_id"]]))
        self.assertEqual((listed[dataset_id]["where"], listed[failed["dataset_id"]]["where"]),
                         ("ready", "incomplete"))
        sums = listed[dataset_id]["sums_sha256"]
        server = tempfile.TemporaryDirectory()
        self.addCleanup(server.cleanup)
        copy_to = Path(server.name) / dataset_id
        source = self.staging / "ready" / dataset_id
        if shutil.which("rsync"):
            subprocess.run(["rsync", "-a", f"{source}/", f"{copy_to}/"], check=True)
        else:
            shutil.copytree(source, copy_to)
        if shutil.which("sha256sum"):
            subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=copy_to, check=True)
        self.assertEqual(hashlib.sha256((copy_to / "SHA256SUMS").read_bytes()).hexdigest(), sums)
        # (b) a wrong hash: refused, nothing deleted.
        with self.assertRaises(NodeError) as caught:
            self.client.call("dataset.ack", dataset_id=dataset_id, sums_sha256="0" * 64)
        self.assertEqual(caught.exception.code, errors.ACK_MISMATCH)
        self.assertTrue(source.is_dir())
        # (c) an incomplete dataset: refused.
        with self.assertRaises(NodeError) as caught:
            self.client.call("dataset.ack", dataset_id=failed["dataset_id"], sums_sha256=sums)
        self.assertEqual(caught.exception.code, errors.DATASET_NOT_READY)
        self.assertTrue((self.staging / "incomplete" / failed["dataset_id"]).is_dir())
        # (a) the right hash: logged, then deleted.
        entry = self.client.call("dataset.ack", dataset_id=dataset_id, sums_sha256=sums)[0]
        self.assertFalse(source.exists())
        [line] = self.lines(self.staging / "acks.jsonl")
        self.assertEqual(line, entry)
        self.assertEqual(line["sums_sha256"], sums)
        self.assertEqual([d["dataset_id"] for d in self.watcher.call("dataset.list")[0]["datasets"]],
                         [failed["dataset_id"]])
        with self.assertRaises(NodeError) as caught:
            self.watcher.call("dataset.ack", dataset_id=dataset_id, sums_sha256=sums)
        self.assertEqual(caught.exception.code, errors.NOT_CONTROLLER)


    def test_ack_does_not_block_the_node(self):
        # Deleting a large dataset takes seconds on the Pi's SD card. The event
        # loop (supervisor, serial, a running job) carries on meanwhile.
        status = self.run_job(self.job(tiles=tiles((50.0,), (50.0,))))
        [listed] = self.watcher.call("dataset.list")[0]["datasets"]
        real_rmtree = shutil.rmtree

        def slow_rmtree(path, *args, **kwargs):
            time.sleep(1.0)
            real_rmtree(path, *args, **kwargs)

        with mock.patch("agent.staging.datasets.shutil.rmtree", slow_rmtree):
            request = self.client.send("dataset.ack", dataset_id=status["dataset_id"],
                                       sums_sha256=listed["sums_sha256"])
            time.sleep(0.2)
            started = time.monotonic()
            self.watcher.call("job.status")
            self.assertLess(time.monotonic() - started, 0.3, "job.status answered while the ack deletes")
            entry = self.client.wait(request)[0]
        self.assertEqual(entry["dataset_id"], status["dataset_id"])
        self.assertFalse((self.staging / "ready" / status["dataset_id"]).exists())
        self.assertEqual(self.status()["state"], "acknowledged")


class SessionRulesTests(JobTestCase):
    """While a job runs it owns motion, the camera and the light."""

    def test_commands_refused_during_a_job(self):
        self.submit(self.job(tiles=tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0))))
        self.wait_state("capturing")
        for cmd, params in (("motion.move", {"z": 6.0}), ("motion.home", {}), ("io.backlight", {"state": "off"}),
                            ("io.output", {"name": "led_fan", "level": 255}), ("still.full", {}),
                            ("focus.step", {"z": 5.0}), ("motion.position", {})):
            with self.subTest(cmd=cmd), self.assertRaises(NodeError) as caught:
                self.client.call(cmd, **params)
            self.assertEqual(caught.exception.code, errors.JOB_ACTIVE)
        status = self.watcher.call("system.status")[0]
        self.assertEqual(status["job"]["state"], "capturing")
        self.client.call("job.abort")
        self.client.call("motion.position")         # allowed again


class DialectTextTests(unittest.TestCase):
    """JO-16: the job reaches the stepper idle timeout through the dialect;
    no Marlin text outside agent/motion/dialects/."""

    def test_no_gcode_in_the_job_or_server(self):
        root = support.ROOT / "agent"
        for folder in ("job", "server", "supervisor", "staging"):
            for path in (root / folder).rglob("*.py"):
                text = path.read_text()
                for word in ("M84", "M18", "M400", "M114", "M355", "M106"):
                    self.assertNotIn(f'"{word}', text, f"{path.relative_to(root)} sends {word} itself")


class ContractDocsTests(unittest.TestCase):
    """JO-17: the server README lists every command, the job events and
    every error code."""

    def test_server_readme(self):
        import agent.server.commands  # noqa: F401 (registers every command)
        from agent.server.registry import REGISTRY

        text = (support.ROOT / "agent" / "server" / "README.md").read_text()
        for name in REGISTRY:
            self.assertIn(f"`{name}`", text, f"command {name}")
        codes = [value for key, value in vars(errors).items() if key.isupper() and isinstance(value, str)]
        self.assertIn("JOB_ACTIVE", codes)
        for code in codes:
            self.assertIn(f"`{code}`", text, f"error code {code}")
        events = text[text.index("Events are"):].split("\n", 1)[0]
        for event in ("job", "link", "thermal", "power"):
            self.assertIn(f"`{event}`", events, f"event {event}")


class ObjectJobTests(JobTestCase):
    def test_a_job_object_is_stored_as_compact_json(self):
        job = self.job(tiles=tiles((50.0,), (50.0,)), camera={"payload": "y8", "exposure_us": 2000,
                                                             "analogue_gain": 1.0, "colour_gains": [1.5, 1.5]})
        status = self.run_job(job, as_text=False)
        self.assertEqual(status["state"], "staged", status)
        path = self.dataset(status)
        self.assertEqual(json.loads((path / "job.json").read_text()), job)
        [record] = self.lines(path / "tiles.jsonl")
        self.assertEqual(record["file"], "tiles/r000c000.y8")
        self.assertEqual(record["format"]["kind"], "y8")

    sections = {"camera": {"sensor_size": [64, 48], "default_roi_size": [32, 32]}}


class RestartTests(unittest.TestCase):
    """JO-14: kill the agent (SIGKILL) during capture, then start it again."""

    PAYLOAD = 960 * 480                 # 640 x 480 RAW12, CSI-2 packed

    def setUp(self):
        self.sim = support.simulator("marlin")
        self.addCleanup(self.sim.close)
        self.sim.th0_model = ConstantTh0(40.0)
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.staging = Path(work.name) / "captures"
        config = yaml.safe_load((support.ROOT / "config" / "offline-sim.yaml").read_text())
        self.port = free_port()
        config["server"]["port"] = self.port
        config["staging"]["dir"] = str(self.staging)
        config["camera"]["fake"].update(frame_ms=5, full_size=[640, 480])
        config["focus"] = {"settle_ms": 20, "discard_frames": 0}
        config["job"].update(settle_s=0.2, warmup_max_s=5, light_warmup_ms=20)
        self.config_path = Path(work.name) / "node.yaml"
        self.config_path.write_text(yaml.safe_dump(config))

    def start_agent(self):
        agent = subprocess.Popen([sys.executable, "-m", "agent", "serve", "--config", str(self.config_path),
                                  "--serial", self.sim.path], cwd=support.ROOT, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(support.ROOT)})
        self.addCleanup(lambda: agent.poll() is None and agent.kill())
        started = time.monotonic()
        while True:
            try:
                client = mfdig_client.Client("127.0.0.1", self.port, timeout=10)
                break
            except OSError:
                self.assertIsNone(agent.poll(), "serve exited before it listened")
                self.assertLess(time.monotonic() - started, 5.0, "serve did not listen within 5 s")
                time.sleep(0.05)
        self.addCleanup(client.close)
        return agent, client

    def test_kill_mid_capture_and_restart(self):
        agent, client = self.start_agent()
        client.claim()
        job = {"schema": "mfdig.job/1", "job_id": "J-kill", "node_id": "sim",
               "tiles": tiles((20.0, 35.0, 50.0, 65.0, 80.0), (30.0, 50.0, 70.0)), "order": "as_listed",
               "focus": {"mode": "fixed", "z_start": 10.0}, "light": {"level": 128},
               "camera": {"payload": "raw", "exposure_us": 8000, "analogue_gain": 1.0, "colour_gains": [1.5, 1.5]},
               "limits": {"max_duration_s": 120, "max_pause_s": 60}}
        dataset_id = client.call("job.submit", job=json.dumps(job))[0]["dataset_id"]
        deadline = time.monotonic() + 30
        while client.call("job.status")[0]["job"]["tiles"]["captured"] < 3:
            self.assertLess(time.monotonic(), deadline, "three tiles")
            time.sleep(0.01)
        time.sleep(random.uniform(0, 0.1))      # anywhere in the next tile, a write included
        agent.send_signal(signal.SIGKILL)
        agent.wait(timeout=5)
        client.close()

        active = self.staging / "active" / dataset_id
        self.assertTrue(active.is_dir())
        records = [json.loads(line) for line in (active / "tiles.jsonl").read_text().splitlines()]
        self.assertGreaterEqual(len(records), 3, "every line written before the kill parses")
        for record in records:
            payload = (active / record["file"]).read_bytes()
            self.assertEqual((len(payload), hashlib.sha256(payload).hexdigest()), (record["bytes"], record["sha256"]))
        for path in (active / "tiles").iterdir():
            if not path.name.startswith(".mfdig-"):         # a temporary file has no final name
                self.assertEqual(path.stat().st_size, self.PAYLOAD, f"{path.name} complete under its final name")

        agent, client = self.start_agent()
        status = client.call("system.status")[0]
        self.assertEqual(status["relay"], {"on": False, "controller_connected": False}, "the relay starts off")
        self.assertIsNone(status["job"])
        self.assertFalse(active.exists())
        [listed] = client.call("dataset.list")[0]["datasets"]
        self.assertEqual((listed["dataset_id"], listed["where"], listed["state"]),
                         (dataset_id, "incomplete", "interrupted"))
        record = json.loads((self.staging / "incomplete" / dataset_id / "dataset.json").read_text())
        self.assertEqual(record["fault"]["code"], errors.INTERRUPTED)
        agent.send_signal(signal.SIGTERM)
        self.assertEqual(agent.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main()
