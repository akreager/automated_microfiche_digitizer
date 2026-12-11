"""Startup smoke test: `python3 -m agent serve` as the image runs it.

The agent runs in its own process against the fake Marlin and the fake
camera (config/offline-sim.yaml, on a free port), answers system.status, and
shuts down cleanly on SIGTERM, the way `docker stop` ends it.
"""

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import yaml

import support
import mfdig_client


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class ServeSmokeTest(unittest.TestCase):
    def test_serve_answers_status_and_stops_on_sigterm(self):
        sim = support.simulator("marlin")
        self.addCleanup(sim.close)
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        config = yaml.safe_load((support.ROOT / "config" / "offline-sim.yaml").read_text())
        port = free_port()
        config["server"]["port"] = port
        config["staging"]["dir"] = work.name
        path = Path(work.name) / "node.yaml"
        path.write_text(yaml.safe_dump(config))

        started = time.monotonic()
        agent = subprocess.Popen([sys.executable, "-m", "agent", "serve", "--config", str(path), "--serial", sim.path],
                                 cwd=support.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 env={**os.environ, "PYTHONPATH": str(support.ROOT)})
        self.addCleanup(lambda: agent.poll() is None and agent.kill())
        client = None
        while client is None:
            try:
                client = mfdig_client.Client("127.0.0.1", port, timeout=5)
            except OSError:
                self.assertIsNone(agent.poll(), "serve exited before it listened")
                self.assertLess(time.monotonic() - started, 4.0, "serve did not listen within 4 s")
                time.sleep(0.05)
        try:
            status, _ = client.call("system.status")
        finally:
            client.close()
        self.assertEqual(status["node_id"], "sim")
        self.assertEqual(status["relay"], {"on": False, "controller_connected": False}, "the relay starts off")

        agent.send_signal(signal.SIGTERM)
        output, _ = agent.communicate(timeout=4)
        self.assertEqual(agent.returncode, 0, output)
        self.assertIn("shutting down: relay off, camera closed", output)
        self.assertLess(time.monotonic() - started, 5.0)

    def test_sigterm_with_a_client_connected(self):
        # wait_closed() waits for open connections since Python 3.12: the
        # server must close them first, or shutdown never drops the relay.
        sim = support.simulator("marlin")
        self.addCleanup(sim.close)
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        config = yaml.safe_load((support.ROOT / "config" / "offline-sim.yaml").read_text())
        port = free_port()
        config["server"]["port"] = port
        config["staging"]["dir"] = work.name
        path = Path(work.name) / "node.yaml"
        path.write_text(yaml.safe_dump(config))
        agent = subprocess.Popen([sys.executable, "-m", "agent", "serve", "--config", str(path), "--serial", sim.path],
                                 cwd=support.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 env={**os.environ, "PYTHONPATH": str(support.ROOT)})
        self.addCleanup(lambda: agent.poll() is None and agent.kill())
        started = time.monotonic()
        while True:
            try:
                client = mfdig_client.Client("127.0.0.1", port, timeout=5)
                break
            except OSError:
                self.assertIsNone(agent.poll(), "serve exited before it listened")
                self.assertLess(time.monotonic() - started, 4.0, "serve did not listen within 4 s")
                time.sleep(0.05)
        self.addCleanup(client.close)
        client.claim()
        client.call("relay.on")
        agent.send_signal(signal.SIGTERM)
        output, _ = agent.communicate(timeout=4)
        self.assertEqual(agent.returncode, 0, output)
        self.assertIn("relay de-energized (shutdown)", output)


if __name__ == "__main__":
    unittest.main()
