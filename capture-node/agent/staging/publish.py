"""Atomic, exclusive publication of staged files, and the helpers the
dataset writer (datasets.py) shares."""

import os
from pathlib import Path
import tempfile


MODE = 0o644            # world-readable, so a non-root account can pull the files
TEMP_PREFIX = ".mfdig-"  # a temporary file: never a final name, never pulled


def write_temp(directory, data, drop_cache=False):
    """Write data (any object that supports the buffer protocol) to a new
    temporary file in directory and sync it. With drop_cache, the page cache
    for it is dropped after the sync and before the close (CS-15 R5). Returns
    the temporary path."""
    fd, temp = tempfile.mkstemp(dir=directory, prefix=TEMP_PREFIX, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), MODE)
            handle.write(memoryview(data).cast("B"))
            handle.flush()
            os.fsync(handle.fileno())
            if drop_cache:
                os.posix_fadvise(handle.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return temp


def place(temp, final, replace=False):
    """Give a synced temporary file its final name. Without replace, a hard
    link, which fails if the name exists: nothing is overwritten. The
    temporary name is gone afterwards either way."""
    try:
        if replace:
            os.replace(temp, final)
        else:
            os.link(temp, final)
    finally:
        Path(temp).unlink(missing_ok=True)


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(entries):
    """Write each (path, data) pair: all of them, or none.

    Each file is written to a temporary name in its own directory, synced,
    then hard-linked to its final name. A link fails if the name exists, so
    nothing is overwritten. If any link fails, the files this call already
    published are removed, and the error is raised. data is any object that
    supports the buffer protocol.
    """
    temps = []
    published = []
    try:
        for path, data in entries:
            temps.append(write_temp(Path(path).parent, data))
        for (path, _), temp in zip(entries, temps):
            os.link(temp, path)
            published.append(Path(path))
        for directory in {path.parent for path in published}:
            sync_directory(directory)
    except BaseException:
        for path in published:
            path.unlink(missing_ok=True)
        raise
    finally:
        for temp in temps:
            Path(temp).unlink(missing_ok=True)
    return published
