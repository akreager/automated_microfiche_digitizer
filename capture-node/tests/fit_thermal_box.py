"""Fit tests/thermal_box.py's ThermalBox to TL-MFDIG-05 R1 on HW1.

    python3 tests/fit_thermal_box.py [path/to/r1-hold-1-thermal.csv]

R1 held TH0 at 40 °C at P128 with the 5015 blower, from a 21.5 °C room
(TL-MFDIG-05, 2026-12-08). Its per-report CSV has TH0 and the blower and
light levels every 2 s, for 36 minutes lit and 9 minutes cooling.

1. Open loop: replay R1's recorded light and blower levels through the model
   and fit its seven parameters (thermal_box.PARAMETERS) by least squares on
   TH0: Nelder-Mead on their logarithms, no SciPy. The room is fixed at R1's
   21.5 °C and both masses start at R1's first reading.
2. Closed loop: run the fitted model under the controller at R1's settings
   (kp 30, ti_s 180, min_level 64, the blower already at 64 when the light
   came on) and compare its overshoot and settling time with R1's.

Settling time is the JO-05 warm-up rule: the time from light-on until TH0
has stayed within settle_band_c (0.3 °C) of the setpoint for settle_s
(300 s). R1 met it at 23.8 minutes.

The fitted values are ThermalBox's defaults; test_blower.ModelMatchesBench
checks them against R1's numbers. Run this again after a bench run that
changes the box (a new blower or light bed), and update both.
"""

import csv
import dataclasses
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]

from agent import nodeconfig  # noqa: E402
from agent.supervisor.blower import Blower  # noqa: E402
from thermal_box import PARAMETERS, R1_FIT, ThermalBox  # noqa: E402

R1_CSV = ROOT.parent / "assets" / "images" / "HW1-2026-12-07-TL05-R1" / "r1-hold-1-thermal.csv"
R1_ROOM_C = 21.5
R1_MIN_LEVEL = 64           # node-TL05R1.yaml; hw1-marlin.yaml has 47 since R1
R1_OVERSHOOT_C = 1.12
R1_SETTLE_S = 23.8 * 60


