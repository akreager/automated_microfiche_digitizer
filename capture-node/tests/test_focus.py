"""Focus maths for a job (DN-MFDIG-16 6.4; TP-MFDIG-05 JO-03 and JO-04 at
the module level). The job-level runs are in test_job.py."""

import asyncio
import types
import unittest

import numpy as np

import support  # noqa: F401  (puts the agent on sys.path)
from agent.camera.backends import FakeSession
from agent.job import focus
from agent.job.focus import FocusError, Grid


# The sweep a job runs on HW1 (DN-MFDIG-16 6.1), and a short one for tests.
HW1_SWEEP = {"z_start": 39.25, "window_mm": 1.2, "coarse_step_mm": 0.1, "fine_mm": 0.4, "step_mm": 0.02}
TEST_SWEEP = {"z_start": 5.0, "window_mm": 0.6, "coarse_step_mm": 0.1, "fine_mm": 0.16, "step_mm": 0.02}
ROI = [1772, 1264, 128, 128]


def fake_camera(blur_per_mm=25.0):
    config = types.SimpleNamespace(fake={"peak_z": 5.0, "blur_per_mm": blur_per_mm, "frame_ms": 0},
                                   exposure_us=2000, analogue_gain=1.0, colour_gains=(1.5, 1.5),
                                   sensor_size=(4056, 3040))
    return FakeSession(config, lambda: 0.0)


def twist(x, y):
    """A bilinear surface with HW1-like tilt and twist; node values fall on the
    0.02 mm fine levels, so the sweep's own error does not enter JO-04."""
    return 5.0 + 0.04 * (x - 50) / 30 - 0.02 * (y - 50) / 30 + 0.02 * (x - 50) * (y - 50) / 900


GRID_X = GRID_Y = (20.0, 50.0, 80.0)


class ScoreAndPeakTests(unittest.TestCase):
    def test_score_is_highest_in_focus(self):
        camera = fake_camera()
        scores = [focus.score(camera._render(ROI, z)) for z in (4.8, 4.9, 5.0, 5.1, 5.2)]
        self.assertEqual(int(np.argmax(scores)), 2)
        self.assertLess(scores[0], scores[1])
        self.assertLess(scores[4], scores[3])

    def test_peak(self):
        zs = [4.9, 4.92, 4.94, 4.96, 4.98, 5.0, 5.02]
        scores = [100 - 1e4 * (z - 4.957) ** 2 for z in zs]
        self.assertAlmostEqual(focus.peak(zs, scores), 4.957, places=4)
        self.assertIsNone(focus.peak(zs, list(range(7))), "best at the top end")
        self.assertIsNone(focus.peak(zs, list(range(7, 0, -1))), "best at the bottom end")
        self.assertIsNone(focus.peak(zs[:2], [1, 2]))

    def test_depth(self):
        zs = [0.0, 0.1, 0.2, 0.3, 0.4]
        depth = focus.depth(zs, [50, 95, 100, 95, 50])
        self.assertAlmostEqual(depth["low"], 0.1 - 0.1 * 5 / 45, places=4)
        self.assertAlmostEqual(depth["mm"], 0.2 + 2 * 0.1 * 5 / 45, places=4)
        self.assertFalse(depth["open"])
        self.assertTrue(focus.depth(zs, [100, 95, 50, 20, 10])["open"])

    def test_levels(self):
        self.assertEqual(focus.levels(39.25, 1.2, 0.1)[0], 38.65)
        self.assertEqual(len(focus.levels(39.25, 1.2, 0.1)), 13)
        self.assertEqual(len(focus.levels(39.25, 0.4, 0.02)), 21)
        # A fine sweep near the window's edge is clipped to the coarse window.
        self.assertEqual(focus.levels(38.7, 0.4, 0.02, 38.65, 39.85)[0], 38.66)
        self.assertEqual(focus.levels(39.85, 0.4, 0.02, 38.65, 39.85)[-1], 39.85)


