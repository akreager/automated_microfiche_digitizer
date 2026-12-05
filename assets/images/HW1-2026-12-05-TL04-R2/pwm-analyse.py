"""Analyse a pwm-sweep NPZ: banding period, per-exposure amplitude, PWM period fit.

    python3 pwm-analyse.py pwm50-sweep.npz pwm50-sweep > pwm50-sweep-analysis.txt

Each frame's green row-mean profile is black-subtracted and divided by its
201-row moving average; rows 120-2919 of the residual are used. The banding
period in rows comes from the FFT of the exposures up to 2000 us, refined by
lock-in. Each frame's amplitude is the lock-in amplitude at that period,
averaged over the frames of one exposure. A rolling shutter integrates the PWM
fundamental over the exposure E, so the relative amplitude is fitted as
A(E) = k * |sin(pi E / T)| / (pi E / T), with T the PWM period (grid search
over 500-2000 us) and k closed-form. The line time is T over the period in rows.
Writes <prefix>-frames.csv and <prefix>-exposures.csv with LF line endings.
TL-MFDIG-04 R2.
"""
import csv
import sys

import numpy as np

ROWS = slice(120, 2920)
WINDOW = 201


def moving_average(x, n):
    k = np.ones(n) / n
    pad = n // 2
    xp = np.pad(x, pad, mode="reflect")
    return np.convolve(xp, k, mode="valid")


def residual(profile, black):
    p = profile.astype(np.float64) - black
    trend = moving_average(p, WINDOW)
    return (p / trend - 1.0)[ROWS]


def spectrum(rel):
    r = rel - rel.mean()
    w = np.hanning(len(r))
    f = np.fft.rfftfreq(len(r))  # cycles per row
    s = np.abs(np.fft.rfft(r * w)) * 2 / w.sum()
    return f, s


def lock_in(rel, period):
    n = np.arange(len(rel))
    r = rel - rel.mean()
    c = 2 * np.mean(r * np.cos(2 * np.pi * n / period))
    s = 2 * np.mean(r * np.sin(2 * np.pi * n / period))
    return float(np.hypot(c, s))


def refine_period(rels, guess, span=0.15):
    """Period maximising the summed lock-in power over the given frames."""
    best = None
    for p in np.linspace(guess * (1 - span), guess * (1 + span), 1201):
        v = sum(lock_in(r, p) ** 2 for r in rels)
        if best is None or v > best[1]:
            best = (p, v)
    return best[0]


def model(E, k, T, duty=0.5):
    # Exact rolling-shutter integral of a square wave of period T and duty D
    # over a window E: the fundamental's amplitude relative to the mean.
    return k * np.abs(np.sin(np.pi * E / T)) / (np.pi * E / T)


def fit(E, A):
    """Grid over T, closed-form k for each, least squares on A."""
    best = None
    for T in np.linspace(500, 2000, 15001):
        g = np.abs(np.sin(np.pi * E / T)) / (np.pi * E / T)
        k = float(np.dot(g, A) / np.dot(g, g))
        sse = float(np.sum((A - k * g) ** 2))
        if best is None or sse < best[2]:
            best = (T, k, sse)
    return best


def main():
    path = sys.argv[1]
    prefix = sys.argv[2] if len(sys.argv) > 2 else path.rsplit(".", 1)[0]
    d = np.load(path)
    profiles, meta = d["profiles"], d["meta"]
    cols = [str(c) for c in d["meta_columns"]]
    m = {c: meta[:, i] for i, c in enumerate(cols)}
    rels = [residual(p, b) for p, b in zip(profiles, m["black_dn12"])]
    req = m["requested_us"]
    act = m["exposure_us"]
    print(f"{len(profiles)} frames, {len(np.unique(req))} exposures, peak max {m['peak_dn12'].max():.0f}")

    # Period from short exposures (<= 2000 us), where banding is strongest.
    short = [r for r, e in zip(rels, req) if e <= 2000]
    f, s_sum = None, 0
    for r in short:
        f, s = spectrum(r)
        s_sum = s_sum + s
    s_mean = s_sum / len(short)
    band = (f > 1 / 200) & (f < 1 / 8)
    i = np.argmax(np.where(band, s_mean, 0))
    guess = 1 / f[i]
    period = refine_period(short, guess)
    print(f"FFT peak {guess:.2f} rows (amp {s_mean[i]*100:.3f} %), refined period {period:.3f} rows")
    top = np.argsort(np.where(band, s_mean, 0))[::-1][:5]
    print("top short-exposure components: " + ", ".join(f"{1/f[j]:.1f} rows {s_mean[j]*100:.3f} %" for j in top))

    # Noise floor: lock-in at off-period frequencies.
    amps = np.array([lock_in(r, period) for r in rels])
    noise = np.array([np.median([lock_in(r, period * q) for q in (0.71, 0.83, 1.23, 1.41)]) for r in rels])
    mean_dn = np.array([float((p - b)[ROWS].mean()) for p, b in zip(profiles, m["black_dn12"])])

    with open(f"{prefix}-frames.csv", "w", newline="\n") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["requested_us", "exposure_us", "frame_duration_us", "mean_dn12", "peak_dn12",
                    "amp_rel", "noise_rel"])
        for j in range(len(rels)):
            w.writerow([int(req[j]), int(act[j]), int(m["frame_duration_us"][j]), f"{mean_dn[j]:.2f}",
                        int(m["peak_dn12"][j]), f"{amps[j]:.6f}", f"{noise[j]:.6f}"])

    E, A, N, Mn = [], [], [], []
    for e in np.unique(req):
        sel = req == e
        E.append(act[sel].mean())
        A.append(amps[sel].mean())
        N.append(noise[sel].mean())
        Mn.append(mean_dn[sel].mean())
    E, A, N, Mn = map(np.array, (E, A, N, Mn))
    T, k, sse = fit(E, A)
    line_us = T / period
    print(f"fit: T = {T:.1f} us ({1e6/T:.1f} Hz), k = {k:.4f}, rms resid {np.sqrt(sse/len(E))*100:.4f} %")
    print(f"line time = T / period = {line_us:.3f} us")
    with open(f"{prefix}-exposures.csv", "w", newline="\n") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["exposure_us", "mean_dn12", "amp_rel", "noise_rel", "model_rel"])
        for e, a, n_, mn in zip(E, A, N, Mn):
            w.writerow([f"{e:.0f}", f"{mn:.1f}", f"{a:.6f}", f"{n_:.6f}", f"{model(e, k, T):.6f}"])
    for e, a, n_, mn in zip(E, A, N, Mn):
        print(f"E {e:7.0f}  mean {mn:7.1f}  amp {a*100:6.3f} %  noise {n_*100:6.3f} %  model {model(e, k, T)*100:6.3f} %")
    return T, period, line_us


if __name__ == "__main__":
    main()
