"""Atomic, exclusive publication of staged files."""

import os
from pathlib import Path
import tempfile


MODE = 0o644   # world-readable, so a non-root account can pull the files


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
            path = Path(path)
            fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".mfdig-", suffix=".tmp")
            temps.append(temp)
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), MODE)
                handle.write(memoryview(data).cast("B"))
                handle.flush()
                os.fsync(handle.fileno())
        for (path, _), temp in zip(entries, temps):
            os.link(temp, path)
            published.append(Path(path))
        for directory in {path.parent for path in published}:
            _sync_directory(directory)
    except BaseException:
        for path in published:
            path.unlink(missing_ok=True)
        raise
    finally:
        for temp in temps:
            Path(temp).unlink(missing_ok=True)
    return published


def _sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
