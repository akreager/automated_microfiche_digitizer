"""Command socket: framing, errors, sessions, preconditions, payloads and the
disconnect watchdog, against both controller simulators."""

import hashlib
import json
import socket
import struct
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

import support
from agent.server import commands, registry
from mfdig_client import NodeError


class ServerContract:
    dialect = None
    extra = {'camera': {'buffer_count': 1}}

    def setUp(self):
        self.sim = support.simulator(self.dialect)
        self.addCleanup(self.sim.close)
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.staging = Path(staging.name)
        self.harness = support.ServerHarness(
            support.config(self.dialect, self.sim.path, staging_dir=self.staging, **self.extra),
            z_source=lambda: self.sim.motion.current()["z"],
        )
        self.addCleanup(self.harness.close)
        self.client = self.harness.client()
        self.addCleanup(self.client.close)

    def assertCode(self, code, cmd, **params):
        with self.assertRaises(NodeError) as caught:
            self.client.call(cmd, **params)
        self.assertEqual(caught.exception.code, code, caught.exception)
        return caught.exception

    def power_and_home(self):
        self.client.claim()
        self.client.call("relay.on")
        self.client.call("motion.home")

    # ------------------------------------------------------------- framing

    def test_home_reports_after_home(self):
        self.client.claim()
        self.client.call("relay.on")
        result, _ = self.client.call("motion.home")
        self.assertIsNone(result["after_home"], "the test config sets no positions.after_home")
        result, _ = self.client.call("motion.home", axes=["Z"], after_home=False)
        self.assertIsNone(result["after_home"])

    def test_bad_frames_are_rejected(self):
        raw = socket.create_connection(("127.0.0.1", self.harness.port), timeout=5)
        self.addCleanup(raw.close)
        raw.sendall(struct.pack(">I", 5) + b"nope!")
        (size,) = struct.unpack(">I", raw.recv(4))
        header = json.loads(raw.recv(size))
        self.assertFalse(header["ok"])
        self.assertEqual(header["error"]["code"], "BAD_REQUEST")
        self.assertEqual(raw.recv(1), b"", "connection should close after a framing error")

    def test_request_errors(self):
        self.assertCode("UNKNOWN_COMMAND", "motion.teleport")
        self.client.claim()
        self.assertCode("INVALID_PARAMS", "motion.jog", axis="Q", distance=1)
        self.assertCode("INVALID_PARAMS", "motion.jog", axis="Z")
        self.assertCode("INVALID_PARAMS", "motion.jog", axis="Z", distance=1, speed=3)
        self.assertCode("INVALID_PARAMS", "still.roi", roi=[1, 2, 3])

    # ------------------------------------------------------------- sessions

    def test_one_controlling_client(self):
        self.assertCode("NOT_CONTROLLER", "relay.on")
        self.client.claim()
        other = self.harness.client()
        self.addCleanup(other.close)
        with self.assertRaises(NodeError) as caught:
            other.claim()
        self.assertEqual(caught.exception.code, "SESSION_HELD")
        self.assertTrue(other.call("system.ping")[0]["pong"])
        self.assertFalse(other.call("system.status")[0]["session"]["you_control"])
        with self.assertRaises(NodeError):
            other.call("relay.on")
        self.client.call("session.release")
        self.assertTrue(other.claim()[0]["controller"])

    def test_session_freed_on_disconnect(self):
        self.client.claim()
        self.client.close()
        other = self.harness.client()
        self.addCleanup(other.close)
        for _ in range(50):
            try:
                other.claim()
                break
            except NodeError:
                time.sleep(0.02)
        self.assertTrue(other.call("system.status")[0]["session"]["you_control"])

    # -------------------------------------------------------- preconditions

    def test_motion_refused_with_relay_off_or_unhomed(self):
        self.client.claim()
        self.assertCode("RELAY_OFF", "motion.home")
        self.assertCode("RELAY_OFF", "motion.jog", axis="Z", distance=1)
        self.assertCode("RELAY_OFF", "focus.step", z=5)
        self.assertEqual(self.sim.received, [], "a refused command reached the controller")
        self.client.call("relay.on")
        events = [e["event"] for e in self.client.events]
        self.assertIn("relay", events)
        before = list(self.sim.received)
        self.assertCode("NOT_HOMED", "motion.jog", axis="Z", distance=1)
        self.assertCode("NOT_HOMED", "focus.step", z=5)
        self.assertEqual(self.sim.received, before)
        self.client.call("relay.off")
        self.assertFalse(self.client.call("relay.status")[0]["on"])

    def test_motion_round_trip(self):
        self.power_and_home()
        result, _ = self.client.call("motion.move", z=2.0)
        self.assertTrue(result["complete"])
        self.assertAlmostEqual(result["position"]["z"], 2.0, places=2)
        result, _ = self.client.call("motion.jog", axis="Z", distance=-0.5)
        self.assertAlmostEqual(result["position"]["z"], 1.5, places=2)
        self.assertCode("OUT_OF_LIMITS", "motion.move", z=99)
        result, _ = self.client.call("motion.position")
        self.assertTrue(result["confirmed"])
        result, _ = self.client.call("io.backlight", state="on")
        self.assertEqual(result["sent"], support.BACKLIGHT_ON[self.dialect])

    # ---------------------------------------------------------------- stills

    def test_roi_payload_sizes_and_alignment(self):
        self.assertCode("NOT_CONTROLLER", "still.roi")
        self.client.claim()
        result, payload = self.client.call("still.roi")  # relay off: nothing can move
        self.assertEqual((result["width"], result["height"], result["format"]), (512, 512, "y8"))
        self.assertEqual(len(payload), 512 * 512)
        self.assertEqual(result["roi"], [1772, 1264, 512, 512])
        result, payload = self.client.call("still.roi", roi=[1001, 1001, 101, 99], format="rgb888")
        self.assertEqual(result["roi"], [1000, 1000, 100, 98])
        self.assertEqual(len(payload), 100 * 98 * 3)
        result, _ = self.client.call("still.roi", roi=[4000, 3000, 512, 512])
        self.assertEqual(result["roi"], [4000, 3000, 56, 40])

    def test_full_still_is_raw_with_a_sidecar(self):
        self.client.claim()
        result, payload = self.client.call("still.full", path="tile.raw")  # relay off: nothing can move
        self.assertEqual(payload, b"")
        data = (self.staging / "tile.raw").read_bytes()
        record = json.loads((self.staging / "tile.json").read_text())
        fmt = result["format"]
        self.assertEqual((fmt["fourcc"], fmt["width"], fmt["height"], fmt["bit_depth"], fmt["bayer"]),
                         ("SBGGR12_CSI2P", 64, 48, 12, "BGGR"))
        self.assertEqual(len(data), fmt["stride"] * fmt["height"])
        self.assertEqual((result["bytes"], result["sha256"]), (len(data), hashlib.sha256(data).hexdigest()))
        self.assertEqual((record["file"], record["bytes"], record["sha256"], record["format"]),
                         ("tile.raw", len(data), result["sha256"], fmt))
        # The locked controls from the config, as requested and as delivered.
        self.assertEqual((result["exposure_us"], result["gain"]), (2000, 1.0))
        self.assertEqual(record["exposure"]["buffer_count"], 1)
        self.assertEqual(self.client.call("camera.status")[0]["buffer_count"], 1)
        self.assertEqual(record["exposure"]["requested"],
                         {"exposure_us": 2000, "analogue_gain": 1.0, "colour_gains": [1.5, 1.5]})
        self.assertEqual(record["exposure"]["black_level"], [256.0] * 4)
        self.assertIsNone(result["timing"]["t_motion_complete"])
        self.assertGreaterEqual(result["timing"]["t_exposure_start"], result["timing"]["t_settle_end"])
        # Published whole, with no temporary files, and the session kept for the next tile.
        self.assertEqual(sorted(path.name for path in self.staging.iterdir()), ["tile.json", "tile.raw"])
        self.assertEqual(self.client.call("camera.status")[0]["mode"], "still_session")

    def test_full_still_settles_after_the_completion_barrier(self):
        self.power_and_home()
        self.client.call("motion.move", z=2.0)
        result, _ = self.client.call("still.full", path="tile.raw")
        timing = json.loads((self.staging / "tile.json").read_text())["timing"]
        completed, settled, exposed = (timing[key]["boottime_ns"]
                                       for key in ("t_motion_complete", "t_settle_end", "t_exposure_start"))
        self.assertEqual(timing["settle_ms"], 50)
        self.assertGreaterEqual(settled, completed + 50_000_000)
        self.assertGreaterEqual(exposed, settled)
        self.assertAlmostEqual(result["position"]["z"], 2.0, places=2)

    def test_full_still_never_overwrites_or_escapes(self):
        self.client.claim()
        result, _ = self.client.call("still.full")
        self.assertRegex(Path(result["path"]).name, r"^full-\d{8}T\d{6}\.\d{6}Z\.raw$")
        self.client.call("still.full", path="tile.raw")
        self.assertCode("FILE_EXISTS", "still.full", path="tile.raw")
        (self.staging / "other.json").write_text("{}")
        self.assertCode("FILE_EXISTS", "still.full", path="other.raw")
        self.assertFalse((self.staging / "other.raw").exists())
        for path in ("../escape.raw", "/etc/tile.raw", "tile.png", "missing/tile.raw"):
            self.assertCode("INVALID_PARAMS", "still.full", path=path)

    # -------------------------------------------------------------- watchdog

    def test_dropping_the_client_mid_jog_stops_motion(self):
        self.power_and_home()
        self.client.send("motion.jog", axis="Z", distance=15.0)  # 1.5 s at 600 mm/min
        time.sleep(0.3)
        self.assertTrue(self.sim.motion.busy())
        self.client.close()
        deadline = time.monotonic() + 1.0
        while self.sim.motion.busy() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(self.sim.motion.busy(), "motion continued after the client dropped")
        self.assertLess(self.sim.motion.current()["z"], 10.0)

    def test_dropping_the_client_after_an_unwaited_jog_stops_motion(self):
        self.power_and_home()
        result, _ = self.client.call("motion.jog", axis="Z", distance=15.0, wait=False)
        self.assertFalse(result["complete"])
        self.client.close()
        deadline = time.monotonic() + 1.0
        while self.sim.motion.busy() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(self.sim.motion.busy(), "an accepted but unconfirmed jog kept running")
        self.assertLess(self.sim.motion.current()["z"], 10.0)

    # --------------------------------------------------------------- registry

    def test_list_commands(self):
        names = {c["name"] for c in self.client.call("system.list_commands")[0]["commands"]}
        expected = {
            "system.ping", "system.info", "system.status", "system.list_commands", "session.claim",
            "session.release", "relay.on", "relay.off", "relay.status", "motion.home", "motion.jog",
            "motion.move", "motion.wait_idle", "motion.position", "motion.stop", "io.backlight",
            "io.output", "camera.status", "still.roi", "still.full", "focus.step",
        }
        self.assertLessEqual(expected, names)
        info = self.client.call("system.info")[0]
        self.assertEqual(info["dialect"], self.dialect)


