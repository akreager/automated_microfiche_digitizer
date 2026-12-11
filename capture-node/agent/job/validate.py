"""job.submit's checks on the job file (DN-MFDIG-16 6.2, 6.3, 9.6).

check() covers what the file alone decides: schema, required fields, the
node ID, tiles and focus points inside the soft limits, focus sweeps inside
the calibrated focus window, the light level, the camera values and the
PWM rule. The command adds the checks on the node's state: a job already
running, a dataset staged for the same job, staging space, a latched fault
and the relay. Each refusal is JOB_REJECTED with a reason. Nothing moves
before every check passes.
"""

import json
import math

from .. import errors
from ..errors import CommandError
from ..nodeconfig import OUTPUT_LEVEL_MAX
from ..staging.datasets import valid_name
from .focus import Grid


SCHEMA = "mfdig.job"
MAJOR = 1
REQUIRED = ("schema", "job_id", "node_id", "tiles", "focus", "light", "camera", "limits")
MODES = ("fixed", "plane", "map", "per_tile")
PAYLOADS = ("raw", "y8")
SWEEP_KEYS = ("window_mm", "coarse_step_mm", "fine_mm", "step_mm")


def reject(reason, message, **details):
    raise CommandError(errors.JOB_REJECTED, message, reason=reason, **details)


def parse(job):
    """The job as an object, and the bytes job.json stores. Sent as text (a
    JSON string), it is stored byte-for-byte; sent as an object, it is stored
    as compact JSON of that object."""
    if isinstance(job, str):
        text = job.encode("utf-8")
        try:
            job = json.loads(job)
        except ValueError as error:
            reject("json", f"the job is not JSON: {error}")
    else:
        text = json.dumps(job, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if not isinstance(job, dict):
        reject("json", "the job must be a JSON object")
    return job, text


def _number(value, where, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        reject("invalid", f"{where} must be a finite number", field=where)
    if positive and value <= 0:
        reject("invalid", f"{where} must be greater than zero", field=where)
    return float(value)


def _within(config, x, y, what, **details):
    for axis, value in (("x", x), ("y", y)):
        low, high = config.limits[axis]
        if not low <= value <= high:
            reject("out_of_limits", f"{what}: {axis.upper()}{value:g} is outside limits.{axis} [{low:g}, {high:g}]",
                   **details)


def _schema(job):
    schema = job.get("schema")
    prefix = SCHEMA + "/"
    if not isinstance(schema, str) or not schema.startswith(prefix) or not schema[len(prefix):].isdigit():
        reject("schema", f"schema must be {SCHEMA}/<major>, got {schema!r}")
    if int(schema[len(prefix):]) != MAJOR:
        reject("schema", f"unknown job schema {schema}: this node reads {SCHEMA}/{MAJOR}")


def _tiles(job, config):
    tiles = job["tiles"]
    if not isinstance(tiles, list) or not tiles:
        reject("invalid", "tiles must be a non-empty list", field="tiles")
    seen = set()
    for index, tile in enumerate(tiles):
        where = f"tiles[{index}]"
        if not isinstance(tile, dict):
            reject("invalid", f"{where} must be an object", field=where)
        tile_id = tile.get("tile_id")
        if not valid_name(tile_id):
            reject("invalid", f"{where}.tile_id must be a name of letters, digits, '.', '_' or '-'", field=where)
        if tile_id in seen:
            reject("invalid", f"tile_id {tile_id} is not unique", tile_id=tile_id)
        seen.add(tile_id)
        x, y = (_number(tile.get(axis), f"{where}.{axis}") for axis in ("x", "y"))
        _within(config, x, y, f"tile {tile_id}", tile_id=tile_id)


def _focus(job, config):
    focus = job["focus"]
    if not isinstance(focus, dict):
        reject("invalid", "focus must be an object", field="focus")
    mode = focus.get("mode")
    if mode not in MODES:
        reject("invalid", f"focus.mode must be one of {', '.join(MODES)}", field="focus.mode")
    z_start = _number(focus.get("z_start"), "focus.z_start")
    window = config.calibration["focus_window_mm"].value
    low, high = z_start, z_start
    if mode != "fixed":
        for key in SWEEP_KEYS:
            _number(focus.get(key), f"focus.{key}", positive=True)
        if focus["step_mm"] > focus["fine_mm"] or focus["coarse_step_mm"] > focus["window_mm"]:
            reject("invalid", "focus steps must not exceed their sweeps", field="focus")
        low, high = z_start - focus["window_mm"] / 2, z_start + focus["window_mm"] / 2
    if low < window[0] - 1e-9 or high > window[1] + 1e-9:
        reject("focus_window", f"focus Z {low:g}..{high:g} mm leaves the calibrated focus window "
                               f"{window[0]:g}..{window[1]:g} mm (calibration.focus_window_mm)",
               focus_mm=[round(low, 4), round(high, 4)], window_mm=list(window))
    below = low - config.focus.backlash_mm
    if below < config.limits["z"][0]:
        reject("out_of_limits", f"the approach from below reaches Z{below:g}, under limits.z")
    roi = focus.get("roi")
    if roi is not None and (not isinstance(roi, list) or len(roi) != 4
                            or not all(isinstance(v, int) and not isinstance(v, bool) for v in roi)):
        reject("invalid", "focus.roi must be null or [x, y, w, h] in sensor pixels", field="focus.roi")
    if mode in ("plane", "map"):
        points = focus.get("points_xy")
        if not isinstance(points, list) or not all(isinstance(p, list) and len(p) == 2 for p in points):
            reject("invalid", "focus.points_xy must be a list of [x, y]", field="focus.points_xy")
        points = [(_number(x, "focus.points_xy"), _number(y, "focus.points_xy")) for x, y in points]
        for x, y in points:
            _within(config, x, y, f"focus point [{x:g}, {y:g}]", point=[x, y])
        if mode == "plane" and (len(points) < 3 or abs(_area(points)) < 1e-9):
            reject("focus_grid", "a plane needs at least three focus points not on one line")
        if mode == "map":
            try:
                grid = Grid.from_points(points)
            except ValueError as error:
                reject("focus_grid", str(error))
            outside = [tile["tile_id"] for tile in job["tiles"] if not grid.covers(tile["x"], tile["y"])]
            if outside:
                reject("focus_grid", f"{len(outside)} tiles lie outside the focus map's grid", tiles=outside[:10])


def _area(points):
    """Twice the largest triangle's area: zero when every point is on one line."""
    (x0, y0), rest = points[0], points[1:]
    return max((abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0))
                for i, (x1, y1) in enumerate(rest) for x2, y2 in rest[i + 1:]), default=0.0)


