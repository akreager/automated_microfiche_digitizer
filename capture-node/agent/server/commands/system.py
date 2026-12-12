import platform
import time

from ... import __version__ as AGENT_VERSION
from .. import protocol, registry
from ..registry import command


@command("system.ping", control=False)
async def ping(ctx):
    """Liveness check. Returns the node's Unix time."""
    return {"pong": True, "t": time.time()}


@command("system.info", control=False)
async def info(ctx):
    """Agent, protocol, controller dialect and firmware, and camera sensor."""
    try:
        from importlib.metadata import version

        picamera2 = version("picamera2")
    except Exception:
        picamera2 = None
    camera = ctx.camera.status()
    return {
        "node_id": ctx.config.node_id,
        "agent_version": AGENT_VERSION,
        "protocol_version": protocol.PROTOCOL_VERSION,
        "python": platform.python_version(),
        "config": ctx.config.source,
        "dialect": ctx.motion.dialect.name,
        "firmware": ctx.motion.firmware,
        "camera_backend": camera["backend"],
        "picamera2": picamera2,
        "sensor_size": camera["sensor_size"],
        "limits_mm": {axis: list(bounds) for axis, bounds in ctx.config.limits.items()},
    }


@command("system.status", control=False)
async def status(ctx):
    """Relay, controller, homed axes, latched fault, camera mode and session."""
    result = ctx.node.status()
    result["session"] = {
        "claimed": ctx.server.controller is not None,
        "you_control": ctx.is_controller,
    }
    return result


@command("system.list_commands", control=False)
async def list_commands(ctx):
    """Every registered command with its params, preconditions, locks and doc."""
    return {"commands": [registry.describe(cmd) for _, cmd in sorted(registry.REGISTRY.items())]}