class MarlinServerTests(ServerContract, unittest.TestCase):
    dialect = "marlin"

    def test_backlight_levels(self):
        self.client.claim()
        self.client.call("relay.on")
        result, _ = self.client.call("io.backlight", level=200)
        self.assertEqual((result["sent"], result["state"], result["level"]), (["M355 S1 P200"], "on", 200))
        self.assertIn("echo:Case light: 200", result["reply"])
        self.assertTrue(self.sim.case_light_on)
        result, _ = self.client.call("io.backlight", level=0)
        self.assertEqual((result["sent"], result["state"], result["level"]), (["M355 S0"], "off", 0))
        self.assertFalse(self.sim.case_light_on)
        result, _ = self.client.call("io.backlight", state="on")
        self.assertEqual((result["sent"], result["level"]), (["M355 S1 P128"], 128))
        result, _ = self.client.call("io.output", name="backlight", level=255)
        self.assertEqual(result["sent"], ["M355 S1 P255"])
        before = list(self.sim.received)
        for params in ({"level": 256}, {"level": -1}, {"level": 12.5}, {"level": True},
                       {"state": "on", "level": 5}, {}):
            with self.subTest(params=params):
                self.assertCode("INVALID_PARAMS", "io.backlight", **params)
        self.assertEqual(self.sim.received, before, "a refused level reached the controller")


    def lost_reply_events(self):
        return [event for event in self.client.events
                if event["event"] == "controller" and event["data"].get("kind") == "lost_reply"]

    def test_focus_step_exposes_only_after_a_recovered_barrier(self):
        # TL-MFDIG-04 finding 13: no exposure while a barrier is unresolved.
        self.power_and_home()
        self.client.call("motion.move", z=2.0)
        self.sim.drop_ok["M400"] = 1
        result, _ = self.client.call("focus.step", z=2.5, settle_ms=50, discard_frames=1)
        timing = result["timing"]
        [event] = self.lost_reply_events()
        self.assertEqual((event["data"]["line"], event["data"]["recovered"]), ("M400", True))
        self.assertGreaterEqual(timing["move_ms"], support.REPLY_SILENCE_S * 1000)
        self.assertGreater(timing["t_exposure_start"], timing["t_settle_end"])
        self.assertGreaterEqual(timing["t_settle_end"], timing["t_motion_complete"] + 0.049)
        # The event is sent when recovery ends; exposure began a settle later.
        self.assertGreaterEqual(timing["t_exposure_start"], event["t"] + 0.045)
        self.assertAlmostEqual(result["z_reported"], 2.5, places=2)
        self.assertEqual(self.client.call("system.status")[0]["motion"]["lost_replies"], 1)

    # ------------------------------------------ light-off cannot wait (finding 13)

    def replies(self, *ids):
        """Read until every id has replied. Returns {id: (header, monotonic time)}."""
        got = {}
        while set(ids) - set(got):
            header, _ = self.client.read_message()
            if "event" in header:
                self.client.events.append(header)
            elif header.get("id") in ids:
                got[header["id"]] = (header, time.monotonic())
        return got

    def start_stalled_move(self, line):
        """Light on, then a move whose `line` stalls; returns once it is sent."""
        self.power_and_home()
        self.client.call("io.backlight", state="on")
        self.assertTrue(self.sim.case_light_on)
        sent = self.sim.received.count(line)
        move = self.client.send("motion.move", z=0.5)
        while self.sim.received.count(line) == sent:
            time.sleep(0.005)
        return move

    def test_backlight_off_behind_a_held_line_drops_the_relay(self):
        move = self.start_stalled_move("G90")
        self.sim.hold = True      # nothing more runs or replies: no recovery can finish
        started = time.monotonic()
        off = self.client.send("io.backlight", state="off")
        got = self.replies(move, off)
        header, at = got[off]
        timeout = support.LIGHT_OFF_TIMEOUT_S
        self.assertEqual(header["error"]["code"], "LIGHT_OFF_TIMEOUT")
        # It waited for the acknowledgement, not for the motion lock, which the
        # move would hold until its marker timed out (silence + command timeout).
        self.assertGreaterEqual(at - started, timeout - 0.05)
        self.assertLess(at - started, timeout + 0.4)
        self.assertLess(timeout + 0.4, support.REPLY_SILENCE_S + 2.0)
        self.assertEqual(got[move][0]["error"]["code"], "LIGHT_OFF_TIMEOUT")
        status = self.client.call("system.status")[0]
        self.assertFalse(status["relay"]["on"], "the relay was not dropped")
        self.assertEqual(status["motion"]["fault"]["code"], "LIGHT_OFF_TIMEOUT")
        self.assertIn("LIGHT_OFF_TIMEOUT",
                      [e["data"].get("code") for e in self.client.events if e["event"] == "alarm"])
        # relay.on clears it, as a relay cycle clears every fault.
        self.sim.hold = False
        self.client.call("relay.on")
        self.assertIsNone(self.client.call("system.status")[0]["motion"]["fault"])

    def test_backlight_off_behind_a_recovered_stall_keeps_the_relay(self):
        self.sim.drop_ok["M400"] = 1
        move = self.start_stalled_move("M400")
        off = self.client.send("io.backlight", level=0)
        got = self.replies(move, off)
        self.assertTrue(got[off][0]["ok"], got[off][0])
        self.assertTrue(got[move][0]["ok"], got[move][0])
        received = self.sim.received
        self.assertGreater(received.index("M355 S0"), received.index("M118 MFDIGSYNC1"),
                           "the off line passed the stalled barrier")
        self.assertFalse(self.sim.case_light_on)
        status = self.client.call("system.status")[0]
        self.assertTrue(status["relay"]["on"])
        self.assertIsNone(status["motion"]["fault"])
        self.assertEqual(len(self.lost_reply_events()), 1)

    def test_backlight_off_is_sent_again_after_a_lost_move_reply(self):
        self.sim.drop_ok["G1"] = 1
        move = self.start_stalled_move("G1 Z0.5 F600")
        off = self.client.send("io.backlight", state="off")
        got = self.replies(move, off)
        self.assertEqual(got[move][0]["error"]["code"], "LOST_REPLY")
        # The fault failed the queued off line before it was sent; it went again.
        self.assertTrue(got[off][0]["ok"], got[off][0])
        self.assertEqual(self.sim.received.count("M355 S0"), 1)
        self.assertFalse(self.sim.case_light_on)
        status = self.client.call("system.status")[0]
        self.assertTrue(status["relay"]["on"])
        self.assertEqual(status["motion"]["fault"]["code"], "LOST_REPLY")


