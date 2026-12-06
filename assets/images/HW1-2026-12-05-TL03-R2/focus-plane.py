#!/usr/bin/env python3
"""Five-point focus and plane fit, TL-MFDIG-03 run R2 (DN-MFDIG-16 Q5).

    focus-plane.py > focus-plane.txt

Reads focus-points.json and sweeps/focus-<point>-{coarse,fine}.csv beside
this script (written by tl03r2-run.py). For each point:

- the parabola peak of the fine sweep, as the node's client computes it
  (mfdig_client.parabola_peak, five samples about the best), and a second
  parabola over every fine sample at or above 80 % of the best score;
- the focus depth: the Z range over which the fine-sweep score stays at or
  above 90 % of its peak, with linear interpolation at both crossings;
- whether the coarse sweep shows a second, higher-Z peak (the dust plane).

At the end it compares each point with its end-of-session re-sweep
(sweeps/drift-<point>-fine.csv) and lists the focus at the fine-text tile
through the session, with TH0 from th0.csv (log-extract.py).

Each point's position is the machine XY of its ROI centre, not the stage
position: an ROI away from the sensor centre looks at fiche up to 3 mm away.
Then it fits Z = aX + bY + c to the five peaks by least squares, gives the
residuals, the spread of the peaks, the tilt over the points' span and over
a full 105 x 148 mm fiche, and applies the handoff's Q5 rule with half of
the smallest focus depth as the tolerance:

- fixed:    every peak within the tolerance of their mean;
- plane:    the plane residuals within it, but not the spread;
- per_tile: otherwise.
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node" / "tools"))
from mfdig_client import parabola_peak  # noqa: E402

FICHE_MM = (105.0, 148.0)   # X, Y extent of a full fiche on HW1 (148 mm along Y)
SCALE = (548.0, 570.0)      # R1 px/mm in X and Y; image +x is machine +X, image up is +Y
SENSOR_CENTRE = (2028, 1520)


def roi_centre_mm(x, y, roi):
    """Machine XY of the ROI centre: the stage position plus the ROI's offset from the
    sensor centre, with R1's scales and no rotation (about 1.25 deg, under 0.1 mm here)."""
    cx, cy = roi[0] + roi[2] / 2, roi[1] + roi[3] / 2
    return x + (cx - SENSOR_CENTRE[0]) / SCALE[0], y - (cy - SENSOR_CENTRE[1]) / SCALE[1]


def read_sweep(path):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return np.array([float(r["z_mm"]) for r in rows]), np.array([float(r["score"]) for r in rows])


def wide_vertex(zs, scores, fraction=0.8):
    keep = scores >= fraction * scores.max()
    if keep.sum() < 3:
        return None
    a, b, _ = np.polyfit(zs[keep], scores[keep], 2)
    return float(-b / (2 * a)) if a < 0 else None


def depth(zs, scores, peak_score, fraction=0.9):
    """Z range where the score is at or above fraction x peak_score, interpolated."""
    level = fraction * peak_score
    best = int(np.argmax(scores))
    lo = hi = None
    for i in range(best, 0, -1):
        if scores[i - 1] < level <= scores[i]:
            lo = zs[i - 1] + (level - scores[i - 1]) / (scores[i] - scores[i - 1]) * (zs[i] - zs[i - 1])
            break
    for i in range(best, len(zs) - 1):
        if scores[i + 1] < level <= scores[i]:
            hi = zs[i] + (scores[i] - level) / (scores[i] - scores[i + 1]) * (zs[i + 1] - zs[i])
            break
    return lo, hi


def local_maxima(zs, scores):
    return [(zs[i], scores[i]) for i in range(1, len(zs) - 1) if scores[i] >= scores[i - 1] and scores[i] > scores[i + 1]]


