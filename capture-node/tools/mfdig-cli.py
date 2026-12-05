#!/usr/bin/env python3
"""Workstation test client for the capture-node command socket.

Each invocation is one TCP connection. Control commands claim the session
for that connection, so another client holding the session blocks them.
Node state (relay, homed axes) persists between invocations.

  mfdig-cli.py --host NODE claim
  mfdig-cli.py --host NODE call relay.on
  mfdig-cli.py --host NODE call motion.home
  mfdig-cli.py --host NODE call motion.jog axis=Z distance=0.5
  mfdig-cli.py --host NODE step --z 12.30 --settle 200 --roi 1772,1264,512,512 --save out.png
  mfdig-cli.py --host NODE sweep --z0 11.5 --z1 13.0 --dz 0.05 --save-dir sweep/
  mfdig-cli.py --host NODE list
  mfdig-cli.py --host NODE events

Needs Python 3 with NumPy and Pillow. Set MFDIG_TOKEN when the node has an
auth_token.
"""

import argparse
import csv
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mfdig_client import Client, NodeError, focus_score, parabola_peak, to_array  # noqa: E402


def parse_value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_roi(text):
    if text is None:
        return None
    values = [int(v) for v in text.split(",")]
    if len(values) != 4:
        raise argparse.ArgumentTypeError("ROI is x,y,w,h in sensor pixels")
    return values


def claim(client, args, required=True):
    try:
        client.claim(args.token)
        return True
    except NodeError as error:
        if required or error.code != "SESSION_HELD":
            raise
        print(f"note: {error.message}; continuing read-only", file=sys.stderr)
        return False


def save_image(result, payload, path):
    from PIL import Image

    image = to_array(result, payload)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image, "RGB" if image.ndim == 3 else "L").save(path)
    path.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n")


def cmd_claim(client, args):
    print(json.dumps(claim(client, args) and client.call("system.status")[0], indent=2))


def cmd_call(client, args):
    params = {}
    for item in args.params:
        key, separator, value = item.partition("=")
        if not separator:
            raise SystemExit(f"parameter {item!r} must be key=value")
        params[key] = parse_value(value)
    claim(client, args, required=False)
    result, payload = client.call(args.cmd, **params)
    print(json.dumps(result, indent=2))
    if payload:
        if args.save:
            save_image(result, payload, args.save)
            print(f"saved {len(payload)} bytes to {args.save}", file=sys.stderr)
        else:
            print(f"({len(payload)} payload bytes; use --save to keep them)", file=sys.stderr)


def step_params(args, z):
    params = {"z": z, "format": args.format}
    if args.settle is not None:
        params["settle_ms"] = args.settle
    if args.discard is not None:
        params["discard_frames"] = args.discard
    if args.roi is not None:
        params["roi"] = args.roi
    if args.approach is not None:
        params["approach"] = args.approach
    return params


def cmd_step(client, args):
    claim(client, args)
    started = time.monotonic()
    result, payload = client.call("focus.step", **step_params(args, args.z))
    elapsed = (time.monotonic() - started) * 1000
    score = focus_score(to_array(result, payload))
    print(json.dumps(result, indent=2))
    print(f"z={result['z']:.4f} score={score:.2f} round_trip={elapsed:.0f} ms", file=sys.stderr)
    if args.save:
        save_image(result, payload, args.save)


