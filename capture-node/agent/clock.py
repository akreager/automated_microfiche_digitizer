"""The one clock used to order motion and camera events.

libcamera reports SensorTimestamp against CLOCK_BOOTTIME. Motion acknowledgements
use the same clock, so the node can prove a frame was exposed after settling.
"""

from datetime import datetime, timezone
import time


def now_ns():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def wall_from_ns(timestamp_ns):
    """Convert a CLOCK_BOOTTIME timestamp to Unix time in seconds."""
    return time.time() - (now_ns() - timestamp_ns) / 1e9


def stamp(timestamp_ns):
    """A CLOCK_BOOTTIME instant as a tile-record time: UTC and boot-time ns."""
    if timestamp_ns is None:
        return None
    utc = datetime.fromtimestamp(wall_from_ns(timestamp_ns), timezone.utc)
    return {"utc": utc.isoformat(timespec="microseconds").replace("+00:00", "Z"), "boottime_ns": timestamp_ns}
