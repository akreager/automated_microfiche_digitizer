#!/usr/bin/env python3
"""Register the TL-MFDIG-03 R2 3 x 3 raw mosaic and fit the stage, NumPy only.

    mosaic-register.py > mosaic-register.txt

Inputs: mosaic-tiles.json and calls.jsonl beside this script (written by
tl03r2-run.py), and the tiles in the evidence folder's tiles/.

Image: raw2png.load(), black level subtracted, the mean of the Gr and Gb
sites (half resolution). Every shift below is in full-resolution pixels.
A tile's placement is where its top-left pixel sits in a common image frame:
x to the right, y down. Image +x is machine +X and image up is machine +Y
(TL-MFDIG-04 R1), so commanded moves predict placements of
(dX x 548, -dY x 570) px with R1's scales.

Pair shifts. For each pair of neighbours, the overlap the commanded
positions predict is cropped from both tiles, and the crops are
phase-correlated with a Hann window. Errors in the prediction up to half the
overlap width are measured without wrapping. The peak is refined to
sub-pixel by a 3-point parabola per axis. A second pass repeats this on the
exact overlap the first pass found. Peak strength is the height of the normalized
correlation peak, and the ratio to the highest peak outside 5 px of it is
the peak ratio. A pair is rejected when the strength is under 0.03 or the
ratio under 2. The m22 revisits and the m11 repeat are also registered
against the tile at the same commanded position, over the whole frame
less a border.

Positions: least squares over every accepted pair, with m11 fixed at 0, 0.

Fit: placement = A (X, Y) + ux sx + uy sy + t, with sx and sy the sign of
the tile's last X and last Y move (+1 when approached from -X or -Y). A gives
the X and Y scales (px/mm), the rotation and the shear. Lost motion along an
axis is the difference in actual position between the two approach
directions, from ux and uy projected on A's columns, in um. Positive means
the stage stops short of the commanded position in the direction it was
moving.

Seams: in each registered overlap of the nine tiles, (mean linear green of
A / mean of B) - 1, in %, before any flat-field.

Preview: the nine tiles placed by the solved positions, each pixel taken
from the tile with the nearest centre (a cut at each overlap midline), no
blending, green only, one white point for all tiles, gamma 1/2.2, 1/4 scale.
"""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node" / "tools"))
import raw2png  # noqa: E402

TILES = Path.home() / "Documents" / "mfdig" / "evidence" / HERE.name / "tiles"
SCALE = (548.0, 570.0)          # R1 px/mm, X and Y
W, H = 4056, 3040
MIN_STRENGTH, MIN_RATIO = 0.03, 2.0
GRID = ["m11", "m12", "m13", "m21", "m22", "m23", "m31", "m32", "m33"]


def green(path):
    pixels, record, _ = raw2png.load(path)
    sites = {name: rc for rc, name in raw2png.sites(record["format"]["bayer"]).items()}
    levels = dict(zip(("R", "Gr", "Gb", "B"), record["exposure"]["black_level"]))
    (r1, c1), (r2, c2) = sites["Gr"], sites["Gb"]
    return (((pixels[r1::2, c1::2].astype(np.float32) - levels["Gr"])
             + (pixels[r2::2, c2::2].astype(np.float32) - levels["Gb"])) / 2)