def cmd_sweep(client, args):
    if args.dz <= 0 or args.z1 < args.z0:
        raise SystemExit("need z0 <= z1 and dz > 0")
    count = int(round((args.z1 - args.z0) / args.dz)) + 1
    zs = [round(args.z0 + i * args.dz, 6) for i in range(count)]
    claim(client, args)
    save_dir = Path(args.save_dir) if args.save_dir else None
    rows = []
    print(f"{'z_mm':>10} {'score':>12} {'ms':>8}")
    for z in zs:
        started = time.monotonic()
        result, payload = client.call("focus.step", **step_params(args, z))
        elapsed = (time.monotonic() - started) * 1000
        score = focus_score(to_array(result, payload))
        rows.append((z, score, elapsed, result))
        print(f"{z:>10.4f} {score:>12.2f} {elapsed:>8.0f}", flush=True)
        if save_dir:
            save_image(result, payload, save_dir / f"z{z:08.4f}.png")
    scores = [row[1] for row in rows]
    best = rows[scores.index(max(scores))][0]
    peak = parabola_peak(zs, scores)
    print(f"best sample: z={best:.4f}")
    print(f"parabola peak: {'z=%.4f' % peak if peak is not None else 'no fit (peak at the edge or flat)'}")
    print("The stage was not moved to the peak.")
    if save_dir:
        with (save_dir / "sweep.csv").open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["z_mm", "score", "round_trip_ms", "t_motion_complete", "t_exposure_start"])
            for z, score, elapsed, result in rows:
                timing = result.get("timing", {})
                writer.writerow([z, score, round(elapsed, 1), timing.get("t_motion_complete"),
                                 timing.get("t_exposure_start")])


def cmd_list(client, args):
    for command in client.call("system.list_commands")[0]["commands"]:
        params = ", ".join(
            f"{name}{'?' if spec.get('optional') else ''}:{spec['type']}" for name, spec in command["params"].items()
        )
        first_line = command["doc"].splitlines()[0] if command["doc"] else ""
        print(f"{command['name']:<22} ({params})  {first_line}")


def cmd_events(client, args):
    client.sock.settimeout(None)
    print("listening for events; Ctrl-C to stop", file=sys.stderr)
    while True:
        header, _ = client.read_message()
        if "event" in header:
            print(json.dumps(header), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--token", help="session token (default: $MFDIG_TOKEN)")
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds to wait for a reply")
    modes = parser.add_subparsers(dest="mode", required=True)

    modes.add_parser("claim", help="claim the session and print node status")
    call = modes.add_parser("call", help="run any command: call CMD key=value ...")
    call.add_argument("cmd")
    call.add_argument("params", nargs="*", help="values are parsed as JSON when possible")
    call.add_argument("--save", help="save an image payload as PNG (plus a .json sidecar)")

    for name in ("step", "sweep"):
        sub = modes.add_parser(name, help="one focus.step" if name == "step" else "focus sweep with scores")
        if name == "step":
            sub.add_argument("--z", type=float, required=True)
            sub.add_argument("--save", help="PNG path for the ROI")
        else:
            sub.add_argument("--z0", type=float, required=True)
            sub.add_argument("--z1", type=float, required=True)
            sub.add_argument("--dz", type=float, required=True)
            sub.add_argument("--save-dir", help="directory for PNGs and sweep.csv")
        sub.add_argument("--settle", type=int, help="settle_ms (default from node config)")
        sub.add_argument("--discard", type=int, help="discard_frames (default from node config)")
        sub.add_argument("--roi", type=parse_roi, help="x,y,w,h sensor pixels (default centred 512x512)")
        sub.add_argument("--format", choices=("y8", "rgb888"), default="y8")
        sub.add_argument("--approach", choices=("from_below", "direct"))

    modes.add_parser("list", help="list commands")
    modes.add_parser("events", help="print async events until interrupted")
    args = parser.parse_args()

    handlers = {"claim": cmd_claim, "call": cmd_call, "step": cmd_step, "sweep": cmd_sweep,
                "list": cmd_list, "events": cmd_events}
    try:
        with Client(args.host, args.port, timeout=args.timeout) as client:
            handlers[args.mode](client, args)
    except NodeError as error:
        print(f"error: {error.code}: {error.message}", file=sys.stderr)
        if error.details:
            print(json.dumps(error.details, indent=2), file=sys.stderr)
        return 1
    except (OSError, ConnectionError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
