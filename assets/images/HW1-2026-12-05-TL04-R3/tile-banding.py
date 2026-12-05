"""PWM banding in still.full tiles, TL-MFDIG-04 R3.

    python3 tile-banding.py TILE.raw|TILE.png [...] > tile-banding.txt

Single tiles. For a still.full raw tile (with its .json sidecar), the profile
is the mean of the green Bayer sites in sensor columns 1000-2999 for each row,
minus the sidecar's green black level. For a PNG it is the mean of the green
channel over the same columns, with no black level, as R2 measured its tiles.
The profile is divided by its 201-row moving average, and rows 120-2919 of the
residual are used, as in R2's pwm-analyse.py. The banding amplitude is the
lock-in amplitude at 36.145 rows, the R2 period. The R2 reference is the
median lock-in amplitude at 0.71, 0.83, 1.23 and 1.41 times that period. The
script also gives the median and 90th percentile over periods of 28-46 rows.

Pairs. In one tile, image content dominates the amplitude at any period.
Two tiles of the same scene have the same content, but the PWM phase differs
from frame to frame. So for each consecutive pair of raw tiles, the script
also measures the ratio of their profiles, where the content cancels, and the
shift between them (cross-correlation of the row and column gradients of the
green sites, in sensor pixels).
"""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "capture-node" / "tools"))
import raw2png  # noqa: E402

PERIOD = 36.145
NEIGHBOURS = (0.71, 0.83, 1.23, 1.41)
COLUMNS = slice(1000, 3000)
ROWS = slice(120, 2920)
WINDOW = 201


def moving_average(x, n):
    pad = n // 2
    return np.convolve(np.pad(x, pad, mode="reflect"), np.ones(n) / n, mode="valid")


def lock_in(rel, period):
    n = np.arange(len(rel))
    r = rel - rel.mean()
    c = 2 * np.mean(r * np.cos(2 * np.pi * n / period))
    s = 2 * np.mean(r * np.sin(2 * np.pi * n / period))
    return float(np.hypot(c, s))


def residual(profile):
    return (profile / moving_average(profile, WINDOW) - 1.0)[ROWS]


def green_sites(path):
    """Black-subtracted green sites: {(row, col): (level-subtracted array)}."""
    pixels, record, _ = raw2png.load(path)
    levels = dict(zip(("R", "Gr", "Gb", "B"), record["exposure"]["black_level"]))
    return {(row, col): pixels[row::2, col::2].astype(np.float64) - levels[name]
            for (row, col), name in raw2png.sites(record["format"]["bayer"]).items() if name.startswith("G")}


def raw_profile(path):
    sites = green_sites(path)
    profile = np.empty(2 * next(iter(sites.values())).shape[0])
    for (row, col), plane in sites.items():
        profile[row::2] = plane[:, (COLUMNS.start - col + 1) // 2:(COLUMNS.stop - col + 1) // 2].mean(axis=1)
    return profile


def png_profile(path):
    from PIL import Image

    green = np.asarray(Image.open(path).convert("RGB"))[:, :, 1].astype(np.float64)
    return green[:, COLUMNS].mean(axis=1)


def describe(rel, scan):
    amps = np.array([lock_in(rel, p) for p in scan])
    neighbours = [lock_in(rel, PERIOD * q) for q in NEIGHBOURS]
    return (f"{PERIOD} rows {lock_in(rel, PERIOD) * 100:.3f} %, R2 neighbour median "
            f"{np.median(neighbours) * 100:.3f} % ({', '.join(f'{a * 100:.3f}' for a in neighbours)}); "
            f"{scan[0]:.0f}-{scan[-1]:.0f} rows median {np.median(amps) * 100:.3f} %, "
            f"90th percentile {np.percentile(amps, 90) * 100:.3f} %, "
            f"maximum {amps.max() * 100:.3f} % at {scan[np.argmax(amps)]:.2f} rows")


def shift(a, b, axis):
    """Sub-pixel shift of b against a along one axis, from gradient profiles."""
    pa, pb = np.diff(a.mean(axis=axis)), np.diff(b.mean(axis=axis))
    inner = slice(20, len(pa) - 20)
    score = {s: float(np.dot(pa[inner], np.roll(pb, s)[inner])) for s in range(-16, 17)}
    best = max(range(-15, 16), key=score.get)
    c0, c1, c2 = score[best - 1], score[best], score[best + 1]
    return 2 * (best + 0.5 * (c0 - c2) / (c0 - 2 * c1 + c2))   # green sites are 2 pixels apart


def main(paths):
    profiles = {}
    for path in paths:
        profile = raw_profile(path) if path.endswith(".raw") else png_profile(path)
        profiles[path] = profile
        print(f"{Path(path).name}: mean {profile[ROWS].mean():.1f}; {describe(residual(profile), np.linspace(28, 46, 721))}")
    raws = [p for p in paths if p.endswith(".raw")]
    for a, b in zip(raws, raws[1:]):
        rel = residual(profiles[b] / profiles[a])
        ga, gb = green_sites(a)[(1, 0)], green_sites(b)[(1, 0)]
        print(f"{Path(b).name} / {Path(a).name}: rms {rel.std() * 100:.3f} %; "
              f"{describe(rel, np.linspace(20, 60, 1601))}; "
              f"shift {shift(ga, gb, 1):+.2f} rows, {shift(ga, gb, 0):+.2f} columns")


if __name__ == "__main__":
    main(sys.argv[1:])
