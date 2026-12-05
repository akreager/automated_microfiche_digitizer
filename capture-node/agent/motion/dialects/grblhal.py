"""grblHAL dialect for HW2 (DN-MFDIG-11). Unqualified: written against the
grblHAL protocol documentation and the test simulator, not a built board.

Moves use G53 so targets are machine coordinates regardless of any work
offset. Status reports may carry MPos or WPos depending on $10; WPos is
converted with the most recent WCO. The agent never writes $ settings.
"""

from .base import Dialect, Kind, Status, fmt


JOG_CANCEL = b"\x85"
FEED_HOLD = b"!"
SOFT_RESET = b"\x18"
STATUS_QUERY = b"?"


class GrblHalDialect(Dialect):
    name = "grblhal"
    error_terminates = True
    realtime_position_query = True
    # Jog cancel and feed hold decelerate under planner control.
    stop_preserves_position = True
    stop_extra_ok = False

    def __init__(self):
        self._wco = None

    def init_sequence(self):
        # Moves restate G21/G90 themselves. Sending modal lines while the
        # controller is in its power-up homing alarm would be rejected (error:9).
        return []

    def home(self, axes):
        if set(axes) == {"x", "y", "z"}:
            return ["$H"]
        return [f"$H{axis.upper()}" for axis in axes]

    def move_abs(self, target, feed):
        words = " ".join(f"{axis.upper()}{fmt(value)}" for axis, value in target.items())
        return [f"G21 G90 G53 G1 {words} F{fmt(feed)}"]

    def jog(self, axis, distance, feed):
        return [f"$J=G21 G91 {axis.upper()}{fmt(distance)} F{fmt(feed)}"]

    def completion_lines(self):
        # G4 is synchronous: its ok arrives after the planner buffer empties.
        return ["G4 P0"]

    def position_query(self):
        return STATUS_QUERY

    def parse_position(self, lines):
        for line in lines:
            line = line.strip()
            if not (line.startswith("<") and line.endswith(">")):
                continue
            fields = line[1:-1].split("|")
            state = fields[0]
            values = {}
            for item in fields[1:]:
                key, _, raw = item.partition(":")
                values[key] = raw
            if "WCO" in values:
                self._wco = self._triple(values["WCO"])
            if "MPos" in values:
                return Status(state, self._triple(values["MPos"]))
            if "WPos" in values and self._wco is not None:
                work = self._triple(values["WPos"])
                return Status(state, {axis: work[axis] + self._wco[axis] for axis in work})
            return Status(state, None)
        return None

    @staticmethod
    def _triple(raw):
        parts = [float(value) for value in raw.split(",")]
        return dict(zip(("x", "y", "z"), parts[:3]))

    def classify(self, line):
        lower = line.lower()
        if lower == "ok":
            return Kind.OK, None
        if lower.startswith("error:"):
            return Kind.ERROR, line
        if lower.startswith("alarm:"):
            return Kind.ALARM, line
        if lower.startswith("grbl"):
            return Kind.RESET, line
        if line.startswith("<") and line.endswith(">"):
            return Kind.STATUS, line
        return Kind.INFO, line

    def stop_bytes(self):
        # Jog cancel ends a $J move. Feed hold stops any other move; that hold
        # is then discarded with a soft reset once it has come to rest.
        return JOG_CANCEL + FEED_HOLD

    def needs_hold_cancel(self, status):
        return status.state is not None and status.state.startswith("Hold")

    def hold_complete(self, status):
        return status.state == "Hold:0"

    def hold_cancel_bytes(self):
        return SOFT_RESET

    def is_idle(self, status):
        return status.state == "Idle"

    def identify(self):
        return "$I"

    def parse_identity(self, lines):
        for line in lines:
            if line.startswith("[VER:"):
                return "grblHAL " + line[5:].rstrip("]").rstrip(":")
        return None