def main():
    points = json.loads((HERE / "focus-points.json").read_text(encoding="utf-8"))
    rows = []
    print("point    X (mm)   Y (mm)  coarse best  fine best  vertex(5)  vertex(>=80%)  peak score  "
          "90% band (mm)        depth (mm)  coarse local maxima")
    for p in points:
        name = p["point"]
        cz, cs = read_sweep(HERE / "sweeps" / f"focus-{name}-coarse.csv")
        fz, fs = read_sweep(HERE / "sweeps" / f"focus-{name}-fine.csv")
        v5 = parabola_peak(list(fz), list(fs))
        vw = wide_vertex(fz, fs)
        peak = v5 if v5 is not None else float(fz[np.argmax(fs)])
        # Peak score from the parabola through the five samples about the best.
        best = int(np.argmax(fs))
        sl = slice(max(0, best - 2), min(len(fz), best + 3))
        coeff = np.polyfit(fz[sl], fs[sl], 2)
        peak_score = float(np.polyval(coeff, peak)) if v5 is not None else float(fs.max())
        lo, hi = depth(fz, fs, peak_score)
        width = (hi - lo) if lo is not None and hi is not None else None
        maxima = ", ".join(f"{z:.1f} ({s:.1f})" for z, s in local_maxima(cz, cs))
        print(f"{name:<7} {p['x']:7.2f}  {p['y']:7.2f}  {cz[np.argmax(cs)]:10.2f}  {fz[best]:9.2f}  "
              f"{peak:9.4f}  {vw if vw is None else round(vw, 4)!s:>13}  {peak_score:10.2f}  "
              f"{'n/a' if lo is None else f'{lo:.3f}'}-{'n/a' if hi is None else f'{hi:.3f}'}"
              f"{'':>6} {'n/a' if width is None else f'{width:.3f}':>9}  {maxima}")
        ex, ey = roi_centre_mm(p["x"], p["y"], p["roi"])
        rows.append((name, ex, ey, peak, width))
    print("\nROI centres in machine mm (used for the fit): " + ", ".join(f"{r[0]} ({r[1]:.2f}, {r[2]:.2f})" for r in rows))
    x = np.array([r[1] for r in rows])
    y = np.array([r[2] for r in rows])
    z = np.array([r[3] for r in rows])
    widths = [r[4] for r in rows if r[4] is not None]
    design = np.column_stack([x, y, np.ones_like(x)])
    (a, b, c), *_ = np.linalg.lstsq(design, z, rcond=None)
    fit = design @ np.array([a, b, c])
    resid = z - fit
    mean = z.mean()
    print(f"\npeaks: mean {mean:.4f} mm, spread (max - min) {np.ptp(z) * 1000:.1f} um, SD {z.std(ddof=1) * 1000:.1f} um, "
          f"largest deviation from the mean {np.abs(z - mean).max() * 1000:.1f} um")
    print(f"plane Z = aX + bY + c: a {a * 1000:+.3f} um/mm, b {b * 1000:+.3f} um/mm, c {c:.4f} mm")
    print("residuals (um): " + ", ".join(f"{r[0]} {d * 1000:+.1f}" for r, d in zip(rows, resid))
          + f"; RMS {np.sqrt(np.mean(resid ** 2)) * 1000:.1f}, max |{np.abs(resid).max() * 1000:.1f}|"
          + " (5 points, 3 parameters: 2 degrees of freedom)")
    span_x, span_y = np.ptp(x), np.ptp(y)
    print(f"tilt over the points' span ({span_x:.1f} x {span_y:.1f} mm): X {a * span_x * 1000:+.1f} um, "
          f"Y {b * span_y * 1000:+.1f} um, plane range over the span corners "
          f"{(abs(a) * span_x + abs(b) * span_y) * 1000:.1f} um")
    fx, fy = FICHE_MM
    print(f"extrapolated to a {fx:.0f} x {fy:.0f} mm fiche: X {a * fx * 1000:+.1f} um, Y {b * fy * 1000:+.1f} um, "
          f"corner to corner {(abs(a) * fx + abs(b) * fy) * 1000:.1f} um")
    tol = min(widths) / 2 if widths else None
    if widths:
        print(f"\nfocus depth (90 % band): min {min(widths) * 1000:.0f} um, median {np.median(widths) * 1000:.0f} um, "
              f"max {max(widths) * 1000:.0f} um; tolerance = half the smallest = {tol * 1000:.0f} um")
        if np.abs(z - mean).max() <= tol:
            mode = "fixed"
        elif np.abs(resid).max() <= tol:
            mode = "plane"
        else:
            mode = "per_tile"
        print(f"Q5 rule: every peak within the tolerance of the mean: {np.abs(z - mean).max() <= tol}; "
              f"plane residuals within it: {np.abs(resid).max() <= tol} -> {mode}")
    th0 = read_th0()
    print("\ndrift: fine re-sweeps at the end of the session, warm bed (fine sweep, 90 % band midpoint in brackets)")
    print("point    first pass (UTC, TH0)                    re-sweep (UTC, TH0)                      change")
    for name, _, _, peak, _ in rows:
        path = HERE / "sweeps" / f"drift-{name}-fine.csv"
        if not path.exists():
            continue
        first = sweep_summary(HERE / "sweeps" / f"focus-{name}-fine.csv", th0)
        again = sweep_summary(path, th0)
        print(f"{name:<7}  {first['peak']:.4f} [{first['mid']:.3f}] {first['span']} {first['th0']}   "
              f"{again['peak']:.4f} [{again['mid']:.3f}] {again['span']} {again['th0']}   "
              f"{(again['peak'] - first['peak']) * 1000:+6.1f} um [{(again['mid'] - first['mid']) * 1000:+6.1f}]")
    warm = [(r[0], r[1], r[2], sweep_summary(HERE / "sweeps" / f"drift-{r[0]}-fine.csv", th0)["peak"])
            for r in rows if (HERE / "sweeps" / f"drift-{r[0]}-fine.csv").exists()]
    if len(warm) == len(rows) and widths:
        wz = np.array([w[3] for w in warm])
        (wa, wb, wc), *_ = np.linalg.lstsq(design, wz, rcond=None)
        wres = wz - design @ np.array([wa, wb, wc])
        print(f"warm re-sweeps: spread {np.ptp(wz) * 1000:.1f} um; plane a {wa * 1000:+.3f} um/mm, b {wb * 1000:+.3f} um/mm, "
              f"c {wc:.4f} mm; residuals (um) " + ", ".join(f"{w[0]} {d * 1000:+.1f}" for w, d in zip(warm, wres))
              + f"; Q5 rule -> {'fixed' if np.abs(wz - wz.mean()).max() <= tol else 'plane' if np.abs(wres).max() <= tol else 'per_tile'}")
        # A bilinear surface (twist) through the four corners, checked at the centre.
        for label, zz in (("first pass", z), ("warm", wz)):
            corners = design[:4]
            bil = np.column_stack([corners, corners[:, 0] * corners[:, 1]])
            coef = np.linalg.solve(bil, zz[:4])
            pred = np.array([*design[4], design[4, 0] * design[4, 1]]) @ coef
            print(f"bilinear Z = c0 X + c1 Y + c2 + c3 XY through the four corners ({label}): centre predicted "
                  f"{pred:.4f}, measured {zz[4]:.4f}, residual {(zz[4] - pred) * 1000:+.1f} um")

    print("\nfocus at the fine-text tile (X 93.9, Y 150.0, ROI 1238, 88, 1024, 1024) through the session")
    history = [("exp08-fine", "home 1 (trigger phase 936), 8 periods"),
               ("mosaic-m22-fine", "home 2 (824), 16 periods"),
               ("homecheck-0-fine", "home 2 (824), 16 periods"),
               ("homecheck-1-fine", "home 3 (200), 16 periods"),
               ("homecheck-2-fine", "home 4 (24), 16 periods")]
    for name, note in history:
        path = HERE / "sweeps" / f"{name}.csv"
        if path.exists():
            h = sweep_summary(path, th0)
            print(f"  {name:<17} {h['span']} TH0 {h['th0']:<13} peak {h['peak']:.4f}, 90 % band "
                  f"{h['lo']:.3f}-{h['hi']:.3f} (midpoint {h['mid']:.3f}, width {(h['hi'] - h['lo']) * 1000:.0f} um); {note}")


