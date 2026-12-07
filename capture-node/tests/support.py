"""Shared fixtures: test config, simulators and an in-thread command server."""

import asyncio
import dataclasses
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "tools", Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from agent import nodeconfig  # noqa: E402
from agent.camera.manager import CameraManager  # noqa: E402
from agent.server.node import Node  # noqa: E402
from agent.server.socket_server import CommandServer  # noqa: E402
from fake_grblhal import FakeGrblHal  # noqa: E402
from fake_marlin import FakeMarlin  # noqa: E402
import mfdig_client  # noqa: E402


OUTPUTS = {
    "marlin": {"backlight": {"level": ["M355 S1 P{level}"], "on_level": 128, "off": ["M355 S0"]}},
    "grblhal": {"backlight": {"on": ["M64 P0"], "off": ["M65 P0"]}},
}
# What io.backlight on sends with OUTPUTS.
BACKLIGHT_ON = {"marlin": ["M355 S1 P128"], "grblhal": ["M64 P0"]}
PEAK_Z = 5.0
# HW1's reply timing scaled by 1/10, so lost-reply tests run quickly with the
# same ratios: Marlin's 2 s keepalive, reply_silence_s 5 s, light_off_timeout_s
# 10 s. The loader's floors are for real Marlin, so config() sets the scaled
# values after validation.
KEEPALIVE_S = 0.2
REPLY_SILENCE_S = 0.5
LIGHT_OFF_TIMEOUT_S = 1.0


def config(dialect, port, staging_dir="/tmp", **sections):
    data = {
        "node": {"id": "test"},
        "server": {"host": "127.0.0.1", "port": 0},
        "controller": {
            "dialect": dialect, "port": port, "baud": 115200, "outputs": OUTPUTS[dialect],
            "connect_settle_s": 0.05, "command_timeout_s": 2.0, "motion_timeout_s": 20.0,
            "home_timeout_s": 10.0, "status_poll_s": 0.01,
        },
        "limits": {"x": [0, 100], "y": [0, 100], "z": [0, 20]},
        "feeds": {"jog_xy": 6000, "jog_z": 600, "move_xy": 6000, "move_z": 600, "max_xy": 12000, "max_z": 600},
        "relay": {"backend": "fake", "boot_delay_s": 0},
        "focus": {"backlash_mm": 0.2, "settle_ms": 50, "discard_frames": 1},
        "camera": {
            "backend": "fake", "exposure_us": 2000, "analogue_gain": 1.0, "colour_gains": [1.5, 1.5],
            "idle_timeout_s": 5,
            "fake": {"peak_z": PEAK_Z, "blur_per_mm": 25.0, "frame_ms": 10, "full_size": [64, 48]},
        },
        "staging": {"dir": str(staging_dir)},
    }
    for name, values in sections.items():
        data[name] = {**data.get(name, {}), **values}
    loaded = nodeconfig.from_dict(data)
    timing = {"reply_silence_s": REPLY_SILENCE_S, "light_off_timeout_s": LIGHT_OFF_TIMEOUT_S}
    timing = {key: value for key, value in timing.items() if key not in sections.get("controller", {})}
    return dataclasses.replace(loaded, controller=dataclasses.replace(loaded.controller, **timing))


def simulator(dialect, **options):
    if dialect == "marlin":
        options.setdefault("keepalive_s", KEEPALIVE_S)
    device = (FakeMarlin if dialect == "marlin" else FakeGrblHal)(**options)
    device.start()
    return device


class ServerHarness:
    """Runs a Node and CommandServer on their own event loop thread."""

    def __init__(self, node_config, z_source=None):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.node_config = node_config
        self.z_source = z_source
        self.run(self._start())

    def run(self, coroutine, timeout=30):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout)

    async def _start(self):
        camera = CameraManager(self.node_config, z_source=self.z_source)
        self.node = Node(self.node_config, camera=camera)
        self.server = CommandServer(self.node)
        await self.server.start()
        self.port = self.server.port

    async def _stop(self):
        await self.server.close()
        await self.node.shutdown()

    def client(self):
        return mfdig_client.Client("127.0.0.1", self.port, timeout=30)

    def close(self):
        try:
            self.run(self._stop())
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.thread.join(timeout=5)
            self.loop.close()
