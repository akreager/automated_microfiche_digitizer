"""Load and validate the capture node's YAML configuration.

Software defaults (timeouts, port numbers) are filled in here. Machine values
(soft limits, feeds, exposure) have no defaults: the config file must state
them, so an unmeasured number is never applied silently.
"""

from dataclasses import dataclass, field
import math
from pathlib import Path

import yaml


AXES = ("x", "y", "z")
DIALECTS = ("marlin", "grblhal")
CAMERA_BACKENDS = ("auto", "picamera2", "rpicam", "fake")
RELAY_BACKENDS = ("gpiod", "fake")
# Named machine positions. after_home: where a full motion.home ends.
POSITION_NAMES = ("after_home",)
# Marlin sends a busy keepalive every 2 s while a command runs (HOST_KEEPALIVE_FEATURE).
# A reply is lost only after at least two keepalives would have arrived.
KEEPALIVE_S = 2.0
REPLY_SILENCE_MIN_S = 2 * KEEPALIVE_S
# Output levels run 0-255, as Marlin's M355 P and M106 S do. 0 sends the off lines.
OUTPUT_LEVEL_MAX = 255
LEVEL_PLACEHOLDER = "{level}"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 5555
    auth_token: str | None = None
    max_header_bytes: int = 65536


@dataclass(frozen=True)
class Output:
    """One controller output: command lines per named state and, optionally,
    a template whose {level} is replaced by 1-255. With on_level set, the on
    state is the template filled with on_level."""
    states: dict
    level: tuple | None = None
    on_level: int | None = None

    def lines_for_level(self, level):
        if self.level is None:
            return None
        if level == 0:
            return list(self.states["off"])
        return _fill_level(self.level, level)


def _fill_level(template, level):
    return [line.replace(LEVEL_PLACEHOLDER, str(level)) for line in template]


@dataclass(frozen=True)
class ControllerConfig:
    dialect: str
    port: str
    baud: int
    outputs: dict
    connect_settle_s: float = 2.0
    command_timeout_s: float = 10.0
    motion_timeout_s: float = 120.0
    home_timeout_s: float = 180.0
    position_tolerance_mm: float = 0.02
    status_poll_s: float = 0.05
    # No ok and no keepalive for this long starts lost-reply recovery (Marlin).
    reply_silence_s: float = 5.0
    # A light-off not acknowledged in this time drops the relay.
    light_off_timeout_s: float = 10.0


@dataclass(frozen=True)
class RelayConfig:
    backend: str = "gpiod"
    chip: str = "gpiochip0"
    line: int = 22
    active_high: bool = False
    boot_delay_s: float = 3.0


@dataclass(frozen=True)
class FocusConfig:
    backlash_mm: float = 0.2
    settle_ms: int = 200
    discard_frames: int = 2


@dataclass(frozen=True)
class CameraConfig:
    backend: str = "auto"
    sensor_size: tuple = (4056, 3040)
    exposure_us: int | None = None
    analogue_gain: float | None = None
    colour_gains: tuple | None = None
    idle_timeout_s: float = 30.0
    default_roi_size: tuple = (512, 512)
    max_frames_per_capture: int = 12
    fake: dict = field(default_factory=dict)
    buffer_count: int = 2


@dataclass(frozen=True)
class NodeConfig:
    node_id: str
    server: ServerConfig
    controller: ControllerConfig
    limits: dict
    feeds: dict
    relay: RelayConfig
    focus: FocusConfig
    camera: CameraConfig
    staging_dir: Path
    positions: dict = field(default_factory=dict)
    source: str = "<memory>"


def _section(data, name, required=True):
    value = data.get(name)
    if value is None:
        if required:
            raise ConfigError(f"missing section '{name}'")
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"section '{name}' must be a mapping")
    return value