def read_r1(path=R1_CSV):
    """[(t from the first report, th0, blower level, light level)]."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    t0 = float(rows[0]["t"])
    return [(float(r["t"]) - t0, float(r["th0"]), int(r["level"]), int(r["light_level"])) for r in rows]


def replay(record, **parameters):
    """TH0 the model predicts at each report, driven by R1's recorded inputs
    (held from one report to the next)."""
    box = ThermalBox(ambient=R1_ROOM_C, start=record[0][1], **parameters)
    predicted = [box.temp]
    for (t0, _, blower, light), (t1, _, _, _) in zip(record, record[1:]):
        predicted.append(box.step(t1 - t0, light, blower))
    return predicted


def rms(record, **parameters):
    predicted = replay(record, **parameters)
    return math.sqrt(sum((p - r[1]) ** 2 for p, r in zip(predicted, record)) / len(record))


def nelder_mead(f, x0, scale, iterations=400, tolerance=1e-5):
    n = len(x0)
    simplex = [list(x0)] + [[x + (scale[i] if i == j else 0) for j, x in enumerate(x0)] for i in range(n)]
    values = [f(x) for x in simplex]
    for _ in range(iterations):
        order = sorted(range(n + 1), key=values.__getitem__)
        simplex = [simplex[i] for i in order]
        values = [values[i] for i in order]
        if values[-1] - values[0] < tolerance:
            break
        centroid = [sum(p[j] for p in simplex[:-1]) / n for j in range(n)]
        worst = simplex[-1]

        def toward(k):
            return [c + k * (w - c) for c, w in zip(centroid, worst)]
        reflected = toward(-1)
        fr = f(reflected)
        if fr < values[0]:
            expanded = toward(-2)
            fe = f(expanded)
            simplex[-1], values[-1] = (expanded, fe) if fe < fr else (reflected, fr)
        elif fr < values[-2]:
            simplex[-1], values[-1] = reflected, fr
        else:
            contracted = toward(0.5 if fr >= values[-1] else -0.5)
            fc = f(contracted)
            if fc < min(fr, values[-1]):
                simplex[-1], values[-1] = contracted, fc
            else:
                best = simplex[0]
                simplex = [best] + [[b + 0.5 * (x - b) for b, x in zip(best, p)] for p in simplex[1:]]
                values = [values[0]] + [f(p) for p in simplex[1:]]
    i = min(range(n + 1), key=values.__getitem__)
    return simplex[i], values[i]


def fit(record, start=None, rounds=3):
    """Least squares from start (R1_FIT by default); returns (parameters, RMS)."""
    def unpack(x):
        return {name: math.exp(v) for name, v in zip(PARAMETERS, x)}

    def cost(x):
        parameters = unpack(x)
        if parameters["dead_s"] > 60:
            return 1e9
        return rms(record, **parameters)
    x = [math.log(max(v, 1e-6)) for v in (start or R1_FIT).values()]
    for _ in range(rounds):
        x, value = nelder_mead(cost, x, scale=[0.5] * len(x), iterations=1500, tolerance=1e-7)
    return unpack(x), value


def closed_loop(blower_config, seconds=2400, start=None, room=R1_ROOM_C, light=128, report_s=2.0,
                blower_at=None, **parameters):
    """The controller around the model: [(t, th0, decision)] at each report."""
    box = ThermalBox(ambient=room, start=room if start is None else start, **parameters)
    blower = Blower(blower_config)
    if blower_at is not None:
        blower.force(-report_s, blower_at)
    reports, t, next_report, th0 = [], 0.0, 0.0, round(box.temp, 2)
    while t < seconds:
        report = t >= next_report
        kick_end = blower.kick_until is not None and t >= blower.kick_until
        if report:
            th0 = round(box.temp, 2)
            next_report += report_s
        if report or kick_end:
            reports.append((t, th0, blower.update(t, th0, True)))
        box.step(0.25, light, blower.level)
        t += 0.25
    return reports


def overshoot(reports, setpoint):
    return max(th0 for _, th0, _ in reports) - setpoint


def settle_time(reports, setpoint, band, hold_s):
    """When TH0 has first stayed within band of the setpoint for hold_s, or None."""
    since = None
    for t, th0, _ in reports:
        if abs(th0 - setpoint) <= band:
            since = t if since is None else since
            if t - since >= hold_s:
                return t
        else:
            since = None
    return None


def r1_blower_config():
    hw1 = nodeconfig.load(ROOT / "config" / "hw1-marlin.yaml")
    return dataclasses.replace(hw1.supervisor.blower, kp=30, ti_s=180, min_level=R1_MIN_LEVEL), hw1.job


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else R1_CSV
    record = read_r1(path)
    before = rms(record)
    start = {"heat": 0.1, "loss_off": 0.002, "loss_blower": 0.003, "couple_a": 0.01, "couple_b": 0.002,
             "loss_b": 0.0005, "dead_s": 5.0}
    parameters, after = fit(record, start)
    print(f"R1: {len(record)} reports, {record[-1][0]:.0f} s, from {path.name}")
    print(f"open-loop RMS: R1_FIT {before:.3f} C, fitted afresh {after:.3f} C")
    for name in PARAMETERS:
        print(f"  {name} = {parameters[name]:.4g}")
    blower_config, job = r1_blower_config()
    print(f"closed loop at kp 30, ti_s 180, min_level {R1_MIN_LEVEL}, from {record[0][1]} C:")
    for name, values in (("R1_FIT", R1_FIT), ("afresh", parameters)):
        peak, settled = r1_closed_loop(values, start=record[0][1])
        print(f"  {name}: overshoot {peak:.2f} C (R1 {R1_OVERSHOOT_C}; accept +/-0.5), settled"
              f" {settled / 60 if settled else float('nan'):.1f} min (R1 {R1_SETTLE_S / 60:.1f}; accept +/-25 %)")


def r1_closed_loop(parameters=None, start=21.55):
    """(overshoot, settling time) of the model under R1's controller settings."""
    blower_config, job = r1_blower_config()
    reports = closed_loop(blower_config, start=start, blower_at=R1_MIN_LEVEL, **(parameters or {}))
    return (overshoot(reports, blower_config.setpoint_c),
            settle_time(reports, blower_config.setpoint_c, job.settle_band_c, job.settle_s))

if __name__ == "__main__":
    main()
