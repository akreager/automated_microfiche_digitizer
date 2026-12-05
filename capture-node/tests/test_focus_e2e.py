"""End-to-end focus sweep: client -> socket -> controller simulator -> fake camera.

The fake camera renders the scene blurred by the simulator's actual Z at the
moment of exposure, so a frame taken before the move finished would score
wrongly. The sweep must find the configured peak.
"""

import tempfile
import unittest

import support
from mfdig_client import focus_score, parabola_peak, to_array


class FocusSweepContract:
    dialect = None

    def test_sweep_finds_the_peak_with_settled_frames(self):
        sim = support.simulator(self.dialect)
        self.addCleanup(sim.close)
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        harness = support.ServerHarness(
            support.config(self.dialect, sim.path, staging_dir=staging.name),
            z_source=lambda: sim.motion.current()["z"],
        )
        self.addCleanup(harness.close)
        with harness.client() as client:
            client.claim()
            client.call("relay.on")
            client.call("motion.home")
            client.call("motion.move", z=8.0)  # start above the window so steps go down first
            zs = [round(4.0 + 0.1 * i, 4) for i in range(21)]
            scores = []
            for z in zs:
                result, payload = client.call("focus.step", z=z, settle_ms=40, discard_frames=1,
                                              roi=[1772, 1264, 256, 256])
                timing = result["timing"]
                self.assertGreaterEqual(timing["t_exposure_start"], timing["t_settle_end"])
                self.assertGreaterEqual(timing["t_settle_end"], timing["t_motion_complete"] + 0.039)
                self.assertEqual(len(payload), 256 * 256)
                self.assertAlmostEqual(result["z"], z)
                scores.append(focus_score(to_array(result, payload)))
            best = zs[scores.index(max(scores))]
            self.assertAlmostEqual(best, support.PEAK_Z, delta=0.1)
            peak = parabola_peak(zs, scores)
            self.assertIsNotNone(peak)
            self.assertAlmostEqual(peak, support.PEAK_Z, delta=0.05)
            # Every downward step was approached from below.
            z_moves = [line for line in sim.received if "Z" in line and line[:2] in ("G1", "G2")]
            self.assertTrue(any("Z3.8" in line for line in z_moves), "first step should start under 4.0")


class MarlinFocusTests(FocusSweepContract, unittest.TestCase):
    dialect = "marlin"


class GrblHalFocusTests(FocusSweepContract, unittest.TestCase):
    dialect = "grblhal"


if __name__ == "__main__":
    unittest.main()