def _number(value, where, *, positive=False, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{where} must be a finite number")
    if positive and value <= 0:
        raise ConfigError(f"{where} must be greater than zero")
    if minimum is not None and value < minimum:
        raise ConfigError(f"{where} must be at least {minimum}")
    return value


def _unknown(section, allowed, where):
    extra = set(section) - set(allowed)
    if extra:
        raise ConfigError(f"unknown keys in {where}: {', '.join(sorted(extra))}")


def _build(cls, section, where, numbers=(), positive=()):
    names = cls.__dataclass_fields__
    _unknown(section, names, where)
    for key in numbers:
        if section.get(key) is not None:
            _number(section[key], f"{where}.{key}", positive=key in positive)
    return cls(**section)


def _output_lines(lines, where):
    if isinstance(lines, str):
        lines = [lines]
    if not isinstance(lines, list) or not all(isinstance(line, str) and line.strip() for line in lines):
        raise ConfigError(f"{where} must be a list of command lines")
    for line in lines:
        if "\n" in line or "\r" in line or not line.isascii():
            raise ConfigError(f"{where}: one printable ASCII line per entry")
    return list(lines)


def _outputs(raw):
    if not isinstance(raw, dict):
        raise ConfigError("controller.outputs must be a mapping")
    outputs = {}
    for name, entries in raw.items():
        where = f"controller.outputs.{name}"
        if not isinstance(entries, dict) or not entries:
            raise ConfigError(f"{where} must map states to command lists")
        entries = dict(entries)
        template = entries.pop("level", None)
        on_level = entries.pop("on_level", None)
        states = {}
        for state, lines in entries.items():
            if isinstance(state, bool):
                # YAML 1.1 reads bare on/off as booleans (TL-MFDIG-04 R1, finding 1).
                raise ConfigError(f"{where}: state {state!r} must be a quoted string, such as \"on\" or \"off\"")
            states[str(state)] = _output_lines(lines, f"{where}.{state}")
        if template is not None:
            template = _output_lines(template, f"{where}.level")
            if not any(LEVEL_PLACEHOLDER in line for line in template):
                raise ConfigError(f"{where}.level must contain {LEVEL_PLACEHOLDER}")
            if "off" not in states:
                raise ConfigError(f"{where}.level needs an \"off\" state, which level 0 sends")
            template = tuple(template)
        if on_level is not None:
            if template is None:
                raise ConfigError(f"{where}.on_level needs a level template")
            if "on" in states:
                raise ConfigError(f"{where}: give on_level or \"on\" lines, not both")
            if isinstance(on_level, bool) or not isinstance(on_level, int) or not 1 <= on_level <= OUTPUT_LEVEL_MAX:
                raise ConfigError(f"{where}.on_level must be an integer from 1 to {OUTPUT_LEVEL_MAX}")
            states["on"] = _fill_level(template, on_level)
        outputs[str(name)] = Output(states=states, level=template, on_level=on_level)
    return outputs


def from_dict(data, source="<memory>"):
    if not isinstance(data, dict):
        raise ConfigError("configuration must be a mapping")
    _unknown(data, ("node", "server", "controller", "limits", "feeds", "relay", "focus", "camera", "staging",
                    "positions"), "top level")

    node = _section(data, "node", required=False)
    node_id = str(node.get("id", "node"))
    if not node_id.isascii() or not node_id.replace("-", "").replace("_", "").isalnum():
        raise ConfigError("node.id must be an ASCII identifier")

    server = _build(ServerConfig, _section(data, "server", required=False), "server",
                    numbers=("port", "max_header_bytes"), positive=("max_header_bytes",))
    if not isinstance(server.port, int) or not 0 <= server.port <= 65535:
        raise ConfigError("server.port must be an integer port number (0 picks a free port)")
    if server.auth_token is not None and not isinstance(server.auth_token, str):
        raise ConfigError("server.auth_token must be a string")

    controller_raw = dict(_section(data, "controller"))
    for key in ("dialect", "port", "baud"):
        if key not in controller_raw:
            raise ConfigError(f"controller.{key} is required")
    if controller_raw["dialect"] not in DIALECTS:
        raise ConfigError(f"controller.dialect must be one of {', '.join(DIALECTS)}")
    controller_raw["outputs"] = _outputs(controller_raw.get("outputs", {}))
    controller = _build(
        ControllerConfig, controller_raw, "controller",
        numbers=("baud", "connect_settle_s", "command_timeout_s", "motion_timeout_s", "home_timeout_s",
                 "position_tolerance_mm", "status_poll_s", "reply_silence_s", "light_off_timeout_s"),
        positive=("baud", "command_timeout_s", "motion_timeout_s", "home_timeout_s",
                  "position_tolerance_mm", "status_poll_s", "reply_silence_s", "light_off_timeout_s"),
    )
    if controller.reply_silence_s < REPLY_SILENCE_MIN_S:
        raise ConfigError(f"controller.reply_silence_s must be at least {REPLY_SILENCE_MIN_S:g} s, "
                          f"twice Marlin's {KEEPALIVE_S:g} s keepalive")
    if controller.light_off_timeout_s <= controller.reply_silence_s + KEEPALIVE_S:
        raise ConfigError("controller.light_off_timeout_s must exceed controller.reply_silence_s "
                          f"+ {KEEPALIVE_S:g} s, so a lost-reply recovery can finish first")

    limits_raw = _section(data, "limits")
    _unknown(limits_raw, AXES, "limits")
    limits = {}
    for axis in AXES:
        bounds = limits_raw.get(axis)
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ConfigError(f"limits.{axis} must be [min, max] in mm")
        low, high = (_number(v, f"limits.{axis}") for v in bounds)
        if low >= high:
            raise ConfigError(f"limits.{axis}: min must be below max")
        limits[axis] = (float(low), float(high))

    feeds_raw = _section(data, "feeds")
    feed_keys = ("jog_xy", "jog_z", "move_xy", "move_z", "max_xy", "max_z")
    _unknown(feeds_raw, feed_keys, "feeds")
    feeds = {}
    for key in feed_keys:
        if key not in feeds_raw:
            raise ConfigError(f"feeds.{key} is required (mm/min)")
        feeds[key] = float(_number(feeds_raw[key], f"feeds.{key}", positive=True))
    for kind in ("xy", "z"):
        for use in ("jog", "move"):
            if feeds[f"{use}_{kind}"] > feeds[f"max_{kind}"]:
                raise ConfigError(f"feeds.{use}_{kind} exceeds feeds.max_{kind}")

    relay = _build(RelayConfig, _section(data, "relay", required=False), "relay",
                   numbers=("line", "boot_delay_s"))
    if relay.backend not in RELAY_BACKENDS:
        raise ConfigError(f"relay.backend must be one of {', '.join(RELAY_BACKENDS)}")
    if not isinstance(relay.active_high, bool):
        raise ConfigError("relay.active_high must be true or false")

    focus = _build(FocusConfig, _section(data, "focus", required=False), "focus",
                   numbers=("backlash_mm", "settle_ms", "discard_frames"))
    if focus.backlash_mm < 0 or focus.settle_ms < 0 or focus.discard_frames < 0:
        raise ConfigError("focus values must not be negative")

    camera_raw = dict(_section(data, "camera", required=False))
    for key in ("sensor_size", "colour_gains", "default_roi_size"):
        if camera_raw.get(key) is not None:
            camera_raw[key] = tuple(camera_raw[key])
    camera = _build(CameraConfig, camera_raw, "camera",
                    numbers=("exposure_us", "analogue_gain", "idle_timeout_s", "max_frames_per_capture"),
                    positive=("exposure_us", "analogue_gain", "idle_timeout_s", "max_frames_per_capture"))
    if type(camera.buffer_count) is not int or not 1 <= camera.buffer_count <= 4:
        raise ConfigError("camera.buffer_count must be an integer from 1 to 4")
    if camera.backend not in CAMERA_BACKENDS:
        raise ConfigError(f"camera.backend must be one of {', '.join(CAMERA_BACKENDS)}")
    if camera.colour_gains is not None and (
        len(camera.colour_gains) != 2 or not all(_number(g, "camera.colour_gains", positive=True) for g in camera.colour_gains)
    ):
        raise ConfigError("camera.colour_gains must be [red, blue]")
    for key in ("sensor_size", "default_roi_size"):
        size = getattr(camera, key)
        if len(size) != 2 or not all(isinstance(v, int) and v > 0 and v % 2 == 0 for v in size):
            raise ConfigError(f"camera.{key} must be two positive even integers")

    staging = _section(data, "staging", required=False)
    _unknown(staging, ("dir",), "staging")

    positions_raw = _section(data, "positions", required=False)
    _unknown(positions_raw, POSITION_NAMES, "positions")
    positions = {}
    for name, value in positions_raw.items():
        if value is None:
            continue
        if not isinstance(value, list) or len(value) != 3:
            raise ConfigError(f"positions.{name} must be [x, y, z] in mm")
        point = {axis: float(_number(v, f"positions.{name}")) for axis, v in zip(AXES, value)}
        for axis, v in point.items():
            low, high = limits[axis]
            if not low <= v <= high:
                raise ConfigError(f"positions.{name}: {axis.upper()}{v:g} is outside limits.{axis} [{low:g}, {high:g}]")
        positions[name] = point

    return NodeConfig(
        node_id=node_id,
        server=server,
        controller=controller,
        limits=limits,
        feeds=feeds,
        relay=relay,
        focus=focus,
        camera=camera,
        staging_dir=Path(staging.get("dir", "/captures")),
        positions=positions,
        source=source,
    )


def load(path):
    path = Path(path)
    with path.open(encoding="utf-8") as handle:
        return from_dict(yaml.safe_load(handle), source=str(path))