def read_th0():
    path = HERE / "th0.csv"
    if not path.exists():
        return []
    from datetime import datetime, timezone
    with path.open(newline="", encoding="utf-8") as handle:
        return [(datetime.fromisoformat(r["utc"]).replace(tzinfo=timezone.utc).timestamp(), float(r["th0_c"]))
                for r in csv.DictReader(handle)]


def sweep_summary(path, th0):
    import time
    with open(path, newline="", encoding="utf-8") as handle:
        recs = list(csv.DictReader(handle))
    zs = np.array([float(r["z_mm"]) for r in recs])
    scores = np.array([float(r["score"]) for r in recs])
    t0, t1 = float(recs[0]["t_motion_complete"]), float(recs[-1]["t_motion_complete"])
    v = parabola_peak(list(zs), list(scores))
    peak = v if v is not None else float(zs[np.argmax(scores)])
    best = int(np.argmax(scores))
    sl = slice(max(0, best - 2), min(len(zs), best + 3))
    peak_score = float(np.polyval(np.polyfit(zs[sl], scores[sl], 2), peak)) if v is not None else float(scores.max())
    lo, hi = depth(zs, scores, peak_score)
    lo = zs[0] if lo is None else lo
    hi = zs[-1] if hi is None else hi
    temps = [t for ts, t in th0 if t0 - 30 <= ts <= t1 + 30]
    return {"peak": peak, "lo": lo, "hi": hi, "mid": (lo + hi) / 2,
            "span": time.strftime("%H:%M:%S", time.gmtime(t0)) + "-" + time.strftime("%H:%M:%S", time.gmtime(t1)),
            "th0": f"{min(temps):.1f}-{max(temps):.1f} C" if temps else "n/a"}

if __name__ == "__main__":
    main()
