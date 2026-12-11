"""G-code generation and reply parsing for each firmware dialect."""

import unittest

import support  # noqa: F401  (sets up sys.path)
from agent import nodeconfig
from agent.motion.dialects import Kind, create


class MarlinDialectTests(unittest.TestCase):
    def setUp(self):
        self.d = create("marlin")

    def test_motion_lines(self):
        self.assertEqual(self.d.home(("x", "y", "z")), ["G28"])
        self.assertEqual(self.d.home(("z",)), ["G28 Z"])
        self.assertEqual(self.d.move_abs({"x": 1.5, "z": 12.3456}, 300), ["G90", "G1 X1.5 Z12.3456 F300"])
        self.assertEqual(self.d.jog("z", -0.05, 180), ["G91", "G1 Z-0.05 F180", "G90"])
        self.assertEqual(self.d.completion_lines(), ["M400"])
        self.assertEqual(self.d.position_query(), "M114")
        self.assertEqual(self.d.stop_bytes(), b"M410\n")
        self.assertFalse(self.d.stop_preserves_position)

    def test_classification(self):
        cases = {
            "ok": Kind.OK,
            "ok P15 B3": Kind.OK,
            "echo:busy: processing": Kind.BUSY,
            "busy: processing": Kind.BUSY,
            "Error:Line Number is not Last Line Number+1, Last Line: 0": Kind.ERROR,
            'echo:Unknown command: "M999X"': Kind.ERROR,
            "Resend: 1": Kind.ERROR,
            "!! STOP called because of BLTouch error": Kind.ALARM,
            "Error:Printer halted. kill() called!": Kind.ALARM,
            "start": Kind.RESET,
            "echo:Case light: on": Kind.INFO,
            "X:1.00 Y:2.00 Z:3.00 E:0.00 Count X:93 Y:186 Z:3292": Kind.INFO,
            # HW1, TL-MFDIG-04 R6: state and position reports while busy, the case light.
            "S_XYZ:9": Kind.INFO,
            "S_XYZ:5": Kind.INFO,
            "X:13.65 Y:23.28 Z:10.48 Count X:1272 Y:2170 Z:11515": Kind.INFO,
            "echo:Case light: OFF": Kind.INFO,
            "echo:Case light: 128": Kind.INFO,
            "C:36.59 /0.00 @:0": Kind.TEMPERATURE,
            "T:20.00 /0.00 B:21.50 /0.00 @:0 B@:0": Kind.TEMPERATURE,
            "T0:20.00 /0.00 C:30.10 /0.00": Kind.TEMPERATURE,
            "ok C:29.61 /0.00 @:0": Kind.OK,
            "Cap:TOGGLE_LIGHTS:1": Kind.INFO,
        }
        for line, kind in cases.items():
            with self.subTest(line=line):
                self.assertIs(self.d.classify(line)[0], kind)

    def test_temperature_lines(self):
        # HW1 reads TH0 as the chamber sensor (TL-MFDIG-04 R1 and R2).
        self.assertEqual(self.d.classify("C:36.59 /0.00 @:0"), (Kind.TEMPERATURE, 36.59))
        self.assertEqual(self.d.parse_temperature("ok C:29.61 /0.00 @:0"), 29.61)
        self.assertEqual(self.d.parse_temperature("T0:20.00 /0.00 C:-1.5 /0.00"), -1.5)
        self.assertIsNone(self.d.parse_temperature("T:20.00 /0.00 B:21.50 /0.00 @:0"))
        self.assertIsNone(self.d.parse_temperature("ok"))
        self.assertIsNone(self.d.parse_temperature("Cap:TOGGLE_LIGHTS:1"))
        self.assertEqual(self.d.temperature_report(2), "M155 S2")
        self.assertEqual(self.d.temperature_report(0), "M155 S0")
        self.assertEqual(self.d.temperature_query(), "M105")
        self.assertEqual(self.d.stepper_idle_timeout(0), "M84 S0")
        self.assertEqual(self.d.stepper_idle_timeout(120), "M84 S120")

    def test_m114_parsing(self):
        status = self.d.parse_position(["echo:noise", "X:10.00 Y:-2.50 Z:12.35 E:0.00 Count X:930 Y:-232 Z:13554"])
        self.assertEqual(status.position, {"x": 10.0, "y": -2.5, "z": 12.35})
        self.assertIsNone(status.state)
        # Without an extruder some builds omit E. HW1's M114, then its state line (R6).
        status = self.d.parse_position(["X:0.00 Y:0.00 Z:1.00 Count X:0 Y:0 Z:1098"])
        self.assertEqual(status.position["z"], 1.0)
        status = self.d.parse_position(["X:93.90 Y:160.20 Z:42.70 Count X:8733 Y:14899 Z:46863", "S_XYZ:5"])
        self.assertEqual(status.position, {"x": 93.9, "y": 160.2, "z": 42.7})
        self.assertIsNone(self.d.parse_position(["ok"]))

    def test_identity_and_outputs(self):
        lines = ["FIRMWARE_NAME:Marlin 2.1.2.1 (Dec 16 2023 22:16:45) SOURCE_CODE_URL:github.com/x"]
        self.assertEqual(self.d.parse_identity(lines), "Marlin 2.1.2.1 (Dec 16 2023 22:16:45)")
        outputs = nodeconfig._outputs({"backlight": {"level": ["M355 S1 P{level}"], "on_level": 10,
                                                      "off": ["M355 S0"]}})
        self.assertEqual(self.d.set_output("backlight", "on", outputs), ["M355 S1 P10"])
        self.assertEqual(self.d.set_output_level("backlight", 255, outputs), ["M355 S1 P255"])
        self.assertEqual(self.d.set_output_level("backlight", 0, outputs), ["M355 S0"])
        self.assertIsNone(self.d.set_output("fan", "on", outputs))
        self.assertIsNone(self.d.set_output_level("fan", 1, outputs))

    def test_lost_reply_recovery_lines(self):
        self.assertEqual(self.d.sync_marker(0), ("M118 MFDIGSYNC0", "MFDIGSYNC0"))
        self.assertEqual(self.d.sync_marker(12), ("M118 MFDIGSYNC12", "MFDIGSYNC12"))
        self.assertIs(self.d.classify("MFDIGSYNC12")[0], Kind.INFO)
        for line in ("M400", "M114", "M105", "M115", "G90", "M355 S0", "M355 S1 P128", "M106 P0 S255",
                     "M107 P0", "M107", "M155 S2", "M84 S0", "M84 S120"):
            with self.subTest(line=line):
                self.assertTrue(self.d.idempotent(line))
        for line in ("G1 Z39.116 F180", "G0 X1", "G28", "G28 Z", "G92 Z0", "M84", "G91", "G21",
                     "M118 MFDIGSYNC1", "M410", "M400 S1", "M1144", ""):
            with self.subTest(line=line):
                self.assertFalse(self.d.idempotent(line))


