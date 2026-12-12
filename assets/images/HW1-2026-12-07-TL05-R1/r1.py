"""TL-MFDIG-05 R1 on HW1: blower minimum and kick, then a TH0 setpoint hold.

    python3 r1.py blower SERVE_LOG            # light off; asks the operator at each level
    python3 r1.py hold SERVE_LOG --room 21.5  # light P128; cold start
    python3 r1.py hold SERVE_LOG --warm       # the one repeat after halving kp
    python3 r1.py off                         # light off, blower request 0, relay off

SERVE_LOG is the log name deploy-r1.sh printed, e.g. serve-TL05R1-1.log.

Bench rules (handoff-setpoint-supervisor.md Part B): the blower before the
light (the supervisor does it), P128 maximum, stop at 45 C TH0. Never retries
motion; R1 does not home or move. A poller thread reads system.status every
2 s, which keeps the server link up while the operator answers, and turns the
light off at 45 C. Everything received goes to r1-<phase>-<n>.jsonl here.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "capture-node/tools"))
from mfdig_client import Client, NodeError, to_array

PI = "pi_3bplus_01"
HOST = "192.168.0.150"
ROOT = "mfdig-hw1-transfer"
SSH = ["ssh", "-oBatchMode=yes", "-oConnectTimeout=3", PI]
LIGHT = 128                 # P128 maximum
LIMIT_C = 45.0              # bench stop
HOLD_S = 30 * 60            # after TH0 first reaches START_C
START_C = 39.7
BAND_S = 20 * 60            # the band is measured over the last 20 minutes
WARMUP_MAX_S = 25 * 60      # no 39.7 C by then: stop and report
STILL_EVERY_S = 20          # stills keep the light-idle timer (60 s) from turning the light off
ROI = [1772, 1264, 512, 512]
SPIN_S = 3.0                # wait after a level change before asking


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Run:
    """One connection, shared by the main thread and the poller under a lock."""

    def __init__(self, phase):
        n = 1
        while (HERE / f"r1-{phase}-{n}.jsonl").exists():
            n += 1
        self.name = f"r1-{phase}-{n}"
        self.out = open(HERE / f"{self.name}.jsonl", "a", buffering=1)
        self.client = Client(os.environ.get("MFDIG_HOST", HOST), timeout=150)
        self.lock = threading.Lock()
        self.status = None
        self.status_sent = 0.0      # when the request behind self.status was sent
        self.thermal = []           # every thermal event, in order
        self.stop_reason = None
        self._poller = None
        self._halt = threading.Event()
        self.record("start", host=HOST)

    def record(self, kind, **data):
        self.out.write(json.dumps({"t": time.time(), "utc": now(), "kind": kind, **data}) + "\n")

    def _drain(self):
        for event in self.client.events:
            self.record("event", **event)
            if event.get("event") == "thermal":
                self.thermal.append((event.get("t"), event["data"]))
        self.client.events.clear()

    def call(self, cmd, **params):
        with self.lock:
            started = time.time()
            try:
                result, payload = self.client.call(cmd, **params)
            except NodeError as error:
                self._drain()
                self.record("error", cmd=cmd, params=params, error=error.args[0] if error.args else str(error))
                raise
            self._drain()
            self.record("call", cmd=cmd, params=params, ms=round((time.time() - started) * 1000, 1),
                        result=result if cmd != "system.status" else None)
            return result, payload

    def poll(self):
        sent = time.time()
        status, _ = self.call("system.status")
        with self.lock:
            if sent > self.status_sent:     # the poller and the main thread both poll
                self.status, self.status_sent = status, sent
        sup = status.get("supervisor") or {}
        self.record("status", relay=status["relay"]["on"], fault=status["motion"]["fault"],
                    supervisor={k: v for k, v in sup.items() if k != "config"})
        return status

    def start_poller(self, on_status=None):
        def loop():
            while not self._halt.wait(2.0):
                try:
                    status = self.poll()
                    if on_status is not None:
                        on_status(status)
                except Exception as error:      # recorded; the main thread decides
                    self.record("poll_error", error=repr(error))
        self._poller = threading.Thread(target=loop, daemon=True)
        self._poller.start()

    def stop_poller(self):
        self._halt.set()
        if self._poller is not None:
            self._poller.join(timeout=10)

    def th0(self):
        sup = (self.status or {}).get("supervisor") or {}
        return sup.get("th0")

    def close(self):
        self.stop_poller()
        self.record("end", reason=self.stop_reason)
        self.client.close()
        self.out.close()


def power_on(run):
    status = run.poll()
    if status["motion"]["fault"]:
        raise SystemExit(f"latched fault: {status['motion']['fault']}; recover by hand first")
    claim(run)
    if not status["relay"]["on"]:
        run.call("relay.on")
    status = run.poll()
    sup = status["supervisor"]
    if not sup or not sup["running"] or sup["th0"] is None:
        raise SystemExit(f"supervisor not running with a TH0 reading: {sup}")
    print(f"relay on; TH0 {sup['th0']} C; light {sup['light']}; blower {sup['blower']}")
    return status


def claim(run):
    token = os.environ.get("MFDIG_TOKEN")
    run.call("session.claim", **({"token": token} if token else {}))


def blower(run, level):
    result, _ = run.call("io.output", name="led_fan", level=level)
    return result


def ask(prompt, default):
    while True:
        answer = input(f"{prompt} [{'Y/n' if default else 'y/N'}/q] ").strip().lower()
        if answer == "q":
            raise KeyboardInterrupt
        if answer in ("", "y", "n"):
            return default if answer == "" else answer == "y"


def watch_limit(run):
    """Poller hook: light off at the bench limit."""
    def check(status):
        th0 = ((status.get("supervisor") or {}).get("th0"))
        light = ((status.get("supervisor") or {}).get("light") or {}).get("on")
        if th0 is not None and th0 >= LIMIT_C and light:
            run.stop_reason = run.stop_reason or f"bench limit: TH0 {th0} C"
            run.call("io.backlight", level=0)
    return check


# --------------------------------------------------------------- blower test

def cmd_blower(args):
    run = Run("blower")
    results = {"spin_s": SPIN_S}
    try:
        power_on(run)
        run.start_poller(watch_limit(run))
        if run.status["supervisor"]["light"]["on"]:
            run.call("io.backlight", level=0)
        print(f"\nLight off. {args.judge}: answer at each level after {SPIN_S:g} s. q stops.\n")
        blower(run, 0)
        input("Blower off. Press Enter when it has stopped.")
        start = None
        for level in list(range(16, 255, 8)) + [255]:
            blower(run, level)
            time.sleep(SPIN_S)
            if ask(f"level {level:3d}: is the blower turning?", False):
                start = level
                break
        results["start_level"] = start
        run.record("result", start_level=start)
        blower(run, 255)
        time.sleep(SPIN_S)
        ask("level 255: turning? (expect yes)", True)
        stop = None
        last_running = 255
        for level in range(247, 0, -8):
            blower(run, level)
            time.sleep(SPIN_S)
            if not ask(f"level {level:3d}: still turning?", True):
                stop = level
                break
            last_running = level
        results.update(stop_level=stop, lowest_running=last_running)
        run.record("result", stop_level=stop, lowest_running=last_running)
        kicked = None
        for level in range(16, (start or 255) + 1, 8):
            blower(run, 0)
            input(f"\nKick test at {level}: blower off. Press Enter when it has stopped.")
            blower(run, 255)
            time.sleep(0.5)
            blower(run, level)
            time.sleep(SPIN_S)
            if ask(f"kick 255 for 500 ms, then {level:3d}: is it turning?", False):
                kicked = level
                break
        results["kicked_start_level"] = kicked
        run.record("result", kicked_start_level=kicked)
        if stop is not None:
            min_level = stop + 16
            results["proposed"] = {
                "min_level": min_level,
                "kick_needed": start is None or start > min_level,
                "kick_level": 255,
                "kick_ms": 500,
            }
        run.stop_reason = "complete"
    except KeyboardInterrupt:
        run.stop_reason = run.stop_reason or "operator stop"
    finally:
        try:
            blower(run, 0)
        except Exception as error:
            run.record("cleanup_error", error=repr(error))
        results["stop_reason"] = run.stop_reason
        run.record("summary", **results)
        print(json.dumps(results, indent=1))
        (HERE / f"{run.name}-summary.json").write_text(json.dumps(results, indent=1) + "\n")
        run.close()


# --------------------------------------------------------------- setpoint hold

def mean_luma(result, payload):
    image = to_array(result, payload)
    return float(image.mean())


def cmd_hold(args):
    run = Run("hold")
    stills = []
    try:
        status = power_on(run)
        sup = status["supervisor"]
        config = sup["config"]["blower"]
        run.record("config", blower=config, kp=config["kp"])
        th0 = sup["th0"]
        if not args.warm and abs(th0 - args.room) > 2.0:
            raise SystemExit(f"TH0 {th0} C is not within 2 C of the room ({args.room} C): not a cold start")
        print(f"setpoint {config['setpoint_c']} C, kp {config['kp']}, ti_s {config['ti_s']}, "
              f"min_level {config['min_level']}; TH0 {th0} C")
        run.start_poller(watch_limit(run))
        result, _ = run.call("io.backlight", level=LIGHT)
        light_on = time.time()
        run.record("light_on", result=result)
        print(f"light on at P{LIGHT}; blower {result.get('blower')}")
        reached = None
        last_still = 0.0
        while True:
            time.sleep(0.5)
            t = time.time()
            if run.stop_reason:
                break
            if run.status_sent < light_on:
                continue                    # no status since the light came on
            status = run.status or {}
            sup = status.get("supervisor") or {}
            if not status.get("relay", {}).get("on", True) or status.get("motion", {}).get("fault"):
                run.stop_reason = f"relay off or fault: {status.get('motion', {}).get('fault')}"
                break
            if not (sup.get("light") or {}).get("on", True):
                run.stop_reason = "the node turned the light off"
                break
            th0 = sup.get("th0")
            if reached is None and th0 is not None and th0 >= START_C:
                reached = t
                print(f"TH0 {th0} C at {t - light_on:.0f} s: hold starts, {HOLD_S // 60} min")
                run.record("hold_start", th0=th0, after_s=round(t - light_on, 1))
            if run.thermal:
                last = run.thermal[-1][1]
                if last.get("saturated") and last["th0"] > last["setpoint"]:
                    run.stop_reason = "saturated: 255 for more than ti_s with TH0 above the setpoint"
                    break
            if reached is None and t - light_on > WARMUP_MAX_S:
                run.stop_reason = f"TH0 did not reach {START_C} C in {WARMUP_MAX_S // 60} min"
                break
            if reached is not None and t - reached >= HOLD_S:
                run.stop_reason = "complete"
                break
            if t - last_still >= STILL_EVERY_S:
                last_still = t
                try:
                    result, payload = run.call("still.roi", roi=ROI, format="y8")
                    stills.append((t, th0, mean_luma(result, payload)))
                except NodeError as error:
                    print(f"still.roi failed: {error}")
            if int(t) % 60 == 0 and run.thermal:
                last = run.thermal[-1][1]
                print(f"{(t - light_on) / 60:5.1f} min  TH0 {last['th0']:.2f}  level {last['level']}  "
                      f"mode {last['mode']}")
                time.sleep(0.6)
    except KeyboardInterrupt:
        run.stop_reason = run.stop_reason or "operator stop"
    finally:
        try:
            run.call("io.backlight", level=0)
            light_off = time.time()
            run.record("light_off")
            print(f"light off: {run.stop_reason}. Recording the cooling for {args.cool_s} s.")
            end = time.time() + args.cool_s
            while time.time() < end:
                time.sleep(2)
        except (Exception, KeyboardInterrupt) as error:
            run.record("cleanup_error", error=repr(error))
        finally:
            run.stop_poller()
            try:
                run.call("relay.off")
                run.poll()
            except Exception as error:
                run.record("cleanup_error", error=repr(error))
            summary = summarise(run, stills, args.serve_log)
            print(json.dumps(summary, indent=1))
            run.close()


def summarise(run, stills, serve_log):
    name = run.name
    rows = []
    for t, data in run.thermal:
        rows.append({"t": t, **{k: data.get(k) for k in ("th0", "setpoint", "error", "level", "output", "limit",
                                                         "saturated", "mode", "light", "light_level")}})
    with open(HERE / f"{name}-thermal.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["t"])
        writer.writeheader()
        writer.writerows(rows)
    with open(HERE / f"{name}-stills.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["t", "th0", "mean_luma"])
        writer.writerows(stills)
    lit = [r for r in rows if r["light"]]
    summary = {"stop_reason": run.stop_reason, "reports": len(rows), "reports_lit": len(lit)}
    if lit:
        t0 = lit[0]["t"]
        setpoint = lit[0]["setpoint"]
        first = next((r for r in lit if r["th0"] >= setpoint), None)
        start = next((r for r in lit if r["th0"] >= START_C), None)
        summary.update(
            setpoint=setpoint,
            th0_at_light_on=lit[0]["th0"],
            to_setpoint_s=None if first is None else round(first["t"] - t0, 1),
            to_39_7_s=None if start is None else round(start["t"] - t0, 1),
            peak=max(r["th0"] for r in lit),
            overshoot_c=None if first is None else round(max(r["th0"] for r in lit if r["t"] >= first["t"]) - setpoint, 2),
            level_range=[min(r["level"] for r in lit if r["mode"] != "kick"),
                         max(r["level"] for r in lit if r["mode"] != "kick")],
            saturated_reports=sum(1 for r in lit if r["saturated"]),
        )
        last = [r for r in lit if r["t"] >= lit[-1]["t"] - BAND_S]
        if start is not None and lit[-1]["t"] - start["t"] >= BAND_S:
            band = [r["th0"] for r in last]
            levels = [r["level"] for r in last]
            summary["last_20_min"] = {
                "th0": [min(band), max(band)],
                "about_setpoint": [round(min(band) - setpoint, 2), round(max(band) - setpoint, 2)],
                "th0_sd": round(statistics.pstdev(band), 3),
                "level": [min(levels), max(levels)],
                "oscillates": max(abs(x - setpoint) for x in band) > 0.5 or max(levels) - min(levels) > 64,
            }
    if stills:
        lumas = [m for _, _, m in stills]
        summary["stills"] = {"n": len(stills), "mean_luma": [round(min(lumas), 2), round(max(lumas), 2)]}
    if serve_log:
        try:
            text = subprocess.check_output(SSH + [f"cat {ROOT}/logs/{serve_log}"], timeout=30, text=True)
            (HERE / f"{name}-{serve_log}").write_text(text)
            lines = text.splitlines()
            on = max(i for i, l in enumerate(lines) if f"TX M355 S1 P{LIGHT}" in l)
            off = next((i for i in range(on, len(lines)) if "TX M355 S0" in lines[i]), len(lines))
            summary["m106_sends_while_lit"] = sum(1 for l in lines[on:off] if "TX M106" in l or "TX M107" in l)
        except Exception as error:
            summary["serve_log_error"] = repr(error)
    (HERE / f"{name}-summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def cmd_off(args):
    run = Run("off")
    try:
        status = run.poll()
        claim(run)
        if status["relay"]["on"]:
            run.call("io.backlight", level=0)
            blower(run, 0)
            run.call("relay.off")
        print(json.dumps(run.poll()["relay"]))
        run.stop_reason = "off"
    finally:
        run.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="phase", required=True)
    b = sub.add_parser("blower")
    b.add_argument("serve_log")
    b.add_argument("--judge", default="By ear", help="how the operator judges the blower")
    h = sub.add_parser("hold")
    h.add_argument("serve_log")
    group = h.add_mutually_exclusive_group(required=True)
    group.add_argument("--room", type=float, help="room temperature, C: TH0 must be within 2 C")
    group.add_argument("--warm", action="store_true", help="the repeat after halving kp")
    h.add_argument("--cool-s", type=int, default=300, help="record the cooling this long before relay.off")
    sub.add_parser("off")
    args = parser.parse_args()
    {"blower": cmd_blower, "hold": cmd_hold, "off": cmd_off}[args.phase](args)


if __name__ == "__main__":
    main()
