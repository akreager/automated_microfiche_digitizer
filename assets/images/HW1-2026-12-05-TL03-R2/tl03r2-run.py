#!/usr/bin/env python3
"""Socket driver for TL-MFDIG-03 run R2 on HW1: exposure trial, five-point
focus, 3 x 3 raw mosaic and drift check.

    tl03r2-run.py start                     relay.on, temp_report on, motion.home
    tl03r2-run.py exp TAG Z|--sweep         exposure block at X 93.9, Y 150.0
    tl03r2-run.py overview NAME:X:Y ...     full-frame y8 views, light on
    tl03r2-run.py focus NAME:X:Y:ROI ...    coarse + fine sweep and still.full per point
    tl03r2-run.py mosaic --plane a,b,c [--sweep-z Z]
                                            3 x 3 mosaic, m22 revisits, m11 repeat
    tl03r2-run.py drift NAME:X:Y:ROI:Z ...  fine re-sweeps at the end of the session
    tl03r2-run.py homecheck --z Z           fine sweeps at the fine-text tile across re-homes
    tl03r2-run.py shutdown                  light, blower, temp_report off; relay.off

Each block is one connection that holds the session. The blower goes on
before the light, and the light goes off before the blower, also when a block
fails. Every call, with its result and wall-clock send and reply times, is
appended to calls.jsonl beside this script. ROI images go to the evidence
folder, and sweep CSVs to sweeps/ beside this script. Run IDs, positions and
rules come from handoff-hw1-tl03-r2.md.
"""

import argparse
import csv
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node" / "tools"))
from mfdig_client import Client, NodeError, focus_score, parabola_peak, to_array  # noqa: E402

HOST = "192.168.0.150"
EVIDENCE = Path.home() / "Documents" / "mfdig" / "evidence" / HERE.name
CALLS = HERE / "calls.jsonl"
SWEEPS = HERE / "sweeps"
FINE_TEXT = (93.9, 150.0)
FINE_TEXT_ROI = [1238, 88, 1024, 1024]   # centred on R2's 1:1 labels crop
TILE_ROI = [1900, 1392, 256, 256]        # centred 256 x 256 for mosaic focus steps
DUST_GUARD = 40.0                        # fiche peak must lie below this (TL-04 finding 4)


def stamp(t=None):
    t = time.time() if t is None else t
    return time.strftime("%H:%M:%S", time.gmtime(t)) + f".{int(t % 1 * 1000):03d}"


class Run:
    def __init__(self, block):
        self.block = block
        self.client = Client(HOST, timeout=300)
        self.call("session.claim")
        self.lit = False

    def call(self, cmd, **params):
        record = {"block": self.block, "cmd": cmd, "params": params, "t_send": time.time()}
        try:
            result, payload = self.client.call(cmd, **params)
            record.update(ok=True, result=result, payload_bytes=len(payload))
            return result, payload
        except NodeError as error:
            record.update(ok=False, error={"code": error.code, "message": error.message,
                                           "details": error.details})
            raise
        finally:
            record["t_reply"] = time.time()
            with CALLS.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(record) + "\n")
            took = (record["t_reply"] - record["t_send"]) * 1000
            status = "ok" if record.get("ok") else f"ERROR {record.get('error', {}).get('code')}"
            shown = {k: v for k, v in params.items() if k != "roi"}
            print(f"{stamp(record['t_send'])} {cmd} {shown} -> {status} ({took:.0f} ms)", flush=True)

    def light_on(self):
        self.call("io.output", name="led_fan", state="on")
        self.call("io.backlight", state="on")
        self.lit = True
        print(f"LIGHT ON at {stamp()}", flush=True)

    def light_off(self):
        self.call("io.backlight", state="off")
        self.call("io.output", name="led_fan", state="off")
        self.lit = False
        print(f"LIGHT OFF at {stamp()}", flush=True)

    def move(self, x=None, y=None, z=None):
        params = {k: v for k, v in (("x", x), ("y", y), ("z", z)) if v is not None}
        return self.call("motion.move", **params)[0]

    def step(self, z, roi=None, save=None):
        params = {"z": round(z, 4)}
        if roi:
            params["roi"] = roi
        started = time.monotonic()
        result, payload = self.call("focus.step", **params)
        elapsed = (time.monotonic() - started) * 1000
        image = to_array(result, payload)
        if save:
            save_png(image, result, save)
        return result, focus_score(image), elapsed

    def still(self, name):
        return self.call("still.full", path=name)[0]

    def sweep(self, name, zs, roi):
        rows = []
        for z in zs:
            result, score, elapsed = self.step(z, roi, EVIDENCE / "sweeps" / name / f"z{z:07.4f}.png")
            rows.append((z, score, elapsed, result))
            print(f"    z={z:.4f} score={score:.2f}", flush=True)
        write_sweep(name, rows)
        return rows

    def close(self):
        if self.lit:
            try:
                self.light_off()
            except Exception as error:  # report, never mask the original failure
                print(f"light_off after failure: {error}", file=sys.stderr)
        self.client.close()