def _light(job):
    light = job["light"]
    level = light.get("level") if isinstance(light, dict) else None
    if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= OUTPUT_LEVEL_MAX:
        reject("invalid", f"light.level must be an integer from 1 to {OUTPUT_LEVEL_MAX}", field="light.level")


def _camera(job, config):
    camera = job["camera"]
    if not isinstance(camera, dict):
        reject("invalid", "camera must be an object", field="camera")
    if camera.get("payload") not in PAYLOADS:
        reject("invalid", f"camera.payload must be one of {', '.join(PAYLOADS)}", field="camera.payload")
    exposure = _number(camera.get("exposure_us"), "camera.exposure_us", positive=True)
    _number(camera.get("analogue_gain"), "camera.analogue_gain", positive=True)
    gains = camera.get("colour_gains")
    if not isinstance(gains, list) or len(gains) != 2:
        reject("invalid", "camera.colour_gains must be [red, blue]", field="camera.colour_gains")
    for gain in gains:
        _number(gain, "camera.colour_gains", positive=True)
    period = config.illumination.pwm_period_us
    if period is not None:
        line = config.calibration.get("line_time_us")
        tolerance = float(line.value) if line is not None else 0.0
        periods = max(round(exposure / period), 1)
        if abs(exposure - periods * period) > tolerance:
            reject("pwm", f"exposure {exposure:g} us is not within one line time ({tolerance:g} us) of a whole "
                          f"number of {period:g} us PWM periods (DN-MFDIG-16 9.6)",
                   nearest_us=round(periods * period, 1))


def _limits(job):
    limits = job["limits"]
    if not isinstance(limits, dict):
        reject("invalid", "limits must be an object", field="limits")
    for key in ("max_duration_s", "max_pause_s"):
        _number(limits.get(key), f"limits.{key}", positive=True)


def check(job, config):
    """The checks on the job file. Raises JOB_REJECTED with a reason."""
    _schema(job)
    missing = [key for key in REQUIRED if job.get(key) is None]
    if missing:
        reject("missing_field", f"the job needs {', '.join(missing)}", fields=missing)
    if job["node_id"] != config.node_id:
        reject("node_id", f"the job is for node {job['node_id']!r}; this is {config.node_id!r}")
    if not valid_name(job["job_id"]):
        reject("invalid", "job_id must be a name of letters, digits, '.', '_' or '-'", field="job_id")
    if job.get("order", "as_listed") != "as_listed":
        reject("invalid", "order must be as_listed in mfdig.job/1", field="order")
    _tiles(job, config)
    _focus(job, config)
    _light(job)
    _camera(job, config)
    _limits(job)