class GrblHalDialectTests(unittest.TestCase):
    def setUp(self):
        self.d = create("grblhal")

    def test_motion_lines(self):
        self.assertEqual(self.d.home(("x", "y", "z")), ["$H"])
        self.assertEqual(self.d.home(("z",)), ["$HZ"])
        self.assertEqual(self.d.move_abs({"z": 12.3}, 300), ["G21 G90 G53 G1 Z12.3 F300"])
        self.assertEqual(self.d.jog("z", 0.05, 180), ["$J=G21 G91 Z0.05 F180"])
        self.assertEqual(self.d.completion_lines(), ["G4 P0"])
        self.assertEqual(self.d.position_query(), b"?")
        self.assertEqual(self.d.stop_bytes(), b"\x85!")
        self.assertEqual(self.d.init_sequence(), [])
        self.assertTrue(self.d.stop_preserves_position)

    def test_classification(self):
        cases = {
            "ok": Kind.OK,
            "error:9": Kind.ERROR,
            "ALARM:1": Kind.ALARM,
            "GrblHAL 1.1f ['$' or '$HELP' for help]": Kind.RESET,
            "<Idle|MPos:0.000,0.000,0.000|FS:0,0>": Kind.STATUS,
            "[MSG:'$H'|'$X' to unlock]": Kind.INFO,
        }
        for line, kind in cases.items():
            with self.subTest(line=line):
                self.assertIs(self.d.classify(line)[0], kind)
        self.assertTrue(self.d.error_terminates)

    def test_status_parsing(self):
        status = self.d.parse_position(["<Run|MPos:1.000,2.000,3.500|FS:300,0>"])
        self.assertEqual(status.state, "Run")
        self.assertEqual(status.position, {"x": 1.0, "y": 2.0, "z": 3.5})
        self.assertFalse(self.d.is_idle(status))
        # WPos is converted once a WCO has been seen.
        self.assertIsNone(self.d.parse_position(["<Idle|WPos:1.000,1.000,1.000|FS:0,0>"]).position)
        self.d.parse_position(["<Idle|WPos:1.000,1.000,1.000|FS:0,0|WCO:10.000,20.000,-1.000>"])
        status = self.d.parse_position(["<Idle|WPos:1.000,1.000,1.000|FS:0,0>"])
        self.assertEqual(status.position, {"x": 11.0, "y": 21.0, "z": 0.0})
        self.assertTrue(self.d.is_alarm(self.d.parse_position(["<Alarm|MPos:0,0,0|FS:0,0>"])))
        hold = self.d.parse_position(["<Hold:0|MPos:0,0,0|FS:0,0>"])
        self.assertTrue(self.d.needs_hold_cancel(hold) and self.d.hold_complete(hold))

    def test_identity(self):
        self.assertEqual(self.d.parse_identity(["[VER:1.1f.20250101:]", "[OPT:V,35,1024]"]), "grblHAL 1.1f.20250101")

    def test_no_lost_reply_recovery(self):
        self.assertIsNone(self.d.sync_marker(1))
        self.assertFalse(self.d.idempotent("G4 P0"))

    def test_no_temperature_input(self):
        # HW2's temperature source is open (DN-MFDIG-16 Q4).
        self.assertIsNone(self.d.temperature_report(2))
        self.assertIsNone(self.d.temperature_query())
        self.assertIsNone(self.d.parse_temperature("C:30.00 /0.00"))
        self.assertIsNone(self.d.stepper_idle_timeout(0))


if __name__ == "__main__":
    unittest.main()