class GrblHalServerTests(ServerContract, unittest.TestCase):
    dialect = "grblhal"

    def test_level_needs_a_template(self):
        self.client.claim()
        self.client.call("relay.on")
        error = self.assertCode("UNKNOWN_OUTPUT", "io.backlight", level=10)
        self.assertEqual(error.details["configured"], {"backlight": ["off", "on"]})


class UnconfiguredCameraTests(unittest.TestCase):
    def test_full_still_needs_the_locked_controls(self):
        sim = support.simulator("marlin")
        self.addCleanup(sim.close)
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        harness = support.ServerHarness(support.config("marlin", sim.path, staging_dir=staging.name,
                                                       camera={"exposure_us": None}))
        self.addCleanup(harness.close)
        client = harness.client()
        self.addCleanup(client.close)
        client.claim()
        with self.assertRaises(NodeError) as caught:
            client.call("still.full", path="tile.raw")
        self.assertEqual(caught.exception.code, "CAMERA_NOT_CONFIGURED")
        self.assertEqual(list(Path(staging.name).iterdir()), [])


class TokenTests(unittest.TestCase):
    def test_claim_needs_the_token(self):
        sim = support.simulator("marlin")
        self.addCleanup(sim.close)
        harness = support.ServerHarness(support.config("marlin", sim.path, server={"auth_token": "s3cret"}))
        self.addCleanup(harness.close)
        with harness.client() as client:
            with self.assertRaises(NodeError) as caught:
                client.call("session.claim")
            self.assertEqual(caught.exception.code, "AUTH_FAILED")
            with self.assertRaises(NodeError):
                client.call("session.claim", token="wrong")
            self.assertTrue(client.call("session.claim", token="s3cret")[0]["controller"])


class NewCommandFileTests(unittest.TestCase):
    def test_a_new_module_registers_itself(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "extra_test_cmd.py").write_text(textwrap.dedent('''
                from agent.server.registry import command, Opt

                @command("test.echo", params={"text": str, "times": Opt(int, 1)}, control=False)
                async def echo(ctx, text, times):
                    """Echo text back."""
                    return {"text": text * times}
            '''))
            commands.__path__.append(directory)
            try:
                commands.load_all()
                sim = support.simulator("marlin")
                self.addCleanup(sim.close)
                harness = support.ServerHarness(support.config("marlin", sim.path))
                self.addCleanup(harness.close)
                with harness.client() as client:
                    listed = {c["name"]: c for c in client.call("system.list_commands")[0]["commands"]}
                    self.assertEqual(listed["test.echo"]["doc"], "Echo text back.")
                    self.assertEqual(client.call("test.echo", text="ab", times=2)[0], {"text": "abab"})
            finally:
                commands.__path__.remove(directory)
                registry.REGISTRY.pop("test.echo", None)
                sys.modules.pop("agent.server.commands.extra_test_cmd", None)


if __name__ == "__main__":
    unittest.main()
