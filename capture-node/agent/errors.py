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
FOCUS_FAILED = "FOCUS_FAILED"            # a focus sweep found no peak inside its window
STAGING_ERROR = "STAGING_ERROR"          # a dataset file could not be written (disk full, I/O error)

# Jobs and datasets (DN-MFDIG-16 6.3, 8, 10, 11)
JOB_REJECTED = "JOB_REJECTED"            # job.submit failed validation; details.reason names the rule
JOB_ACTIVE = "JOB_ACTIVE"                # a job owns motion and the camera until it ends
JOB_STATE = "JOB_STATE"                  # no job, or not in a state that allows the command
ABORTED = "ABORTED"                      # job.abort (in the job's fault)
TIME_BUDGET = "TIME_BUDGET"              # the job ran past limits.max_duration_s (in the job's fault)
PAUSE_TIMEOUT = "PAUSE_TIMEOUT"          # a pause outlasted its limit (in the job's fault)
INTERRUPTED = "INTERRUPTED"              # the agent stopped mid-job (in dataset.json)
DATASET_UNKNOWN = "DATASET_UNKNOWN"
DATASET_NOT_READY = "DATASET_NOT_READY"  # in active/ or incomplete/: never acknowledged
ACK_MISMATCH = "ACK_MISMATCH"            # sums_sha256 differs: nothing deleted

INTERNAL = "INTERNAL"
