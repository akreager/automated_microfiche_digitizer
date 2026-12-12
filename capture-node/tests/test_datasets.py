"""Staging and datasets on the node (DN-MFDIG-16 7, 8; TP-MFDIG-05 JO-14,
JO-15 at the module level). The job-level tests are in test_job.py."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the agent on sys.path)
from agent import errors
from agent.errors import CommandError
from agent.staging import datasets as staging
from agent.staging.datasets import Dataset, Staging


JOB_TEXT = b'{"schema": "mfdig.job/1",  "job_id": "J1"}\n'


class StagingTestCase(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name) / "captures"
        self.staging = Staging(self.root)

    def dataset(self, job_id="J1", dataset_id=None):
        dataset_id = dataset_id or staging.dataset_id_for(job_id)
        record = {"schema": "mfdig.dataset/1", "dataset_id": dataset_id, "job_id": job_id, "state": "preparing"}
        return Dataset.create(self.staging, dataset_id, JOB_TEXT, record)

    def staged(self, dataset_id="D1", tiles=2):
        dataset = self.dataset(dataset_id=dataset_id)
        for n in range(tiles):
            written = dataset.write_tile(f"r000c00{n}", ".raw", bytes([n]) * 1000)
            dataset.append("tiles.jsonl", {"tile_id": f"r000c00{n}", **written})
        dataset.record["state"] = "staged"
        return dataset, dataset.finish()


class DatasetTests(StagingTestCase):
    def test_layout_and_completion_signal(self):
        dataset = self.dataset(dataset_id="D1")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["active", "incomplete", "ready"])
        self.assertEqual((dataset.dir / "job.json").read_bytes(), JOB_TEXT, "job.json is byte-for-byte")
        self.assertEqual(json.loads((dataset.dir / "dataset.json").read_text())["state"], "preparing")
        dataset.append("focus.jsonl", {"sweep": 1})
        written = dataset.write_tile("r000c000", ".raw", b"\x01\x02" * 500)
        self.assertEqual(written, {"file": "tiles/r000c000.raw", "bytes": 1000,
                                   "sha256": hashlib.sha256(b"\x01\x02" * 500).hexdigest()})
        dataset.append("tiles.jsonl", {"tile_id": "r000c000", **written})
        self.assertEqual(list(self.root.glob("ready/*")), [], "nothing in ready/ before the rename")
        dataset.record["state"] = "staged"
        sums_sha256 = dataset.finish()
        ready = self.root / "ready" / "D1"
        self.assertEqual(dataset.dir, ready)
        self.assertFalse((self.root / "active" / "D1").exists())
        sums = (ready / "SHA256SUMS").read_text()
        self.assertEqual(sums_sha256, hashlib.sha256(sums.encode()).hexdigest())
        self.assertEqual([line.split("  ")[1] for line in sums.splitlines()],
                         ["dataset.json", "focus.jsonl", "job.json", "tiles.jsonl", "tiles/r000c000.raw"])
        self.assertEqual(json.loads((ready / "dataset.json").read_text())["state"], "staged")
        self.assertEqual(list(ready.rglob(".mfdig-*")), [], "no temporary file left")
        for path in ready.rglob("*"):
            if path.is_file():
                self.assertEqual(path.stat().st_mode & 0o777, 0o644, path)
        if shutil.which("sha256sum"):
            check = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=ready, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)

    def test_tile_page_cache_is_dropped_after_its_sync(self):
        # CS-15 R5: after each tile is synced and before it is closed,
        # posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED). Not for the small files.
        calls = []
        real_fsync, real_fadvise = os.fsync, os.posix_fadvise

        def fsync(fd):
            calls.append(("fsync", fd, os.fstat(fd).st_size))
            return real_fsync(fd)

        def fadvise(fd, offset, length, advice):
            calls.append(("fadvise", fd, os.fstat(fd).st_size, offset, length, advice))
            return real_fadvise(fd, offset, length, advice)

        dataset = self.dataset()
        with mock.patch("os.fsync", fsync), mock.patch("os.posix_fadvise", fadvise):
            for n, size in enumerate((1000, 2500)):
                calls.clear()
                dataset.write_tile(f"t{n}", ".raw", b"x" * size)
                advised = [call for call in calls if call[0] == "fadvise"]
                self.assertEqual(len(advised), 1)
                _, fd, written, offset, length, advice = advised[0]
                self.assertEqual((written, offset, length, advice), (size, 0, 0, os.POSIX_FADV_DONTNEED))
                synced = calls.index(("fsync", fd, size))
                self.assertLess(synced, calls.index(advised[0]), "synced first")
                with self.assertRaises(OSError):
                    os.fstat(fd)        # closed when write_tile returns
            calls.clear()
            dataset.write_record()
            dataset.append("tiles.jsonl", {"tile_id": "t0"})
            self.assertEqual([call for call in calls if call[0] == "fadvise"], [])

    def test_a_tile_name_is_never_overwritten(self):
        dataset = self.dataset()
        dataset.write_tile("t0", ".raw", b"first")
        with self.assertRaises(FileExistsError):
            dataset.write_tile("t0", ".raw", b"second")
        self.assertEqual((dataset.dir / "tiles" / "t0.raw").read_bytes(), b"first")
        self.assertEqual(list((dataset.dir / "tiles").glob(".mfdig-*")), [])

    def test_a_failed_write_leaves_no_final_name(self):
        dataset = self.dataset()
        with mock.patch("os.fsync", side_effect=OSError(28, "No space left on device")), \
                self.assertRaises(OSError):
            dataset.write_tile("t0", ".raw", b"x" * 100)
        self.assertEqual(list((dataset.dir / "tiles").iterdir()), [])

    def test_fail_moves_to_incomplete(self):
        dataset = self.dataset(dataset_id="D2")
        dataset.append("tiles.jsonl", {"tile_id": "t0"})
        dataset.record.update(state="failed", fault={"code": "CAMERA_ERROR"})
        dataset.fail()
        self.assertEqual(dataset.dir, self.root / "incomplete" / "D2")
        self.assertEqual(json.loads((dataset.dir / "dataset.json").read_text())["fault"]["code"], "CAMERA_ERROR")
        self.assertFalse((dataset.dir / "SHA256SUMS").exists())


class RecoverTests(StagingTestCase):
    def test_active_moves_to_incomplete_as_interrupted(self):
        # JO-14 at the module level: what the agent finds at start.
        dataset = self.dataset(dataset_id="D3")
        for n in range(3):
            dataset.append("tiles.jsonl", {"tile_id": f"t{n}", "seq": n})
        (self.root / "active" / "torn").mkdir()          # no dataset.json at all
        self.assertEqual(Staging(self.root).recover(), ["D3", "torn"])
        self.assertEqual(list((self.root / "active").iterdir()), [])
        moved = self.root / "incomplete" / "D3"
        record = json.loads((moved / "dataset.json").read_text())
        self.assertEqual((record["state"], record["fault"]["code"], record["job_id"]),
                         ("interrupted", errors.INTERRUPTED, "J1"))
        lines = (moved / "tiles.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line)["seq"] for line in lines], [0, 1, 2])
        self.assertEqual(json.loads((self.root / "incomplete" / "torn" / "dataset.json").read_text())["state"],
                         "interrupted")
        self.assertEqual(Staging(self.root / "absent").recover(), [], "no staging directory yet")


class ListAndAckTests(StagingTestCase):
    def test_list(self):
        _, sums = self.staged("D4")
        broken = self.dataset(dataset_id="D5")
        broken.record["state"] = "failed"
        broken.fail()
        self.dataset(dataset_id="D6")           # still in active/: not listed
        entries = {entry["dataset_id"]: entry for entry in self.staging.list()}
        self.assertEqual(sorted(entries), ["D4", "D5"])
        self.assertEqual((entries["D4"]["where"], entries["D4"]["state"], entries["D4"]["sums_sha256"]),
                         ("ready", "staged", sums))
        self.assertEqual(entries["D4"]["files"], 6)
        self.assertGreater(entries["D4"]["bytes"], 2000)
        self.assertEqual((entries["D5"]["where"], entries["D5"]["state"]), ("incomplete", "failed"))
        self.assertNotIn("sums_sha256", entries["D5"])
        self.assertEqual(self.staging.find_job("J1"), ("active", "D6"))

    def assertRefused(self, code, dataset_id, sums):
        with self.assertRaises(CommandError) as caught:
            self.staging.ack(dataset_id, sums)
        self.assertEqual(caught.exception.code, code)

    def test_ack(self):
        # JO-15 (a) to (c) at the module level.
        dataset, sums = self.staged("D7")
        self.assertRefused(errors.ACK_MISMATCH, "D7", "0" * 64)
        self.assertRefused(errors.ACK_MISMATCH, "D7", sums[:-1])
        self.assertTrue(dataset.dir.is_dir(), "a mismatch deletes nothing")
        self.assertFalse((self.root / "acks.jsonl").exists())
        entry = self.staging.ack("D7", sums.upper())
        self.assertFalse(dataset.dir.exists())
        [line] = (self.root / "acks.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(line), entry)
        self.assertEqual((entry["dataset_id"], entry["job_id"], entry["sums_sha256"]), ("D7", "J1", sums))
        self.assertRefused(errors.DATASET_UNKNOWN, "D7", sums)

    def test_only_ready_datasets_are_acknowledged(self):
        failed = self.dataset(dataset_id="D8")
        failed.fail()
        self.assertRefused(errors.DATASET_NOT_READY, "D8", "0" * 64)
        self.dataset(dataset_id="D9")
        self.assertRefused(errors.DATASET_NOT_READY, "D9", "0" * 64)
        self.assertRefused(errors.INVALID_PARAMS, "../ready", "0" * 64)
        self.assertTrue((self.root / "incomplete" / "D8").is_dir())
        self.assertTrue((self.root / "active" / "D9").is_dir())


if __name__ == "__main__":
    unittest.main()
