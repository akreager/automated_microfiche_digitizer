#!/usr/bin/env python3
"""Manual hardware smoke test for the capture-node command socket.

Run on the node (or any host that reaches it) with the stage clear and the
lens well above the fiche. The sequence:

  relay on -> home -> backlight on -> jog Z +J then -J -> focus.step at the
  three given Z values (PNGs and timing saved) -> still.roi latency samples
  -> backlight off -> relay off (always, even after an error)

Z values have no defaults: choose them from a safe, measured focus window.
Results go to OUT/smoke.json for the bench log.

  python3 hw-smoke.py --host 127.0.0.1 --z 11.9 12.0 12.1 --out smoke-run/
"""

import argparse
import json
from pathlib import Path
import platform
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mfdig_client import Client, NodeError, focus_score, to_array  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--token")
    parser.add_argument("--z", type=float, nargs=3, required=True, metavar="MM", help="three focus.step targets")
    parser.add_argument("--jog", type=float, default=1.0, help="Z jog distance in mm (default 1.0)")
    parser.add_argument("--settle", type=int, help="settle_ms (default from node config)")
    parser.add_argument("--roi", help="x,y,w,h (default centred 512x512)")
    parser.add_argument("--latency-samples", type=int, default=5)
    parser.add_argument("--out", default="smoke", help="output directory")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()

    if not args.yes:
        print(f"This powers the controller, homes all axes (then moves to the node's positions.after_home, "
              f"if set), jogs Z by +/-{args.jog} mm and moves Z to {args.z}. Check the stage is clear and the "
              f"lens cannot reach the fiche.")
        if input("Type 'go' to continue: ").strip() != "go":
            return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    roi = [int(v) for v in args.roi.split(",")] if args.roi else None
    log = {"started": time.time(), "client_host": platform.node(), "args": vars(args), "steps": []}

    def record(name, started, result=None, error=None):
        entry = {"step": name, "round_trip_ms": round((time.monotonic() - started) * 1000, 1)}
        if result is not None:
            entry["result"] = result
        if error is not None:
            entry["error"] = error
        log["steps"].append(entry)
        status = "FAILED " + error if error else "ok"
        print(f"{name:<28} {entry['round_trip_ms']:>9.1f} ms  {status}", flush=True)
        return entry

    def run(client, name, cmd, **params):
        started = time.monotonic()
        try:
            result, payload = client.call(cmd, **params)
        except NodeError as error:
            record(name, started, error=f"{error.code}: {error.message}")
            raise
        record(name, started, result)
        return result, payload

    exit_code = 0
    with Client(args.host, args.port, timeout=600) as client:
        try:
            client.claim(args.token)
            log["info"] = client.call("system.info")[0]
            run(client, "relay.on", "relay.on")
            run(client, "motion.home", "motion.home")
            run(client, "io.backlight on", "io.backlight", state="on")
            run(client, "motion.position", "motion.position")
            run(client, f"jog Z +{args.jog}", "motion.jog", axis="Z", distance=args.jog)
            run(client, f"jog Z -{args.jog}", "motion.jog", axis="Z", distance=-args.jog)
            for z in args.z:
                params = {"z": z}
                if args.settle is not None:
                    params["settle_ms"] = args.settle
                if roi:
                    params["roi"] = roi
                result, payload = run(client, f"focus.step z={z}", "focus.step", **params)
                image = to_array(result, payload)
                log["steps"][-1]["score"] = focus_score(image)
                from PIL import Image

                Image.fromarray(image).save(out / f"focus_z{z:08.4f}.png")
                timing = result["timing"]
                print(f"    motion complete {timing['t_motion_complete']:.6f}  settle end "
                      f"{timing['t_settle_end']:.6f}  exposure start {timing['t_exposure_start']:.6f}")
                if timing["t_exposure_start"] < timing["t_settle_end"]:
                    print("    FAIL: exposure began before settling ended")
                    exit_code = 1
            capture_ms = []
            for index in range(args.latency_samples):
                result, _ = run(client, f"still.roi latency {index + 1}", "still.roi", **({"roi": roi} if roi else {}))
                capture_ms.append(result["timing"]["capture_ms"])
            if capture_ms:
                log["still_roi_capture_ms"] = {
                    "samples": capture_ms, "min": min(capture_ms), "median": statistics.median(capture_ms),
                    "max": max(capture_ms),
                }
                print(f"still.roi capture: median {statistics.median(capture_ms):.0f} ms "
                      f"(min {min(capture_ms):.0f}, max {max(capture_ms):.0f}); target < 500 ms")
            run(client, "io.backlight off", "io.backlight", state="off")
        except NodeError:
            exit_code = 1
        finally:
            try:
                run(client, "relay.off", "relay.off")
            except Exception as error:  # report, but keep the log
                print(f"relay.off failed: {error}; cut controller power by hand", file=sys.stderr)
                exit_code = 1
    log["finished"] = time.time()
    (out / "smoke.json").write_text(json.dumps(log, indent=2) + "\n")
    print(f"log written to {out / 'smoke.json'}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
