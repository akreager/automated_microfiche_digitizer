"""Wire framing for the command socket.

Each message is a 4-byte big-endian length, a UTF-8 JSON header of that
length and, when the header has "payload_bytes": N, exactly N raw bytes.
Requests never carry a payload; responses and events may.
"""

import json
import struct


PROTOCOL_VERSION = 1
LENGTH = struct.Struct(">I")


class ProtocolError(Exception):
    pass


def encode(header, payload=None):
    header = dict(header)
    if payload:
        header["payload_bytes"] = len(payload)
    body = json.dumps(header, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return LENGTH.pack(len(body)) + body + (payload or b"")


async def read_message(reader, max_header):
    """Read one request header. Raises asyncio.IncompleteReadError at EOF."""
    (size,) = LENGTH.unpack(await reader.readexactly(LENGTH.size))
    if size == 0 or size > max_header:
        raise ProtocolError(f"header length {size} is outside 1..{max_header}")
    body = await reader.readexactly(size)
    try:
        header = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ProtocolError(f"header is not UTF-8 JSON: {error}") from None
    if not isinstance(header, dict):
        raise ProtocolError("header must be a JSON object")
    if header.get("payload_bytes"):
        raise ProtocolError("requests must not carry a payload")
    return header