def save_png(image, result, path):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image, "RGB" if image.ndim == 3 else "L").save(path)
    path.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def write_sweep(name, rows):
    SWEEPS.mkdir(exist_ok=True)
    with (SWEEPS / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["z_mm", "score", "round_trip_ms", "z_reported", "frames_discarded",
                         "t_motion_complete", "t_settle_end", "t_exposure_start", "margin_ms"])
        for z, score, elapsed, result in rows:
            timing = result["timing"]
            margin = (timing["t_exposure_start"] - timing["t_settle_end"]) * 1000
            writer.writerow([z, f"{score:.4f}", f"{elapsed:.1f}", result.get("z_reported"),
                             result.get("frames_discarded"), timing["t_motion_complete"],
                             timing["t_settle_end"], timing["t_exposure_start"], f"{margin:.1f}"])


def grid(z0, z1, dz):
    count = int(round((z1 - z0) / dz)) + 1
    return [round(z0 + i * dz, 4) for i in range(count)]


def peak_of(rows, below=None):
    """Best sample (optionally below a Z guard) and its parabola vertex."""
    candidates = [r for r in rows if below is None or r[0] < below]
    zs = [r[0] for r in candidates]
    scores = [r[1] for r in candidates]
    best = zs[scores.index(max(scores))]
    return best, parabola_peak(zs, scores)


def point(text, with_roi=False):
    parts = text.split(":")
    name, x, y = parts[0], float(parts[1]), float(parts[2])
    if not with_roi:
        return name, x, y
    return name, x, y, [int(v) for v in parts[3].split(",")]


def block_start(args):
    run = Run("start")
    try:
        try:
            run.call("relay.on")
        except NodeError as error:
            if error.code != "CONTROLLER_NOT_READY":
                raise
            print("relay.on: CONTROLLER_NOT_READY; retrying once (finding 7)", flush=True)
            run.call("relay.on")
        run.call("io.output", name="temp_report", state="on")
        print(json.dumps(run.call("motion.home")[0], indent=2))
    finally:
        run.close()


def block_exp(args):
    """Exposure block at the fine-text tile. With --sweep, the fine sweep runs
    first and sets the Z; otherwise the given Z is used."""
    run = Run(f"exp-{args.tag}")
    try:
        run.move(*FINE_TEXT)
        run.light_on()
        z = args.z
        if args.sweep:
            rows = run.sweep(f"exp{args.tag}-fine", grid(38.97, 39.37, 0.02), FINE_TEXT_ROI)
            best, vertex = peak_of(rows)
            print(f"fine sweep: best sample {best}, parabola {vertex}", flush=True)
            z = round(vertex if vertex is not None else best, 2)
        result, score, _ = run.step(z, None, EVIDENCE / f"exp{args.tag}-step-z{z:.2f}.png")
        print(f"focus.step z={z} score={score:.2f}", flush=True)
        for suffix in ("a", "b"):
            out = run.still(f"tl03r2-exp{args.tag}-{suffix}.raw")
            print(f"  {out['path']}: exposure {out['exposure_us']} us, timing {out['timing']}", flush=True)
        run.light_off()
    finally:
        run.close()


def block_overview(args):
    run = Run("overview")
    try:
        run.light_on()
        for text in args.points:
            name, x, y = point(text)
            run.move(x, y)
            if args.z is not None:
                run.step(args.z)
            result, payload = run.call("still.roi", roi=[0, 0, 4056, 3040], format="y8")
            save_png(to_array(result, payload), result, EVIDENCE / "overview" / f"{name}-x{x}-y{y}.png")
        run.light_off()
    finally:
        run.close()


