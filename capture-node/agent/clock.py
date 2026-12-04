"""The one clock used to order motion and camera events.

libcamera reports SensorTimestamp against CLOCK_BOOTTIME. Motion acknowledgements
use the same clock, so the node can prove a frame was exposed after settling.
"""

import time


def now_ns():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def wall_from_ns(timestamp_ns):
    """Convert a CLOCK_BOOTTIME timestamp to Unix time in seconds."""
    return time.time() - (now_ns() - timestamp_ns) / 1e9
