"""Shared pty plumbing and motion model for the controller simulators."""

from contextlib import contextmanager
import math
import os
import pty
import select
import threading
import time
import tty


class Motion:
    """Straight-line moves at the commanded feed, queued like a planner."""

    def __init__(self, time_scale=1.0):
        self.time_scale = time_scale
        self.position = {"x": 0.0, "y": 0.0, "z": 0.0}
        self.segments = []  # (start_time, end_time, start_pos, end_pos)
        self.lock = threading.RLock()

    def now(self):
        return time.monotonic()

    def _settle_segments(self, now):
        while self.segments and self.segments[0][1] <= now:
            self.position = dict(self.segments[0][3])
            self.segments.pop(0)

    def queue(self, target, feed_mm_min, duration_s=None):
        with self.lock:
            now = self.now()
            self._settle_segments(now)
            start_pos = dict(self.segments[-1][3]) if self.segments else dict(self.position)
            start_time = max(now, self.segments[-1][1]) if self.segments else now
            end_pos = dict(start_pos)
            end_pos.update(target)
            if duration_s is None:
                distance = math.dist(start_pos.values(), end_pos.values())
                duration_s = distance / (feed_mm_min / 60.0) if feed_mm_min else 0.0
            duration_s *= self.time_scale
            self.segments.append((start_time, start_time + duration_s, start_pos, end_pos))

    def current(self):
        with self.lock:
            now = self.now()
            self._settle_segments(now)
            if not self.segments:
                return dict(self.position)
            start, end, a, b = self.segments[0]
            if now <= start:
                return dict(a)
            fraction = (now - start) / (end - start) if end > start else 1.0
            return {axis: a[axis] + (b[axis] - a[axis]) * fraction for axis in a}

    def planned(self):
        with self.lock:
            return dict(self.segments[-1][3]) if self.segments else dict(self.position)

    def busy(self):
        with self.lock:
            self._settle_segments(self.now())
            return bool(self.segments)

    def quickstop(self):
        with self.lock:
            self.position = self.current()
            self.segments.clear()


class PtyDevice(threading.Thread):
    """A pty whose slave end the agent opens as its serial port."""

    def __init__(self):
        super().__init__(daemon=True)
        self.master, self.slave = pty.openpty()
        tty.setraw(self.slave)
        self.path = os.ttyname(self.slave)
        self.running = True
        self.received = []
        self.writes = []          # every os.write to the agent, in order
        self._out_lock = threading.Lock()
        self._buffer = b""
        self._held = None

    def write_line(self, text):
        data = (text + "\n").encode("ascii")
        if self._held is not None:
            self._held.append(data)
        else:
            self._write(data)

    def _write(self, data):
        with self._out_lock:
            try:
                os.write(self.master, data)
                self.writes.append(data)
            except OSError:
                pass

    @contextmanager
    def coalesced(self):
        """Send every line written inside the block in one os.write, so the
        agent reads them together."""
        self._held = []
        try:
            yield
        finally:
            held, self._held = self._held, None
            if held:
                self._write(b"".join(held))

    def run(self):
        while self.running:
            try:
                ready, _, _ = select.select([self.master], [], [], 0.02)
            except (OSError, ValueError):
                return
            if ready:
                try:
                    data = os.read(self.master, 4096)
                except OSError:
                    return
                self.on_bytes(data)
            self.tick()

    def on_bytes(self, data):
        for byte in data:
            if self.realtime(bytes([byte])):
                continue
            if byte == 0x0A:
                line = self._buffer.decode("ascii", errors="replace").strip()
                self._buffer = b""
                if line:
                    self.received.append(line)
                    self.on_line(line)
            elif byte != 0x0D:
                self._buffer += bytes([byte])

    def realtime(self, byte):
        return False

    def on_line(self, line):
        raise NotImplementedError

    def tick(self):
        pass

    def close(self):
        self.running = False
        self.join(timeout=1)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass
