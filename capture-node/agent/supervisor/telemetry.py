"""telemetry.jsonl: every node event while a job runs (DN-MFDIG-16 7.2, 9).

One JSON object per line, written whole and flushed, so every line written
before a crash parses: thermal reports, light and blower changes, power and
alarm events, and the controller's lost_reply events.
"""

import json
import time

from .. import clock


class TelemetryLog:
    def __init__(self, path):
        self.path = path
        self._file = open(path, "a", encoding="utf-8")

    def __call__(self, name, data):
        line = json.dumps({"t": time.time(), "boot_ns": clock.now_ns(), "event": name, "data": data},
                          separators=(",", ":"), default=str)
        self._file.write(line + "\n")
        self._file.flush()

    def close(self):
        self._file.close()
