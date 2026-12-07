"""Structured errors returned to command-socket clients."""


class CommandError(Exception):
    """A failure with a stable machine-readable code.

    Codes are part of the wire protocol. Add new codes rather than changing
    the meaning of existing ones.
    """

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_wire(self):
        error = {"code": self.code, "message": self.message}
        if self.details:
            error["details"] = self.details
        return error


# Request and session errors
BAD_REQUEST = "BAD_REQUEST"
UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
INVALID_PARAMS = "INVALID_PARAMS"
NOT_CONTROLLER = "NOT_CONTROLLER"
SESSION_HELD = "SESSION_HELD"
AUTH_FAILED = "AUTH_FAILED"

# Machine state errors
RELAY_OFF = "RELAY_OFF"
CONTROLLER_NOT_READY = "CONTROLLER_NOT_READY"
NOT_HOMED = "NOT_HOMED"
FAULTED = "FAULTED"
OUT_OF_LIMITS = "OUT_OF_LIMITS"
STOPPED = "STOPPED"
TIMEOUT = "TIMEOUT"
CONTROLLER_ERROR = "CONTROLLER_ERROR"
POSITION_MISMATCH = "POSITION_MISMATCH"
DISCONNECTED = "DISCONNECTED"
UNKNOWN_OUTPUT = "UNKNOWN_OUTPUT"
LOST_REPLY = "LOST_REPLY"                  # a reply was lost and the line's outcome is unknown
LIGHT_OFF_TIMEOUT = "LIGHT_OFF_TIMEOUT"    # light-off not acknowledged; the relay was dropped
THERMAL_SENSOR = "THERMAL_SENSOR"          # no TH0 reading: light off, then the relay dropped
THERMAL_RUNAWAY = "THERMAL_RUNAWAY"        # runaway or ceiling: the relay was dropped

# Camera and storage errors
CAMERA_ERROR = "CAMERA_ERROR"
CAMERA_NOT_CONFIGURED = "CAMERA_NOT_CONFIGURED"
FILE_EXISTS = "FILE_EXISTS"

INTERNAL = "INTERNAL"
