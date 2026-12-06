#!/usr/bin/env python3
"""Exposure trial, TL-MFDIG-03 run R2: 8 against 16 case-light PWM periods.

    exposure-trial.py EVIDENCE_TILES_DIR > exposure-trial.txt

Reads tl03r2-exp08-{a,b} and tl03r2-exp16-{a,b} (.raw with .json sidecars)
through raw2png.load(), which returns linear raw DN. For each exposure:

- the delivered exposure from the sidecars, in PWM periods of 998.0 us, and
  whether 16 periods is within one line (27.6 us) of 16 x 998 = 15968 us;
- per Bayer site: maximum, 99.9th percentile and clipped count (>= 4095);
- a patch in the dense gap below the frame: mean above black level, temporal
  noise as std(a - b) / sqrt(2), and SNR. On this negative fiche the gap is
  dense film, not clear base, and no flat clear area is in view, so the
  script also bins green sites by their two-frame mean level and gives the
  temporal noise and SNR per level, up to the clear text strokes;
- banding: the two-frame row-profile ratio at 36.145 rows, from R3's
  tile-banding.py (imported, unchanged);
- the image shift between the 8- and 16-period tiles (a serve restart and a
  re-home lie between them), by phase correlation of the green sites; and
- 1:1 crops of the same text at both exposures, side by side, each scaled
  to its own 99.9th percentile, for the legibility check.

NumPy and Pillow only.
"""
import importlib.util
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node" / "tools"))
import raw2png  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "tile_banding", HERE.parent / "HW1-2026-12-05-TL04-R3" / "tile-banding.py")
tile_banding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tile_banding)

PERIOD_US = 998.0
LINE_US = 27.6
WHITE = 4095
GAP_PATCH = (1200, 1780, 1600, 320)     # x, y, w, h in sensor pixels, dense gap between frames
CROP = (1150, 150, 1200, 900)           # x, y, w, h: text crop, located in the 8-period tile
SMALL = (1450, 580, 600, 450)           # part of CROP, small enough for the assets folder
EVIDENCE = Path.home() / "Documents" / "mfdig" / "evidence" / HERE.name


def green(pixels, record):
    """Mean of the two green sites, black subtracted, at half resolution."""
    sites = {name: (r, c) for (r, c), name in raw2png.sites(record["format"]["bayer"]).items()}
    levels = dict(zip(("R", "Gr", "Gb", "B"), record["exposure"]["black_level"]))
    (r1, c1), (r2, c2) = sites["Gr"], sites["Gb"]
    return ((pixels[r1::2, c1::2].astype(np.float64) - levels["Gr"])
            + (pixels[r2::2, c2::2].astype(np.float64) - levels["Gb"])) / 2


def site_stats(pixels, record):
    lines = []
    for (row, col), name in sorted(raw2png.sites(record["format"]["bayer"]).items(), key=lambda kv: kv[1]):
        values = pixels[row::2, col::2]
        lines.append(f"    {name:<2} max {values.max():4d}  99.9th {np.percentile(values, 99.9):7.1f}  "
                     f"clipped {int(np.count_nonzero(values >= WHITE))}")
    return lines


