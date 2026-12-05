"""Small synchronous client for the capture-node command socket.

Used by mfdig-cli.py, hw-smoke.py and the tests. Needs only the standard
library; the focus helpers need NumPy.
"""

import json
import os
import socket
import struct


LENGTH = struct.Struct(">I")


class NodeError(Exception):
    def __init__(self, error):
        super().__init__(f"{error.get('code')}: {error.get('message')}")
        self.code = error.get("code")
        self.message = error.get("message")
        self.details = error.get("details", {})


class Client:
    def __init__(self, host, port=5555, timeout=120.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.events = []
        self._next_id = 1

    def close(self):
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _recv_exact(self, size):
        chunks = bytearray()
        while len(chunks) < size:
            chunk = self.sock.recv(min(size - len(chunks), 1 << 20))
            if not chunk:
                raise ConnectionError("node closed the connection")
            chunks += chunk
        return bytes(chunks)

    def read_message(self):
        (size,) = LENGTH.unpack(self._recv_exact(LENGTH.size))
        header = json.loads(self._recv_exact(size))
        payload = self._recv_exact(header["payload_bytes"]) if header.get("payload_bytes") else b""
        return header, payload

    def send(self, cmd, **params):
        request_id = self._next_id
        self._next_id += 1
        body = json.dumps({"id": request_id, "cmd": cmd, "params": params}).encode()
        self.sock.sendall(LENGTH.pack(len(body)) + body)
        return request_id

    def wait(self, request_id):
        while True:
            header, payload = self.read_message()
            if "event" in header:
                self.events.append(header)
                continue
            if header.get("id") != request_id:
                continue
            if not header.get("ok"):
                raise NodeError(header.get("error", {}))
            return header.get("result"), payload

    def call(self, cmd, **params):
        """Send one command and return (result, payload bytes)."""
        return self.wait(self.send(cmd, **params))

    def claim(self, token=None):
        token = token if token is not None else os.environ.get("MFDIG_TOKEN")
        return self.call("session.claim", **({"token": token} if token else {}))


def to_array(result, payload):
    import numpy as np

    channels = 3 if result["format"] == "rgb888" else 1
    shape = (result["height"], result["width"], channels) if channels == 3 else (result["height"], result["width"])
    return np.frombuffer(payload, dtype=np.uint8).reshape(shape)


def focus_score(image):
    """Variance of the 4-neighbour Laplacian of a luma image."""
    import numpy as np

    luma = image.astype(np.float64)
    if luma.ndim == 3:
        luma = luma @ np.array([0.299, 0.587, 0.114])
    lap = (4 * luma[1:-1, 1:-1] - luma[:-2, 1:-1] - luma[2:, 1:-1] - luma[1:-1, :-2] - luma[1:-1, 2:])
    return float(lap.var())


def parabola_peak(zs, scores, half_width=2):
    """Fit a parabola around the best sample. Returns the vertex Z or None."""
    import numpy as np

    if len(zs) < 3:
        return None
    best = int(np.argmax(scores))
    low = max(0, best - half_width)
    high = min(len(zs), best + half_width + 1)
    if high - low < 3:
        return None
    a, b, _ = np.polyfit(zs[low:high], scores[low:high], 2)
    if a >= 0:
        return None
    vertex = -b / (2 * a)
    if not min(zs[low:high]) <= vertex <= max(zs[low:high]):
        return None
    return float(vertex)
