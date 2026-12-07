"""Marlin 2.1 dialect, as built for HW1 (DN-MFDIG-14).

Marlin parses one command per line, so modes are sent as separate lines.
Stopping relies on EMERGENCY_PARSER, which HW1's build enables: M410 is acted
on as soon as it arrives instead of waiting behind M400.
"""

import re

from .base import Dialect, Kind, Status, fmt


_POSITION = re.compile(r"\b([XYZ]):\s*(-?\d+(?:\.\d+)?)")

# Lost-reply recovery (TL-MFDIG-04 finding 13). M118 prints its text in queue
# order, so its echo proves every earlier line has run.
SYNC_PREFIX = "MFDIGSYNC"
# Safe to run twice: barriers, reports and mode lines, sent bare.
_IDEMPOTENT_BARE = frozenset(("M400", "M114", "M105", "M115", "G90"))
# Outputs and report intervals, with any arguments.
_IDEMPOTENT_ANY = frozenset(("M355", "M106", "M107", "M155"))


class MarlinDialect(Dialect):
    name = "marlin"
    error_terminates = False
    realtime_position_query = False
    # M410 stops the steppers without deceleration. Steps may be lost.
    stop_preserves_position = False
    # With EMERGENCY_PARSER, M410 acts immediately and is also queued, which
    # produces one more ok once the queue reaches it.
    stop_extra_ok = True

    def init_sequence(self):
        return ["G21", "G90"]

    def home(self, axes):
        if set(axes) == {"x", "y", "z"}:
            return ["G28"]
        return ["G28 " + " ".join(axis.upper() for axis in axes)]

    def move_abs(self, target, feed):
        words = " ".join(f"{axis.upper()}{fmt(value)}" for axis, value in target.items())
        # Restate absolute mode on every move so a failed jog cannot leave G91 active.
        return ["G90", f"G1 {words} F{fmt(feed)}"]

    def jog(self, axis, distance, feed):
        return ["G91", f"G1 {axis.upper()}{fmt(distance)} F{fmt(feed)}", "G90"]

    def completion_lines(self):
        return ["M400"]

    def position_query(self):
        # After M400 the planner is empty, so M114 reports where the steppers are.
        return "M114"

    def parse_position(self, lines):
        for line in lines:
            head = line.split(" Count", 1)[0]
            found = {axis.lower(): float(value) for axis, value in _POSITION.findall(head)}
            if set(found) >= {"x", "y", "z"}:
                return Status(state=None, position={axis: found[axis] for axis in ("x", "y", "z")})
        return None

    def classify(self, line):
        lower = line.lower()
        if lower == "ok" or lower.startswith("ok "):
            return Kind.OK, None
        if lower.startswith(("echo:busy:", "busy:")):
            return Kind.BUSY, line
        if lower.startswith("!!") or "printer halted" in lower or "kill() called" in lower:
            return Kind.ALARM, line
        if lower.startswith("error:"):
            return Kind.ERROR, line[6:].strip() or line
        if lower.startswith("echo:unknown command"):
            return Kind.ERROR, line[5:].strip()
        if lower.startswith(("resend:", "rs ")):
            return Kind.ERROR, line
        if lower == "start":
            return Kind.RESET, line
        return Kind.INFO, line

    def stop_bytes(self):
        return b"M410\n"

    def identify(self):
        return "M115"

    def parse_identity(self, lines):
        for line in lines:
            if line.startswith("FIRMWARE_NAME:"):
                return line.split(" SOURCE_CODE_URL", 1)[0][len("FIRMWARE_NAME:"):].strip()
        return None

    def sync_marker(self, n):
        text = f"{SYNC_PREFIX}{n}"
        return f"M118 {text}", text

    def idempotent(self, line):
        words = line.split()
        if not words:
            return False
        if len(words) == 1 and words[0] in _IDEMPOTENT_BARE:
            return True
        return words[0] in _IDEMPOTENT_ANY
