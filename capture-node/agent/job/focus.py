"""Focus for a job (DN-MFDIG-16 6.4): scores, the two-stage sweep, and the
plan that gives every tile its Z.

A sweep at one point is two-stage: a coarse sweep over window_mm centred on
z_start in coarse_step_mm steps, then a fine sweep over fine_mm centred on
the coarse best in step_mm steps, clipped to the coarse window, which
validation keeps inside the calibrated focus window. Both run upward, so
every step after the first approaches from below; the first approaches
from below through the controller's backlash move. The peak is the vertex
of a parabola fitted to the fine samples around the best one that score at
least half as high (at least three samples).

Modes: fixed (z_start for every tile), plane (least squares through the
points), map (bilinear on a rectangular grid of points, each non-corner node
checked against the value its neighbours give without it), per_tile (a sweep
at every tile). A plane or map that misses its check by more than
job.focus_tolerance_mm sends the job per_tile.
"""

import numpy as np


FIT_FRACTION = 0.5      # the fine samples, around the best, that the parabola is fitted to
DEPTH_FRACTION = 0.9    # the 90 % focus depth (6.4)
DIGITS = 4              # Z levels in 0.1 um


class FocusError(Exception):
    """No usable focus: a flat sweep, or a peak at the edge of the window.
    record is the sweep, for focus.jsonl."""

    def __init__(self, message, record=None):
        super().__init__(message)
        self.record = record


def score(luma):
    """Variance of the 4-neighbour Laplacian of a luma image, as
    tools/mfdig_client.py computes it for the bench sweeps."""
    image = np.asarray(luma, dtype=np.float64)
    laplacian = (4 * image[1:-1, 1:-1] - image[:-2, 1:-1] - image[2:, 1:-1]
                 - image[1:-1, :-2] - image[1:-1, 2:])
    return float(laplacian.var())


def levels(centre, span, step, low=None, high=None):
    """Ascending Z levels centred on centre over span, step apart, kept
    within [low, high]."""
    half = int(round(span / step / 2))
    values = [round(centre + k * step, DIGITS) for k in range(-half, half + 1)]
    return [z for z in values if (low is None or z >= low - 1e-9) and (high is None or z <= high + 1e-9)]


def _around_best(scores, fraction):
    best = int(np.argmax(scores))
    low = high = best
    floor = fraction * scores[best]
    while low > 0 and scores[low - 1] >= floor:
        low -= 1
    while high < len(scores) - 1 and scores[high + 1] >= floor:
        high += 1
    return best, low, high


def peak(zs, scores):
    """The vertex of the parabola through the samples around the best, or
    None when the best is at an end or the samples have no maximum."""
    zs, scores = np.asarray(zs, dtype=float), np.asarray(scores, dtype=float)
    if len(zs) < 3:
        return None
    best, low, high = _around_best(scores, FIT_FRACTION)
    if best in (0, len(zs) - 1):
        return None
    low, high = min(low, best - 1), max(high, best + 1)
    a, b, _ = np.polyfit(zs[low:high + 1], scores[low:high + 1], 2)
    if a >= 0:
        return None
    vertex = -b / (2 * a)
    if not zs[low] <= vertex <= zs[high]:
        return None
    return round(float(vertex), DIGITS + 1)


def depth(zs, scores, fraction=DEPTH_FRACTION):
    """The Z range in which the score stays at or above fraction of its best,
    interpolated between samples. open is true when it reaches an end of the
    sweep, so the range is only a lower bound."""
    zs, scores = np.asarray(zs, dtype=float), np.asarray(scores, dtype=float)
    best, low, high = _around_best(scores, fraction)
    floor = fraction * scores[best]

    def crossing(inside, outside):
        s0, s1 = scores[inside], scores[outside]
        return zs[inside] + (zs[outside] - zs[inside]) * (s0 - floor) / (s0 - s1)

    z_low = zs[low] if low == 0 else crossing(low, low - 1)
    z_high = zs[high] if high == len(zs) - 1 else crossing(high, high + 1)
    return {"low": round(float(z_low), DIGITS + 1), "high": round(float(z_high), DIGITS + 1),
            "mm": round(float(z_high - z_low), DIGITS + 1), "open": low == 0 or high == len(zs) - 1}


