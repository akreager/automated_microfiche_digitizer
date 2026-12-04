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


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 5555
    auth_token: str | None = None
    max_header_bytes: int = 65536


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


def _outputs(raw):
    if not isinstance(raw, dict):
        raise ConfigError("controller.outputs must be a mapping")
    outputs = {}
    for name, states in raw.items():
        if not isinstance(states, dict) or not states:
            raise ConfigError(f"controller.outputs.{name} must map states to command lists")
        outputs[name] = {}
        for state, lines in states.items():
            if isinstance(lines, str):
                lines = [lines]
            if not isinstance(lines, list) or not all(isinstance(line, str) and line.strip() for line in lines):
                raise ConfigError(f"controller.outputs.{name}.{state} must be a list of command lines")
            for line in lines:
                if "\n" in line or "\r" in line or not line.isascii():
                    raise ConfigError(f"controller.outputs.{name}.{state}: one printable ASCII line per entry")
            outputs[name][str(state)] = list(lines)
    return outputs


def from_dict(data, source="<memory>"):
    if not isinstance(data, dict):
        raise ConfigError("configuration must be a mapping")
    _unknown(data, ("node", "server", "controller", "limits", "feeds", "relay", "focus", "camera", "staging"), "top level")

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
                 "position_tolerance_mm", "status_poll_s"),
        positive=("baud", "command_timeout_s", "motion_timeout_s", "home_timeout_s",
                  "position_tolerance_mm", "status_poll_s"),
    )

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
        source=source,
    )


def load(path):
    path = Path(path)
    with path.open(encoding="utf-8") as handle:
        return from_dict(yaml.safe_load(handle), source=str(path))
