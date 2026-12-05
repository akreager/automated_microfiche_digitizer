"""One CSV row per M410 stop in a serve log, TL-MFDIG-04 R3 (finding 2).

    python3 cs10-stops.py < serve-R3-1.log > cs10-stops.csv

trigger_to_m410_ms runs from the client's disconnect (CS-10 A) or from the
start of the motion.stop command (CS-10 B, its log time less its duration).
The two oks are Marlin's replies to the pending M400 and to M410; ok_gap_ms
is the time between the node logging them. next_cmd_ms is the next motion
command's duration as the node logged it, and stall_warning says whether
"stop acknowledgement did not arrive" appeared before it.
"""
import csv
from datetime import datetime
import re
import sys


def when(line):
    return datetime.fromisoformat(line[:23])


def ms(a, b):
    return f"{(b - a).total_seconds() * 1000:.0f}"


def main():
    lines = sys.stdin.read().splitlines()
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["m410_utc", "trigger", "trigger_to_m410_ms", "first_ok_after_m410_ms", "ok_gap_ms",
                  "stopped_cmd", "z_after", "stall_warning", "next_cmd", "next_cmd_ms"])
    for i, line in enumerate(lines):
        if "TX(rt) b'M410" not in line:
            continue
        sent = when(line)
        before = lines[max(0, i - 6):i]
        if any("motion.stop from" in b for b in before):
            trigger = "motion.stop"
            done = next(l for l in lines[i:] if "cmd=motion.stop ok" in l)
            duration = float(re.search(r"ok ([\d.]+) ms", done).group(1))
            start = when(done).timestamp() - duration / 1000
            to_m410 = f"{(sent.timestamp() - start) * 1000:.0f}"
        else:
            trigger = "disconnect"
            to_m410 = ms(when(next(b for b in reversed(before) if "mfdig.server: client" in b and b.endswith("disconnected"))), sent)
        oks, stopped, z, warning, nxt, nxt_ms = [], "", "", "no", "", ""
        for later in lines[i + 1:]:
            if "TX(rt) b'M410" in later:
                break
            if "RX ok" in later and len(oks) < 2:
                oks.append(when(later))
            if "STOPPED" in later and not stopped:
                stopped = re.search(r"cmd=(\S+)", later).group(1)
            m = re.search(r"RX X:\S+ Y:\S+ Z:(\S+)", later)
            if m and not z:
                z = m.group(1)
            if "stop acknowledgement did not arrive" in later:
                warning = "yes"
            m = re.search(r"cmd=(motion\.\w+) \w+ ([\d.]+) ms", later)
            if m and len(oks) == 2 and "STOPPED" not in later:
                nxt, nxt_ms = m.groups()
                break
        out.writerow([line[11:23], trigger, to_m410, ms(sent, oks[0]), ms(oks[0], oks[1]),
                      stopped, z, warning, nxt, nxt_ms])


if __name__ == "__main__":
    main()