async def sweep(step, focus):
    """The two-stage sweep at the current XY. step(z) moves Z (from below),
    settles, captures the ROI and returns its score. Returns the record for
    focus.jsonl; raises FocusError when the fine sweep has no peak."""
    window = (round(focus["z_start"] - focus["window_mm"] / 2, DIGITS),
              round(focus["z_start"] + focus["window_mm"] / 2, DIGITS))
    coarse = levels(focus["z_start"], focus["window_mm"], focus["coarse_step_mm"])
    coarse_scores = [await step(z) for z in coarse]
    centre = coarse[int(np.argmax(coarse_scores))]
    fine = levels(centre, focus["fine_mm"], focus["step_mm"], *window)
    fine_scores = [await step(z) for z in fine]
    record = {
        "coarse": {"z": coarse, "score": coarse_scores},
        "fine": {"z": fine, "score": fine_scores},
        "peak_z": peak(fine, fine_scores),
        "peak_score": max(fine_scores),
        "depth90": depth(fine, fine_scores),
    }
    if record["peak_z"] is None:
        raise FocusError(f"no focus peak inside the fine sweep {fine[0]:g}..{fine[-1]:g} mm "
                         f"(best at {fine[int(np.argmax(fine_scores))]:g})", record)
    return record


class Grid:
    """A rectangular grid of focus points, at least 2 x 2 (map mode)."""

    def __init__(self, xs, ys):
        self.xs, self.ys = list(xs), list(ys)

    @classmethod
    def from_points(cls, points):
        xs = sorted({float(x) for x, _ in points})
        ys = sorted({float(y) for _, y in points})
        if len(xs) < 2 or len(ys) < 2:
            raise ValueError("map points must form a grid of at least 2 x 2")
        if len(points) != len(xs) * len(ys) or {(float(x), float(y)) for x, y in points} != \
                {(x, y) for x in xs for y in ys}:
            raise ValueError(f"map points must form a rectangular grid: {len(xs)} x {len(ys)} distinct "
                             f"values need {len(xs) * len(ys)} points, one at each")
        return cls(xs, ys)

    def covers(self, x, y):
        return self.xs[0] - 1e-9 <= x <= self.xs[-1] + 1e-9 and self.ys[0] - 1e-9 <= y <= self.ys[-1] + 1e-9

    @staticmethod
    def _cell(values, v):
        index = int(np.searchsorted(values, v, side="right")) - 1
        index = min(max(index, 0), len(values) - 2)
        return index, (v - values[index]) / (values[index + 1] - values[index])

    @staticmethod
    def _bilinear(xs, ys, z, x, y):
        i, u = Grid._cell(xs, x)
        j, v = Grid._cell(ys, y)
        return ((1 - u) * (1 - v) * z[(xs[i], ys[j])] + u * (1 - v) * z[(xs[i + 1], ys[j])]
                + (1 - u) * v * z[(xs[i], ys[j + 1])] + u * v * z[(xs[i + 1], ys[j + 1])])

    def interpolate(self, z, x, y):
        """Bilinear within the cell holding (x, y); z maps (x, y) nodes to peaks."""
        return self._bilinear(self.xs, self.ys, z, x, y)

    def leave_one_out(self, z):
        """For every interior or edge node: its peak against the value the grid
        gives without its row and column, where those are interior."""
        checks = []
        for i, x in enumerate(self.xs):
            for j, y in enumerate(self.ys):
                inner_x, inner_y = 0 < i < len(self.xs) - 1, 0 < j < len(self.ys) - 1
                if not (inner_x or inner_y):
                    continue            # a corner: nothing to interpolate from
                xs = [v for v in self.xs if not (inner_x and v == x)]
                ys = [v for v in self.ys if not (inner_y and v == y)]
                predicted = self._bilinear(xs, ys, z, x, y)
                checks.append({"node": [x, y], "peak_z": z[(x, y)], "interpolated_z": round(predicted, DIGITS + 1),
                               "difference_mm": round(z[(x, y)] - predicted, DIGITS + 1)})
        return checks


def fit_plane(points, zs):
    """Least squares Z = aX + bY + c; returns (a, b, c) and the residuals."""
    matrix = np.array([[x, y, 1.0] for x, y in points])
    coefficients, *_ = np.linalg.lstsq(matrix, np.asarray(zs, dtype=float), rcond=None)
    residuals = np.asarray(zs, dtype=float) - matrix @ coefficients
    return tuple(float(c) for c in coefficients), [round(float(r), DIGITS + 1) for r in residuals]
