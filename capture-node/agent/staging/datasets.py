"""Scan-job datasets on the node: the layout, writing, listing and acks
(DN-MFDIG-16 7, 8).

  <staging>/active/<dataset_id>/       being written; never pulled
  <staging>/ready/<dataset_id>/        complete; the server pulls from here
  <staging>/incomplete/<dataset_id>/   failed or interrupted; never acknowledged
  <staging>/acks.jsonl                 one line per acknowledged dataset

Every payload goes to a temporary name, is synced, then renamed, so a final
name always holds complete bytes. The rename from active/ to ready/, after
SHA256SUMS is written and synced, is the completion signal. JSON-lines files
are written a whole line at a time and synced, so a crash leaves every
earlier line readable. Nothing here deletes a dataset except an ack whose
hash matches.
"""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import threading

from .. import errors
from ..errors import CommandError
from .publish import MODE, TEMP_PREFIX, place, sync_directory, write_temp


ACTIVE, READY, INCOMPLETE = "active", "ready", "incomplete"
ACKS = "acks.jsonl"
SUMS = "SHA256SUMS"
RECORD = "dataset.json"
TILES = "tiles"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dataset_id_for(job_id, now=None):
    """Sortable and unique per submit: the UTC start, then the job's ID."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{job_id}"


def valid_name(name):
    return isinstance(name, str) and NAME.fullmatch(name) is not None


def _write_synced(final, data, replace=False, drop_cache=False):
    """Write data under a temporary name beside final, sync it, then give it
    the final name (without replace, only if that name is free) and sync the
    directory."""
    place(write_temp(final.parent, data, drop_cache), final, replace)
    sync_directory(final.parent)


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_record(directory):
    try:
        with open(directory / RECORD, encoding="utf-8") as handle:
            record = json.load(handle)
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def _size(directory):
    total = files = 0
    for path in directory.rglob("*"):
        if path.is_file():
            total += path.stat().st_size
            files += 1
    return total, files


class JsonLines:
    """An append-only JSON-lines file: one whole line per record, synced."""

    def __init__(self, path):
        self.path = path
        self._file = open(path, "a", encoding="utf-8")
        os.chmod(path, MODE)

    def append(self, record):
        self._file.write(json.dumps(record, separators=(",", ":"), default=str) + "\n")
        self._file.flush()
        os.fsync(self._file.fileno())

    def close(self):
        if not self._file.closed:
            self._file.close()


class Dataset:
    """One dataset being written in active/ (DN-MFDIG-16 7.2)."""

    def __init__(self, staging, dataset_id, record):
        self.staging = staging
        self.id = dataset_id
        self.dir = staging.root / ACTIVE / dataset_id
        self.record = record
        self.where = ACTIVE
        self._lines = {}
        self._tile_sums = {}     # tile file -> sha256, so SHA256SUMS need not read them back

    @classmethod
    def create(cls, staging, dataset_id, job_text, record):
        """Make active/<dataset_id>/ with job.json (the job byte-for-byte) and
        the first dataset.json."""
        staging.ensure()
        dataset = cls(staging, dataset_id, record)
        dataset.dir.mkdir()
        (dataset.dir / TILES).mkdir()
        _write_synced(dataset.dir / "job.json", job_text)
        dataset.write_record()
        sync_directory(dataset.dir.parent)
        return dataset

    @property
    def telemetry_path(self):
        return self.dir / "telemetry.jsonl"

    def write_record(self):
        text = json.dumps(self.record, indent=2, default=str) + "\n"
        _write_synced(self.dir / RECORD, text.encode("utf-8"), replace=True)

    def append(self, name, entry):
        """Append one record to tiles.jsonl or focus.jsonl."""
        lines = self._lines.get(name)
        if lines is None:
            lines = self._lines[name] = JsonLines(self.dir / name)
        lines.append(entry)

    def write_tile(self, tile_id, extension, data):
        """Write one payload (7.3): temporary name, synced, then renamed. The
        page cache for it is dropped after the sync (CS-15 R5): the Pi needs
        that memory for the camera, and the bytes are not read again here."""
        view = memoryview(data).cast("B")
        digest = hashlib.sha256(view).hexdigest()
        final = self.dir / TILES / f"{tile_id}{extension}"
        _write_synced(final, view, drop_cache=True)
        name = f"{TILES}/{final.name}"
        self._tile_sums[name] = digest
        return {"file": name, "bytes": len(view), "sha256": digest}

    def close(self):
        for lines in self._lines.values():
            lines.close()

    def _sums(self):
        names = sorted(path.relative_to(self.dir).as_posix() for path in self.dir.rglob("*")
                       if path.is_file() and path.name != SUMS and not path.name.startswith(TEMP_PREFIX))
        lines = [f"{self._tile_sums.get(name) or _sha256_file(self.dir / name)}  {name}\n" for name in names]
        return "".join(lines).encode("utf-8")

    def finish(self):
        """SHA256SUMS of every other file, synced, then the rename to ready/.
        Returns the SHA-256 of SHA256SUMS, which dataset.ack must quote."""
        self.close()
        self.write_record()
        sums = self._sums()
        _write_synced(self.dir / SUMS, sums)
        target = self.staging.root / READY / self.id
        os.rename(self.dir, target)
        sync_directory(target.parent)
        sync_directory(self.dir.parent)
        self.dir, self.where = target, READY
        return hashlib.sha256(sums).hexdigest()

    def fail(self):
        """Move to incomplete/, kept for diagnosis and never acknowledged. The
        move happens even if dataset.json cannot be rewritten (a full disk)."""
        self.close()
        try:
            self.write_record()
        except OSError:
            pass
        self.dir, self.where = self.staging.move_to_incomplete(self.dir), INCOMPLETE


class Staging:
    """ready/ and incomplete/ for dataset.list and dataset.ack. Those two run
    in worker threads, since an ack deletes gigabytes; the lock keeps a
    listing out of a dataset that an ack is deleting."""

    def __init__(self, root):
        self.root = Path(root)
        self._lock = threading.Lock()

    def ensure(self):
        for name in (ACTIVE, READY, INCOMPLETE):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def _datasets(self, where):
        directory = self.root / where
        if not directory.is_dir():
            return []
        return sorted(path for path in directory.iterdir() if path.is_dir() and not path.name.startswith("."))

    def move_to_incomplete(self, directory):
        target = self.root / INCOMPLETE / directory.name
        target.parent.mkdir(parents=True, exist_ok=True)
        os.rename(directory, target)
        sync_directory(target.parent)
        sync_directory(directory.parent)
        return target

    def recover(self):
        """At agent start: every dataset left in active/ moves to incomplete/
        with state interrupted (DN-MFDIG-16 11, 12). Returns their IDs."""
        moved = []
        for directory in self._datasets(ACTIVE):
            record = _read_record(directory) or {"schema": "mfdig.dataset/1", "dataset_id": directory.name}
            record.update(state="interrupted", ended_utc=utc_now(),
                          fault={"code": errors.INTERRUPTED, "message": "the agent stopped while the dataset was in active/"})
            text = json.dumps(record, indent=2, default=str) + "\n"
            _write_synced(directory / RECORD, text.encode("utf-8"), replace=True)
            self.move_to_incomplete(directory)
            moved.append(directory.name)
        return moved

    def find_job(self, job_id):
        """A dataset in active/ or ready/ for this job_id, as (where, dataset_id)."""
        for where in (ACTIVE, READY):
            for directory in self._datasets(where):
                if _read_record(directory).get("job_id") == job_id:
                    return where, directory.name
        return None

    def free_bytes(self):
        path = self.root
        while not path.exists():
            path = path.parent
        return shutil.disk_usage(path).free

    def list(self):
        """Datasets in ready/ and incomplete/ (DN-MFDIG-16 8, step 1)."""
        with self._lock:
            return self._list()

    def _list(self):
        entries = []
        for where in (READY, INCOMPLETE):
            for directory in self._datasets(where):
                record = _read_record(directory)
                size, files = _size(directory)
                entry = {"dataset_id": directory.name, "where": where, "state": record.get("state"),
                         "job_id": record.get("job_id"), "bytes": size, "files": files}
                if where == READY and (directory / SUMS).is_file():
                    entry["sums_sha256"] = _sha256_file(directory / SUMS)
                entries.append(entry)
        return entries

    def ack(self, dataset_id, sums_sha256):
        """DN-MFDIG-16 8, step 6: check the hash of SHA256SUMS, log the ack,
        then delete the dataset. A mismatch is refused and nothing is deleted."""
        with self._lock:
            return self._ack(dataset_id, sums_sha256)

    def _ack(self, dataset_id, sums_sha256):
        if not valid_name(dataset_id):
            raise CommandError(errors.INVALID_PARAMS, "dataset_id is not a dataset name", param="dataset_id")
        if (self.root / INCOMPLETE / dataset_id).is_dir():
            raise CommandError(errors.DATASET_NOT_READY, "datasets in incomplete/ are never acknowledged; "
                               "the operator removes them after diagnosis", dataset_id=dataset_id)
        if (self.root / ACTIVE / dataset_id).is_dir():
            raise CommandError(errors.DATASET_NOT_READY, "the dataset is still being written",
                               dataset_id=dataset_id)
        directory = self.root / READY / dataset_id
        if not (directory / SUMS).is_file():
            raise CommandError(errors.DATASET_UNKNOWN, f"no dataset {dataset_id} in ready/", dataset_id=dataset_id)
        actual = _sha256_file(directory / SUMS)
        if not isinstance(sums_sha256, str) or actual != sums_sha256.lower():
            raise CommandError(errors.ACK_MISMATCH, "sums_sha256 does not match this node's SHA256SUMS; "
                               "nothing was deleted", dataset_id=dataset_id, expected=actual)
        record = _read_record(directory)
        size, files = _size(directory)
        entry = {"dataset_id": dataset_id, "job_id": record.get("job_id"), "sums_sha256": actual,
                 "bytes": size, "files": files, "acked_utc": utc_now()}
        acks = JsonLines(self.root / ACKS)
        try:
            acks.append(entry)
        finally:
            acks.close()
        shutil.rmtree(directory)
        sync_directory(directory.parent)
        return entry