class SweepTests(unittest.TestCase):
    """JO-03 at the module level: the two-stage sweep finds the fake camera's
    focus within 5 um, wherever it lies between the fine levels."""

    def run_sweep(self, true_z, sweep=TEST_SWEEP, blur_per_mm=25.0):
        camera = fake_camera(blur_per_mm)
        visited = []

        async def step(z):
            visited.append(z)
            return focus.score(camera._render(ROI, z - true_z + 5.0))

        return asyncio.run(focus.sweep(step, sweep)), visited

    def test_two_stage_sweep_finds_the_peak(self):
        for true_z in (4.991, 5.0, 5.007, 5.013, 5.12):
            with self.subTest(true_z=true_z):
                record, visited = self.run_sweep(true_z)
                self.assertLessEqual(abs(record["peak_z"] - true_z), 0.005)
                coarse, fine = record["coarse"]["z"], record["fine"]["z"]
                self.assertEqual(coarse, [4.7, 4.8, 4.9, 5.0, 5.1, 5.2, 5.3])
                self.assertEqual(len(fine), 9)
                self.assertAlmostEqual(fine[1] - fine[0], 0.02)
                self.assertEqual(visited, coarse + fine, "coarse, then fine, each upward")
                self.assertGreater(record["depth90"]["mm"], 0)

    def test_hw1_sweep_shape(self):
        # 13 coarse and 21 fine steps: the 34 of DN-16 6.4's cost estimate.
        sweep = dict(HW1_SWEEP, z_start=5.0)
        record, visited = self.run_sweep(5.031, sweep, blur_per_mm=5.0)
        self.assertEqual((len(record["coarse"]["z"]), len(record["fine"]["z"])), (13, 21))
        self.assertLessEqual(abs(record["peak_z"] - 5.031), 0.005)

    def test_no_peak_in_the_window(self):
        with self.assertRaises(FocusError):
            self.run_sweep(5.6)         # beyond the coarse window: the best is at its top


class GridTests(unittest.TestCase):
    """JO-04 at the module level: bilinear interpolation and leave-one-out."""

    def grid(self, raise_centre=0.0):
        points = [(x, y) for y in GRID_Y for x in GRID_X]
        z = {(x, y): round(twist(x, y), 4) for x, y in points}
        z[(50.0, 50.0)] = round(z[(50.0, 50.0)] + raise_centre, 4)
        return Grid.from_points(points), z

    def test_grid_shape(self):
        Grid.from_points([(0, 0), (1, 0), (0, 1), (1, 1)])
        for points in ([(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (2, 0)],
                       [(0, 0), (1, 0), (0, 1), (1, 1), (2, 0)], [(0, 0), (1, 0), (0, 1), (1, 1), (1, 1)]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                Grid.from_points(points)
        grid, _ = self.grid()
        self.assertTrue(grid.covers(20.0, 80.0))
        self.assertFalse(grid.covers(19.9, 50.0))

    def test_a_bilinear_surface_interpolates_exactly(self):
        grid, z = self.grid()
        for x, y in ((20, 20), (35.5, 61.2), (50, 50), (79.9, 21.3), (80, 80)):
            self.assertAlmostEqual(grid.interpolate(z, x, y), twist(x, y), delta=1e-6)
        checks = grid.leave_one_out(z)
        self.assertEqual(len(checks), 5, "four edge nodes and the centre; corners have no neighbours")
        self.assertLess(max(abs(c["difference_mm"]) for c in checks), 1e-6)

    def test_a_raised_node(self):
        for raised, flagged in ((0.100, True), (0.060, False)):
            with self.subTest(raised=raised):
                grid, z = self.grid(raised)
                checks = {tuple(c["node"]): c for c in grid.leave_one_out(z)}
                self.assertAlmostEqual(checks[(50.0, 50.0)]["difference_mm"], raised, places=6)
                worst = max(abs(c["difference_mm"]) for c in checks.values())
                self.assertEqual(worst > 0.075, flagged)
                # Each cell is bilinear through its own corners, the raised one included.
                self.assertAlmostEqual(grid.interpolate(z, 50, 50), z[(50.0, 50.0)], places=9)
                self.assertAlmostEqual(grid.interpolate(z, 65, 50),
                                       (z[(50.0, 50.0)] + z[(80.0, 50.0)]) / 2, places=9)

    def test_plane(self):
        points = [(x, y) for y in GRID_Y for x in GRID_X]
        (a, b, c), residuals = focus.fit_plane(points, [1 + 0.01 * x - 0.02 * y for x, y in points])
        self.assertAlmostEqual(a, 0.01)
        self.assertAlmostEqual(b, -0.02)
        self.assertLess(max(map(abs, residuals)), 1e-9)
        _, residuals = focus.fit_plane(points, [twist(x, y) for x, y in points])
        self.assertGreater(max(map(abs, residuals)), 0.005, "a twist is not a plane")


if __name__ == "__main__":
    unittest.main()
