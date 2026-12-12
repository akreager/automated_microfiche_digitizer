"""Firmware dialect interface.

A dialect turns semantic motion requests into controller lines and classifies
what the controller sends back. It never performs I/O. Only dialects contain
firmware-specific G-code; MotionController and the commands stay generic.

Units are millimetres and mm/min. Coordinates are machine coordinates.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import enum


class Kind(enum.Enum):
    OK = "ok"            # the in-flight line was accepted
    ERROR = "error"      # the in-flight line was rejected
    ALARM = "alarm"      # controller fault; position is no longer trusted
    RESET = "reset"      # controller restarted (boot banner)
    BUSY = "busy"        # keepalive while a long command runs
    STATUS = "status"    # realtime status report
    TEMPERATURE = "temperature"  # an unsolicited temperature report; never a reply
    INFO = "info"        # anything else, kept as reply text


@dataclass(frozen=True)
class Status:
    """A position report. state is None when the firmware has no state field."""

    state: str | None
    position: dict | None


def fmt(value):
    """Format a coordinate or feed with micrometre resolution."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


class Dialect(ABC):
    name = "base"
    # True when an error line replaces the ok (grbl). False when Marlin prints
    # an error and then still sends ok for the same line.
    error_terminates = False
    # A realtime query is written outside the line queue and answered by a
    # STATUS line instead of ok. Otherwise position_query is a normal line.
    realtime_position_query = False
    # Whether stop() keeps the controller's position trustworthy.
    stop_preserves_position = False
    # Whether the stop sequence also produces a later 'ok' on the line channel.
    stop_extra_ok = False

    @abstractmethod
    def init_sequence(self):
        """Lines sent once after connecting: units and distance mode."""

    @abstractmethod
    def home(self, axes):
        """Lines that home the given axes (a tuple of 'x', 'y', 'z')."""

    @abstractmethod
    def move_abs(self, target, feed):
        """Lines for an absolute machine-coordinate move to target {axis: mm}."""

    @abstractmethod
    def jog(self, axis, distance, feed):
        """Lines for a relative move of one axis."""

    @abstractmethod
    def completion_lines(self):
        """Lines whose ok means every earlier move has finished."""

    @abstractmethod
    def position_query(self):
        """A line (str) or a realtime request (bytes) that reports position."""

    @abstractmethod
    def parse_position(self, lines):
        """Return a Status from the reply to position_query, or None."""

    @abstractmethod
    def classify(self, line):
        """Return (Kind, detail) for one line from the controller."""

    @abstractmethod
    def stop_bytes(self):
        """Bytes written immediately, bypassing the queue, to stop motion."""

    def is_idle(self, status):
        return status.state is None or status.state == "Idle"

    def is_alarm(self, status):
        return status.state is not None and status.state.startswith("Alarm")

    def needs_hold_cancel(self, status):
        """True when stop left motion held and it must also be discarded."""
        return False

    def hold_complete(self, status):
        return True

    def hold_cancel_bytes(self):
        return None

    @abstractmethod
    def identify(self):
        """A line whose reply names the firmware."""

    def sync_marker(self, n):
        """(line, echo) for marker n: a line the firmware runs in order and
        answers with exactly echo before its ok. None when the dialect has no
        lost-reply recovery; the controller then keeps its plain timeouts."""
        return None

    def idempotent(self, line):
        """True when running the line twice has the same effect as once, so a
        line whose reply was lost may be resent."""
        return False

    def parse_identity(self, lines):
        return " ".join(lines) or None

    # Temperature input for the supervisor (DN-MFDIG-16 9.2). None where the
    # firmware has no light-bed sensor (grblHAL on HW2, Q4).

    def temperature_report(self, interval_s):
        """A line that makes the firmware report temperatures every interval_s
        (0 stops the reports), or None."""
        return None

    def temperature_query(self):
        """A line whose reply carries a temperature reading, or None."""
        return None

    def parse_temperature(self, line):
        """The light-bed reading (°C) in a report or a query's reply, or None."""
        return None

    def stepper_idle_timeout(self, seconds):
        """A line that sets the idle time after which the firmware drops the
        steppers' holding current (0: never), or None (DN-MFDIG-16 11)."""
        return None

    def set_output(self, name, state, outputs):
        """Resolve a named output state to lines through the config map."""
        output = outputs.get(name)
        lines = output.states.get(state) if output is not None else None
        return list(lines) if lines is not None else None

    def set_output_level(self, name, level, outputs):
        """Resolve a named output level (0-255) through the config's level template."""
        output = outputs.get(name)
        return output.lines_for_level(level) if output is not None else None
