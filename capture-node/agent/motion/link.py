"""Non-blocking serial transport driven by the asyncio event loop."""

import asyncio
import logging
import os
import termios

import serial


log = logging.getLogger("mfdig.serial")

MAX_LINE = 8192


class SerialLink:
    """Reads lines from a serial port and writes raw bytes.

    on_line(str) receives each complete line without its terminator.
    on_lost(str) is called once if the port fails or closes underneath us.
    """

    def __init__(self, on_line, on_lost):
        self._on_line = on_line
        self._on_lost = on_lost
        self._port = None
        self._pending = b""
        self._loop = None

    def open(self, path, baud):
        self._loop = asyncio.get_running_loop()
        self._port = serial.Serial(path, baud, timeout=0, write_timeout=2, exclusive=True)
        self._loop.add_reader(self._port.fileno(), self._readable)

    @property
    def is_open(self):
        return self._port is not None

    def discard_input(self):
        if self._port is not None:
            self._port.reset_input_buffer()
            self._pending = b""

    def write(self, data):
        if self._port is None:
            raise OSError("serial port is closed")
        try:
            written = self._port.write(data)
            self._port.flush()
        except termios.error as error:
            # flush() is tcdrain(), whose error is not an OSError: EIO when the
            # port goes away mid-write.
            raise OSError(*error.args) from error
        if written != len(data):
            raise OSError("incomplete serial write")

    def close(self):
        port, self._port = self._port, None
        if port is None:
            return
        try:
            self._loop.remove_reader(port.fileno())
        except (ValueError, OSError):
            pass
        port.close()

    def _readable(self):
        try:
            data = os.read(self._port.fileno(), 4096)
        except OSError as error:
            self._lost(f"serial read failed: {error}")
            return
        if not data:
            self._lost("serial port closed")
            return
        *lines, self._pending = (self._pending + data).split(b"\n")
        if len(self._pending) > MAX_LINE:
            self._pending = b""
            log.warning("discarded an unterminated controller line over %d bytes", MAX_LINE)
        for raw in lines:
            line = raw.decode("ascii", errors="replace").strip()
            if line:
                self._on_line(line)

    def _lost(self, reason):
        self.close()
        self._on_lost(reason)