def phase_shift(a, b):
    """Shift (dy, dx) of b against a, sub-pixel, from windowed phase correlation."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2((a - a.mean()) * win), np.fft.fft2((b - b.mean()) * win)
    cross = fa.conj() * fb
    corr = np.fft.ifft2(cross / np.maximum(np.abs(cross), 1e-12)).real
    peak = np.unravel_index(np.argmax(corr), corr.shape)
    shift = []
    for axis, p in enumerate(peak):
        n = corr.shape[axis]
        idx = [peak[0], peak[1]]
        idx[axis] = (p - 1) % n
        c0 = corr[tuple(idx)]
        idx[axis] = (p + 1) % n
        c2 = corr[tuple(idx)]
        c1 = corr[peak]
        frac = 0.5 * (c0 - c2) / (c0 - 2 * c1 + c2)
        s = p + frac
        shift.append(s - n if s > n / 2 else s)
    return shift, float(corr[peak])


def crop_png(rgb_tiles, path):
    from PIL import Image

    panels = []
    for rgb in rgb_tiles:
        scale = np.percentile(rgb[:, :, 1], 99.9)
        panels.append(raw2png.to_srgb8(rgb / scale * 0.9))
    gap = np.full((panels[0].shape[0], 16, 3), 255, np.uint8)
    Image.fromarray(np.concatenate([panels[0], gap, panels[1]], axis=1), "RGB").save(path)


def main(tiles):
    tiles = Path(tiles)
    data = {}
    for tag in ("08", "16"):
        for frame in ("a", "b"):
            path = tiles / f"tl03r2-exp{tag}-{frame}.raw"
            if path.exists():
                data[(tag, frame)] = raw2png.load(path)
    for tag in ("08", "16"):
        if (tag, "a") not in data:
            continue
        print(f"== {int(tag)} periods ==")
        for frame in ("a", "b"):
            if (tag, frame) not in data:
                continue
            pixels, record, raw = data[(tag, frame)]
            exp = record["exposure"]
            delivered = exp["exposure_us"]
            periods = delivered / PERIOD_US
            nearest = round(periods)
            off = delivered - nearest * PERIOD_US
            verdict = "within one line" if abs(off) <= LINE_US else "NOT within one line"
            intact = raw2png.report(pixels, record, raw)[1]
            print(f"  {frame}: requested {exp['requested']['exposure_us']} us, delivered {delivered} us = "
                  f"{periods:.4f} periods; {nearest} x {PERIOD_US:.0f} = {nearest * PERIOD_US:.0f} us, "
                  f"off by {off:+.1f} us ({verdict}); gain {exp['analogue_gain']}, digital "
                  f"{exp['digital_gain']:.5f}; sha256 {'ok' if intact else 'MISMATCH'}")
            print("\n".join(site_stats(pixels, record)))
        if (tag, "b") in data:
            pa, ra, _ = data[(tag, "a")]
            pb, rb, _ = data[(tag, "b")]
            ga, gb = green(pa, ra), green(pb, rb)
            x, y, w, h = GAP_PATCH
            sl = (slice(y // 2, (y + h) // 2), slice(x // 2, (x + w) // 2))
            mean = (ga[sl].mean() + gb[sl].mean()) / 2
            noise = (ga[sl] - gb[sl]).std() / np.sqrt(2)
            spatial = ((ga[sl] + gb[sl]) / 2).std()
            print(f"  gap patch {GAP_PATCH} (green, half-res sites): mean {mean:.2f} DN above black, "
                  f"temporal noise {noise:.3f} DN, SNR {mean / noise:.2f}; spatial SD of the mean {spatial:.2f} DN")
            avg, diff = (ga + gb) / 2, (ga - gb) / np.sqrt(2)
            # Keep flat sites only: a sub-pixel shift between frames turns text edges into
            # a - b differences. Flat means the largest step to a 4-neighbour of the
            # two-frame mean is under 3 % of the level plus 6 DN.
            pad = np.pad(avg, 1, mode="edge")
            step = np.max([np.abs(pad[1:-1, 1:-1] - pad[:-2, 1:-1]), np.abs(pad[1:-1, 1:-1] - pad[2:, 1:-1]),
                           np.abs(pad[1:-1, 1:-1] - pad[1:-1, :-2]), np.abs(pad[1:-1, 1:-1] - pad[1:-1, 2:])], axis=0)
            flat = step < 0.03 * avg + 6
            edges = [0, 10, 20, 40, 80, 160, 320, 480, 640, 800, 1000, 1200, 1600, 2000, 2400, 2800, 3300]
            print("  temporal noise by level (green, two-frame mean, flat sites only; bins with >= 2000 sites):")
            for lo, hi in zip(edges, edges[1:]):
                mask = (avg >= lo) & (avg < hi) & flat
                n = int(mask.sum())
                if n >= 2000:
                    m, s = avg[mask].mean(), diff[mask].std()
                    print(f"    {lo:5d}-{hi:<5d} DN: n {n:8d}  mean {m:7.1f}  noise {s:6.2f}  SNR {m / s:6.1f}")
            print(f"  levels: mean {avg.mean():.2f}, 99th {np.percentile(avg, 99):.1f}, "
                  f"99.9th {np.percentile(avg, 99.9):.1f}, max {avg.max():.1f} DN above black (two-frame green)")
            for line in banding(tiles / f"tl03r2-exp{tag}-a.raw", tiles / f"tl03r2-exp{tag}-b.raw"):
                print("  " + line)
    if ("08", "a") in data and ("16", "a") in data:
        p8, r8, _ = data[("08", "a")]
        p16, r16, _ = data[("16", "a")]
        g8, g16 = green(p8, r8), green(p16, r16)
        cy, cx = g8.shape[0] // 2, g8.shape[1] // 2
        box = (slice(cy - 512, cy + 512), slice(cx - 768, cx + 768))
        (dy, dx), strength = phase_shift(g8[box], g16[box])
        print(f"== 16 against 8 periods ==\n  image shift of exp16-a against exp08-a: {2 * dy:+.2f} rows, "
              f"{2 * dx:+.2f} columns (full-resolution pixels), peak {strength:.3f}")
        sy, sx = int(round(2 * dy / 2)) * 2, int(round(2 * dx / 2)) * 2   # even, keeps the Bayer phase
        ratio_lines = []
        a8 = (g8 + green(*data[("08", "b")][:2])) / 2 if ("08", "b") in data else g8
        a16 = (g16 + green(*data[("16", "b")][:2])) / 2 if ("16", "b") in data else g16
        for q in (50, 90, 99, 99.9):
            v8, v16 = np.percentile(a8, q), np.percentile(a16, q)
            ratio_lines.append(f"{q}th {v8:.1f} -> {v16:.1f} (x{v16 / v8:.3f})")
        print(f"  signal above black, green two-frame mean, whole tile: mean {a8.mean():.2f} -> {a16.mean():.2f} "
              f"(x{a16.mean() / a8.mean():.3f}); " + "; ".join(ratio_lines))
        hy, hx = sy // 2, sx // 2
        inner8 = a8[40:-40, 40:-40]
        inner16 = a16[40 + hy:a16.shape[0] - 40 + hy, 40 + hx:a16.shape[1] - 40 + hx]
        bright = inner8 > 200
        print(f"  registered sites above 200 DN at 8 periods: median ratio {np.median(inner16[bright] / inner8[bright]):.3f} "
              f"(n {int(bright.sum())})")
        for (x, y, w, h), target in ((CROP, EVIDENCE / "exp08-exp16-crop-1to1.png"),
                                     (SMALL, HERE / "exp08-exp16-crop-1to1-small.png")):
            c8 = p8[y:y + h, x:x + w]
            c16 = p16[y + sy:y + sy + h, x + sx:x + sx + w]
            record8 = dict(r8, format=dict(r8["format"], width=w, height=h))
            record16 = dict(r16, format=dict(r16["format"], width=w, height=h))
            crop_png([raw2png.to_linear_rgb(c8, record8), raw2png.to_linear_rgb(c16, record16)], target)
            print(f"  wrote {target.name}: crop {(x, y, w, h)} of exp08-a (left) and the same text in exp16-a, "
                  f"offset {sx:+d}, {sy:+d} (right), each scaled to its own 99.9th percentile")


def banding(a, b):
    pa, pb = tile_banding.raw_profile(str(a)), tile_banding.raw_profile(str(b))
    rel = tile_banding.residual(pb / pa)
    ga, gb = tile_banding.green_sites(str(a))[(1, 0)], tile_banding.green_sites(str(b))[(1, 0)]
    return [f"banding, {b.name} / {a.name}: rms {rel.std() * 100:.3f} %; "
            f"{tile_banding.describe(rel, np.linspace(20, 60, 1601))}; "
            f"shift {tile_banding.shift(ga, gb, 1):+.2f} rows, {tile_banding.shift(ga, gb, 0):+.2f} columns"]


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "Documents/mfdig/evidence" / HERE.name / "tiles")