def block_focus(args):
    run = Run("focus")
    summary = []
    try:
        run.light_on()
        for text in args.points:
            name, x, y, roi = point(text, with_roi=True)
            run.move(x, y)
            coarse = run.sweep(f"focus-{name}-coarse", grid(38.0, 40.3, 0.1), roi)
            best, vertex = peak_of(coarse, below=DUST_GUARD)
            centre = round((vertex if vertex is not None else best) / 0.02) * 0.02
            print(f"{name} coarse: best {best}, parabola {vertex}; fine centre {centre:.2f}", flush=True)
            fine = run.sweep(f"focus-{name}-fine", grid(centre - 0.2, centre + 0.2, 0.02), roi)
            fbest, fvertex = peak_of(fine)
            z = round(fvertex if fvertex is not None else fbest, 2)
            run.step(z, roi, EVIDENCE / "sweeps" / f"focus-{name}-at-peak-z{z:.2f}.png")
            out = run.still(f"tl03r2-focus-{name}.raw")
            summary.append({"point": name, "x": x, "y": y, "roi": roi, "coarse_best": best,
                            "coarse_vertex": vertex, "fine_best": fbest, "fine_vertex": fvertex,
                            "still_z": z, "still": out["path"], "still_timing": out["timing"]})
            print(f"{name}: fine best {fbest}, parabola {fvertex}; still at {z}", flush=True)
        run.light_off()
    finally:
        run.close()
        (HERE / "focus-points.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


MOSAIC_X = (87.24, 93.90, 100.56)
MOSAIC_Y = (145.20, 150.00, 154.80)
SERPENTINE = ["m11", "m12", "m13", "m23", "m22", "m21", "m31", "m32", "m33"]
STAGING = (84.24, 142.20)


def tile_xy(name):
    row, col = int(name[1]) - 1, int(name[2]) - 1
    return MOSAIC_X[col], MOSAIC_Y[row]


def block_mosaic(args):
    plane = [float(v) for v in args.plane.split(",")]

    def plane_z(x, y):
        return round(plane[0] * x + plane[1] * y + plane[2], 2)

    run = Run("mosaic")
    tiles = []
    last = {"x": None, "y": None, "dx": None, "dy": None}

    def go(x, y):
        dx = (x > last["x"]) - (x < last["x"]) if last["x"] is not None else None
        dy = (y > last["y"]) - (y < last["y"]) if last["y"] is not None else None
        if dx:
            last["dx"] = dx
        if dy:
            last["dy"] = dy
        started = time.monotonic()
        run.move(x, y)
        last["x"], last["y"] = x, y
        return (time.monotonic() - started) * 1000

    def take(label, name, x, y):
        move_ms = go(x, y)
        z = plane_z(x, y)
        result, score, step_ms = run.step(z, TILE_ROI, EVIDENCE / "mosaic-steps" / f"{label}-z{z:.2f}.png")
        out = run.still(f"tl03r2-{label}.raw")
        tiles.append({"label": label, "tile": name, "x": x, "y": y, "z": z,
                      "last_x_move": last["dx"], "last_y_move": last["dy"],
                      "move_ms": round(move_ms, 1), "step_ms": round(step_ms, 1), "score": score,
                      "step_timing": result["timing"], "still": out["path"],
                      "still_timing": out["timing"], "t_saved": out.get("t_saved"),
                      "exposure_us": out["exposure_us"]})
        print(f"  {label}: dX {last['dx']} dY {last['dy']} z {z} move {move_ms:.0f} ms "
              f"step {step_ms:.0f} ms capture {out['timing'].get('capture_ms')} ms "
              f"write {out['timing'].get('write_ms')} ms", flush=True)

    try:
        run.light_on()
        if args.sweep_z is not None:
            # Local focus for the mosaic: one fine sweep at m22 on the fine-text ROI. The
            # five-point result is per_tile, and the global plane misses this area by
            # about 0.1-0.15 mm; locally the slope is under +/-20 um over the mosaic.
            go(*tile_xy("m22"))
            rows = run.sweep("mosaic-m22-fine", grid(args.sweep_z - 0.2, args.sweep_z + 0.2, 0.02), FINE_TEXT_ROI)
            best, vertex = peak_of(rows)
            plane[:] = [0.0, 0.0, round(vertex if vertex is not None else best, 2)]
            print(f"m22 fine sweep: best {best}, parabola {vertex}; fixed Z {plane[2]} for the mosaic", flush=True)
        # Start from a known side: the staging point is below and left of m11.
        go(*STAGING)
        for name in SERPENTINE:
            take(name, name, *tile_xy(name))
        x22, y22 = tile_xy("m22")
        for suffix, (sx, sy) in (("xm", (x22 - 3, y22)), ("xp", (x22 + 3, y22)),
                                 ("ym", (x22, y22 - 3)), ("yp", (x22, y22 + 3))):
            go(sx, sy)
            take(f"m22-{suffix}", "m22", x22, y22)
        go(*STAGING)
        take("m11-repeat", "m11", *tile_xy("m11"))
        run.light_off()
    finally:
        run.close()
        (HERE / "mosaic-tiles.json").write_text(json.dumps({"plane": plane, "tiles": tiles}, indent=2) + "\n",
                                                encoding="utf-8")


def block_drift(args):
    """Fine re-sweeps at the end of the session, in the order given. The handoff's drift
    check is the centre point; the corners are repeated too, so that a change of focus
    with time and bed temperature can be told from the shape of the fiche."""
    run = Run("drift")
    try:
        run.light_on()
        for text in args.points:
            name, x, y, roi = point(text, with_roi=True)
            z = float(text.split(":")[4])
            run.move(x, y)
            rows = run.sweep(f"drift-{name}-fine", grid(z - args.half, z + args.half, 0.02), roi)
            best, vertex = peak_of(rows)
            print(f"drift {name}: best {best}, parabola {vertex} (first pass {z})", flush=True)
        run.light_off()
    finally:
        run.close()


def block_homecheck(args):
    """Focus after re-homing: a fine sweep at the fine-text tile, then explicit full homes,
    each followed by the same sweep. Light and blower stay on so the bed stays warm."""
    run = Run("homecheck")
    try:
        run.light_on()
        for index in range(args.homes + 1):
            if index:
                print(json.dumps(run.call("motion.home")[0]), flush=True)
            run.move(*FINE_TEXT)
            rows = run.sweep(f"homecheck-{index}-fine", grid(args.z - args.half, args.z + args.half, 0.02), FINE_TEXT_ROI)
            best, vertex = peak_of(rows)
            print(f"homecheck {index}: best {best}, parabola {vertex}", flush=True)
        run.light_off()
    finally:
        run.close()


def block_shutdown(args):
    run = Run("shutdown")
    try:
        run.call("io.backlight", state="off")
        run.call("io.output", name="led_fan", state="off")
        run.call("io.output", name="temp_report", state="off")
        run.call("relay.off")
    finally:
        run.client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    blocks = parser.add_subparsers(dest="block", required=True)
    blocks.add_parser("start")
    exp = blocks.add_parser("exp")
    exp.add_argument("tag", help="08 or 16")
    exp.add_argument("--sweep", action="store_true")
    exp.add_argument("--z", type=float)
    over = blocks.add_parser("overview")
    over.add_argument("points", nargs="+", help="NAME:X:Y")
    over.add_argument("--z", type=float, help="focus.step to this Z at each point first")
    focus = blocks.add_parser("focus")
    focus.add_argument("points", nargs="+", help="NAME:X:Y:x,y,w,h")
    mosaic = blocks.add_parser("mosaic")
    mosaic.add_argument("--plane", required=True, help="a,b,c of Z = aX + bY + c")
    mosaic.add_argument("--sweep-z", type=float, help="fine sweep at m22 about this Z first and use its peak as a fixed Z")
    drift = blocks.add_parser("drift")
    drift.add_argument("points", nargs="+", help="NAME:X:Y:x,y,w,h:Z, Z the centre of the fine sweep")
    drift.add_argument("--half", type=float, default=0.2, help="half-width of the fine sweep, mm")
    home = blocks.add_parser("homecheck")
    home.add_argument("--z", type=float, required=True, help="centre of the fine sweeps")
    home.add_argument("--half", type=float, default=0.3)
    home.add_argument("--homes", type=int, default=2)
    blocks.add_parser("shutdown")
    args = parser.parse_args()
    if args.block == "exp" and not args.sweep and args.z is None:
        parser.error("exp needs --sweep or --z")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    handlers = {"start": block_start, "exp": block_exp, "overview": block_overview, "focus": block_focus,
                "mosaic": block_mosaic, "drift": block_drift, "homecheck": block_homecheck,
                "shutdown": block_shutdown}
    try:
        handlers[args.block](args)
    except NodeError as error:
        print(f"error: {error.code}: {error.message} {json.dumps(error.details)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