def correlate(a, b):
    """d such that b(u) ~ a(u - d), in pixels (dy, dx), with strength and ratio."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1])).astype(np.float32)
    fa = np.fft.rfft2((a - a.mean()) * win)
    fb = np.fft.rfft2((b - b.mean()) * win)
    cross = fb * fa.conj()
    corr = np.fft.irfft2(cross / np.maximum(np.abs(cross), 1e-9), s=a.shape)
    peak = np.unravel_index(int(np.argmax(corr)), corr.shape)
    value = float(corr[peak])
    shift = []
    for axis in (0, 1):
        n = corr.shape[axis]
        lo, hi = list(peak), list(peak)
        lo[axis] = (peak[axis] - 1) % n
        hi[axis] = (peak[axis] + 1) % n
        c0, c2 = corr[tuple(lo)], corr[tuple(hi)]
        denom = c0 - 2 * value + c2
        s = peak[axis] + (0.5 * (c0 - c2) / denom if denom else 0.0)
        shift.append(s - n if s > n / 2 else s)
    masked = corr.copy()
    ys = (np.arange(corr.shape[0])[:, None] - peak[0] + corr.shape[0] // 2) % corr.shape[0] - corr.shape[0] // 2
    xs = (np.arange(corr.shape[1])[None, :] - peak[1] + corr.shape[1] // 2) % corr.shape[1] - corr.shape[1] // 2
    masked[(np.abs(ys) <= 5) & (np.abs(xs) <= 5)] = -np.inf
    return np.array(shift), value, value / max(float(masked.max()), 1e-9)


def register(ga, gb, pred):
    """Placement of B relative to A, (x, y) full-resolution px, from a predicted placement.

    Both crops cover the overlap the current estimate predicts, so their
    contents line up when the estimate is right. A prediction error up to
    half the overlap width is measured without wrapping. The second pass
    repeats the correlation on the overlap the first pass found.
    """
    h, w = ga.shape
    p = np.array(pred, dtype=float) / 2          # half-resolution (x, y)
    for _ in range(2):
        px, py = int(round(p[0])), int(round(p[1]))
        ax0, bx0 = (px, 0) if px >= 0 else (0, -px)
        ay0, by0 = (py, 0) if py >= 0 else (0, -py)
        cw, ch = w - abs(px), h - abs(py)
        a = ga[ay0:ay0 + ch, ax0:ax0 + cw]
        b = gb[by0:by0 + ch, bx0:bx0 + cw]
        (dy, dx), strength, ratio = correlate(a, b)
        p = np.array([ax0 - bx0 - dx, ay0 - by0 - dy])
    return p * 2, strength, ratio, (cw * 2, ch * 2)


def register_same(ga, gb, border=100):
    a = ga[border:-border, border:-border]
    b = gb[border:-border, border:-border]
    (dy, dx), strength, ratio = correlate(a, b)
    return np.array([-dx, -dy]) * 2, strength, ratio


def main():
    info = json.loads((HERE / "mosaic-tiles.json").read_text(encoding="utf-8"))
    tiles = {t["label"]: t for t in info["tiles"]}
    labels = list(tiles)
    images = {label: green(TILES / f"tl03r2-{label}.raw") for label in labels}

    def predicted(a, b):
        return ((tiles[b]["x"] - tiles[a]["x"]) * SCALE[0], -(tiles[b]["y"] - tiles[a]["y"]) * SCALE[1])

    pairs = []
    rows = [["m11", "m12", "m13"], ["m21", "m22", "m23"], ["m31", "m32", "m33"]]
    for r in rows:
        pairs += [(r[0], r[1]), (r[1], r[2])]
    for c in range(3):
        pairs += [(rows[0][c], rows[1][c]), (rows[1][c], rows[2][c])]
    revisits = [l for l in labels if l.startswith("m22-")]
    repeats = [l for l in labels if l == "m11-repeat"]
    for rv in revisits:
        pairs += [(n, rv) for n in ("m12", "m21", "m23", "m32")]
    for rp in repeats:
        pairs += [(rp, "m12"), (rp, "m21")]
    same = [("m22", rv) for rv in revisits] + [("m11", rp) for rp in repeats]

    print("pair            predicted (px)        measured (px)         -predicted        strength  ratio  overlap (px)")
    accepted, rejected, measured = [], [], {}
    for a, b in pairs:
        pred = predicted(a, b)
        p, strength, ratio, size = register(images[a], images[b], pred)
        ok = strength >= MIN_STRENGTH and ratio >= MIN_RATIO
        overlap = (W - abs(p[0])) if abs(pred[0]) > abs(pred[1]) else (H - abs(p[1]))
        print(f"{a:>10}->{b:<10} ({pred[0]:8.1f}, {pred[1]:8.1f})  ({p[0]:8.2f}, {p[1]:8.2f})  "
              f"({p[0] - pred[0]:+7.2f}, {p[1] - pred[1]:+7.2f})  {strength:7.3f}  {ratio:5.1f}  "
              f"{overlap:7.1f}{'' if ok else '  REJECTED'}")
        (accepted if ok else rejected).append((a, b, p))
        measured[(a, b)] = (p, strength, ratio, ok)
    for a, b in same:
        p, strength, ratio = register_same(images[a], images[b])
        ok = strength >= MIN_STRENGTH and ratio >= MIN_RATIO
        print(f"{a:>10}->{b:<10} (     0.0,      0.0)  ({p[0]:8.2f}, {p[1]:8.2f})  same commanded position    "
              f"{strength:7.3f}  {ratio:5.1f}{'' if ok else '  REJECTED'}")
        (accepted if ok else rejected).append((a, b, p))
        measured[(a, b)] = (p, strength, ratio, ok)
    if rejected:
        print("rejected: " + ", ".join(f"{a}->{b}" for a, b, _ in rejected))

    # Least-squares placements, m11 fixed.
    index = {label: i for i, label in enumerate(labels)}
    free = [l for l in labels if l != "m11"]
    col = {l: i for i, l in enumerate(free)}
    design = np.zeros((len(accepted), len(free)))
    obs = np.zeros((len(accepted), 2))
    for k, (a, b, p) in enumerate(accepted):
        if b in col:
            design[k, col[b]] += 1
        if a in col:
            design[k, col[a]] -= 1
        obs[k] = p
    sol, *_ = np.linalg.lstsq(design, obs, rcond=None)
    pos = {"m11": np.zeros(2)}
    pos.update({l: sol[col[l]] for l in free})
    loop = obs - design @ sol
    print(f"\npair closure after least squares: RMS {np.sqrt((loop ** 2).sum(1).mean()):.2f} px, "
          f"max {np.sqrt((loop ** 2).sum(1)).max():.2f} px over {len(accepted)} pairs")

    # Stage model.
    X = np.array([tiles[l]["x"] for l in labels])
    Y = np.array([tiles[l]["y"] for l in labels])
    sx = np.array([tiles[l]["last_x_move"] for l in labels], dtype=float)
    sy = np.array([tiles[l]["last_y_move"] for l in labels], dtype=float)
    P = np.array([pos[l] for l in labels])
    M = np.column_stack([X, Y, sx, sy, np.ones_like(X)])
    coef, *_ = np.linalg.lstsq(M, P, rcond=None)
    A = coef[:2].T                         # columns: machine X and Y in image px
    ux, uy, t = coef[2], coef[3], coef[4]
    fitted = M @ coef
    resid = P - fitted
    scale_x, scale_y = np.linalg.norm(A[:, 0]), np.linalg.norm(A[:, 1])
    theta_x = np.degrees(np.arctan2(A[1, 0], A[0, 0]))
    theta_y = np.degrees(np.arctan2(A[0, 1], -A[1, 1]))
    lost_x = -2 * ux @ A[:, 0] / scale_x ** 2 * 1000     # um
    lost_y = -2 * uy @ A[:, 1] / scale_y ** 2 * 1000
    perp_x = 2 * abs(ux[0] * A[1, 0] - ux[1] * A[0, 0]) / scale_x
    perp_y = 2 * abs(uy[0] * A[1, 1] - uy[1] * A[0, 1]) / scale_y
    um_per_px = 1000 / ((scale_x + scale_y) / 2)
    resid_um = np.hypot(resid[:, 0] / scale_x, resid[:, 1] / scale_y) * 1000
    print(f"\nscale: X {scale_x:.2f} px/mm ({1000 / scale_x:.3f} um/px), Y {scale_y:.2f} px/mm ({1000 / scale_y:.3f} um/px); "
          f"Y/X {scale_y / scale_x:.4f}")
    print(f"rotation: machine X axis {theta_x:+.3f} deg, machine Y axis {theta_y:+.3f} deg in the image "
          f"(positive = clockwise as displayed); mean {(theta_x + theta_y) / 2:+.3f} deg, "
          f"shear (non-orthogonality) {theta_y - theta_x:+.3f} deg")
    print(f"lost motion: X {lost_x:+.1f} um ({lost_x / 1000 * scale_x:+.1f} px), Y {lost_y:+.1f} um "
          f"({lost_y / 1000 * scale_y:+.1f} px); components across the axis {perp_x:.1f} px (X), {perp_y:.1f} px (Y)")
    print("tile       X (mm)    Y (mm)  dX dY   placement (px)          fit residual (px)   (um)")
    for l, r, ru in zip(labels, resid, resid_um):
        print(f"{l:<10} {tiles[l]['x']:7.2f}  {tiles[l]['y']:7.2f}  {int(tiles[l]['last_x_move']):+d} "
              f"{int(tiles[l]['last_y_move']):+d}  ({pos[l][0]:9.2f}, {pos[l][1]:9.2f})  "
              f"({r[0]:+6.2f}, {r[1]:+6.2f})  {ru:6.1f}")
    print(f"residual stage error: RMS {np.sqrt(np.mean(resid_um ** 2)):.1f} um, max {resid_um.max():.1f} um "
          f"({np.sqrt(np.mean((resid ** 2).sum(1))):.2f} px RMS, {np.sqrt((resid ** 2).sum(1)).max():.2f} px max), "
          f"{len(labels)} tiles, 10 parameters")

    # Sensitivity: the same fit without the tile with the largest residual.
    worst = int(np.argmax(resid_um))
    keep = np.arange(len(labels)) != worst
    c2, *_ = np.linalg.lstsq(M[keep], P[keep], rcond=None)
    A2 = c2[:2].T
    s2x, s2y = np.linalg.norm(A2[:, 0]), np.linalg.norm(A2[:, 1])
    r2 = P[keep] - M[keep] @ c2
    r2um = np.hypot(r2[:, 0] / s2x, r2[:, 1] / s2y) * 1000
    print(f"without {labels[worst]}: X {s2x:.2f} px/mm, Y {s2y:.2f} px/mm, X axis {np.degrees(np.arctan2(A2[1, 0], A2[0, 0])):+.3f} deg, "
          f"Y axis {np.degrees(np.arctan2(A2[0, 1], -A2[1, 1])):+.3f} deg, lost motion X {-2 * c2[2] @ A2[:, 0] / s2x ** 2 * 1000:+.1f} um, "
          f"Y {-2 * c2[3] @ A2[:, 1] / s2y ** 2 * 1000:+.1f} um; residual RMS {np.sqrt(np.mean(r2um ** 2)):.1f} um, max {r2um.max():.1f} um")

    # Lost motion from the m22 revisits directly.
    def axis_mm(v, column, scale):
        return v @ A[:, column] / scale ** 2

    if {"m22-xm", "m22-xp", "m22-ym", "m22-yp"} <= set(labels):
        dx = pos["m22-xp"] - pos["m22-xm"]
        dy = pos["m22-yp"] - pos["m22-ym"]
        # xm and ym are approached moving +X / +Y and stop short (lower X / Y) when the
        # lost motion is positive, so xp - xm and yp - ym along each axis is the lost motion.
        print(f"m22 revisits: xp - xm ({dx[0]:+.2f}, {dx[1]:+.2f}) px = {axis_mm(dx, 0, scale_x) * 1000:+.1f} um "
              f"lost motion in X; yp - ym ({dy[0]:+.2f}, {dy[1]:+.2f}) px = {axis_mm(dy, 1, scale_y) * 1000:+.1f} um in Y")
        for rv in ("m22-xm", "m22-xp", "m22-ym", "m22-yp"):
            d = pos[rv] - pos["m22"]
            print(f"  {rv} - m22: ({d[0]:+.2f}, {d[1]:+.2f}) px, dX {int(tiles[rv]['last_x_move']):+d} "
                  f"dY {int(tiles[rv]['last_y_move']):+d} (m22: dX {int(tiles['m22']['last_x_move']):+d} "
                  f"dY {int(tiles['m22']['last_y_move']):+d})")
    if "m11-repeat" in labels:
        d = pos["m11-repeat"]
        direct = measured[("m11", "m11-repeat")][0]
        print(f"m11 repeat: direct shift ({direct[0]:+.2f}, {direct[1]:+.2f}) px = "
              f"({direct[0] * 1000 / scale_x:+.1f}, {direct[1] * 1000 / scale_y:+.1f}) um; "
              f"least-squares placement ({d[0]:+.2f}, {d[1]:+.2f}) px")

    # Overlaps and the stitcher's search window.
    print("\nactual overlap (px), neighbours of the nine tiles:")
    horiz, vert = [], []
    for a, b in pairs:
        if a not in GRID or b not in GRID:
            continue
        d = pos[b] - pos[a]
        if abs(d[0]) > abs(d[1]):
            horiz.append(W - abs(d[0]))
            print(f"  {a}|{b}: {W - abs(d[0]):6.1f} px in x ({(W - abs(d[0])) / W * 100:.1f} %), offset in y {d[1]:+.1f} px")
        else:
            vert.append(H - abs(d[1]))
            print(f"  {a}/{b}: {H - abs(d[1]):6.1f} px in y ({(H - abs(d[1])) / H * 100:.1f} %), offset in x {d[0]:+.1f} px")
    print(f"  x overlaps {min(horiz):.1f}-{max(horiz):.1f} px; y overlaps {min(vert):.1f}-{max(vert):.1f} px")
    max_res = np.abs(resid).max(0)
    need = max_res + np.abs([lost_x / 1000 * scale_x, lost_y / 1000 * scale_y])
    print(f"search window: max |residual| ({max_res[0]:.1f}, {max_res[1]:.1f}) px + lost motion "
          f"({abs(lost_x) / 1000 * scale_x:.1f}, {abs(lost_y) / 1000 * scale_y:.1f}) px = ({need[0]:.1f}, {need[1]:.1f}) px; "
          f"with a 2x margin, +/-{int(np.ceil(2 * need[0]))} px in x and +/-{int(np.ceil(2 * need[1]))} px in y "
          f"about the calibrated prediction")
    print(f"  without the calibration, against R1's 548 and 570 px/mm and no rotation: largest pair error "
          f"{max(np.abs(measured[(a, b)][0] - np.array(predicted(a, b))).max() for a, b in pairs if a in GRID and b in GRID):.1f} px")

    # Seams.
    print("\nseams, (mean green A / mean green B) - 1 over the registered overlap, before flat-field:")
    for a, b in pairs:
        if a not in GRID or b not in GRID:
            continue
        d = np.rint((pos[b] - pos[a]) / 2).astype(int)   # half-res
        ga, gb = images[a], images[b]
        h, w = ga.shape
        ax0, ay0 = max(d[0], 0), max(d[1], 0)
        bx0, by0 = max(-d[0], 0), max(-d[1], 0)
        cw, ch = w - abs(d[0]), h - abs(d[1])
        trim = 4
        ra = ga[ay0 + trim:ay0 + ch - trim, ax0 + trim:ax0 + cw - trim]
        rb = gb[by0 + trim:by0 + ch - trim, bx0 + trim:bx0 + cw - trim]
        print(f"  {a}{'|' if abs(d[0]) > abs(d[1]) else '/'}{b}: {(ra.mean() / rb.mean() - 1) * 100:+.2f} % "
              f"(means {ra.mean():.1f} and {rb.mean():.1f} DN, {ra.size} sites)")

    # Timing.
    calls = [json.loads(line) for line in (HERE / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    calls = [c for c in calls if c["block"] == "mosaic" and c.get("ok")]
    print("\ntiming per tile (ms): move, focus.step round trip, still.full capture_ms and write_ms")
    for l in labels:
        tt = tiles[l]
        print(f"  {l:<10} move {tt['move_ms']:7.1f}  step {tt['step_ms']:7.1f}  capture {tt['still_timing']['capture_ms']:7.1f}  "
              f"write {tt['still_timing']['write_ms']:7.1f}  still total {tt['still_timing']['total_ms']:7.1f}")
    first_move = next(c for c in calls if c["cmd"] == "motion.move" and c["params"].get("x") == tiles["m11"]["x"]
                      and c["params"].get("y") == tiles["m11"]["y"])
    last_still = next(c for c in calls if c["cmd"] == "still.full" and c["params"]["path"] == "tl03r2-m33.raw")
    nine = [tiles[l] for l in GRID]
    print(f"  nine tiles, from the move to m11 to the reply of m33's still.full: {last_still['t_reply'] - first_move['t_send']:.1f} s; "
          f"sums: move {sum(t['move_ms'] for t in nine) / 1000:.1f} s, step {sum(t['step_ms'] for t in nine) / 1000:.1f} s, "
          f"still.full {sum(t['still_timing']['total_ms'] for t in nine) / 1000:.1f} s")

    preview(images, pos)


def preview(images, pos):
    from PIL import Image

    grid = [l for l in GRID if l in images]
    white = np.percentile(np.concatenate([images[l][::8, ::8].ravel() for l in grid]), 99.9)
    q = {l: pos[l] / 4 for l in grid}                 # quarter-scale placements
    h, w = H // 4, W // 4
    small = {l: images[l][:2 * h:2, :2 * w:2] for l in grid}
    x0 = min(v[0] for v in q.values())
    y0 = min(v[1] for v in q.values())
    cw = int(np.ceil(max(v[0] for v in q.values()) - x0)) + w
    ch = int(np.ceil(max(v[1] for v in q.values()) - y0)) + h
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    best = np.full((ch, cw), np.inf, np.float32)
    out = np.zeros((ch, cw), np.float32)
    for l in grid:
        ox, oy = q[l][0] - x0, q[l][1] - y0
        dist = (xx - (ox + w / 2)) ** 2 + (yy - (oy + h / 2)) ** 2
        tx = np.rint(xx - ox).astype(int)
        ty = np.rint(yy - oy).astype(int)
        inside = (tx >= 0) & (tx < w) & (ty >= 0) & (ty < h)
        take = inside & (dist < best)
        out[take] = small[l][ty[take], tx[take]]
        best[take] = dist[take]
    value = np.clip(out / white, 0, 1) ** (1 / 2.2)
    image = Image.fromarray(np.rint(value * 255).astype(np.uint8), "L")
    target = HERE / "mosaic-preview-quarter.png"
    image.save(target)
    size = target.stat().st_size
    print(f"\npreview: {cw} x {ch} px at 1/4 scale, white {white:.0f} DN, {size} bytes")
    if size > 1_000_000:
        dest = TILES.parent / target.name
        target.replace(dest)
        print(f"  moved to {dest} (over 1 MB)")
    # One seam: the m22|m23 boundary, 600 x 400 at 1/4 scale.
    mx = int((q["m22"][0] + q["m23"][0]) / 2 + w / 2 - x0)
    my = int(q["m22"][1] - y0 + h / 2)
    image.crop((mx - 300, my - 200, mx + 300, my + 200)).save(HERE / "mosaic-seam-m22-m23-quarter.png")
    print("  seam crop: mosaic-seam-m22-m23-quarter.png (m22|m23, 600 x 400 at 1/4 scale)")


if __name__ == "__main__":
    main()
