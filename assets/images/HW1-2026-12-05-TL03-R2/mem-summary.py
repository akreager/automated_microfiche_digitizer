#!/usr/bin/env python3
"""Memory (CS-13 style) per capture block, TL-MFDIG-03 run R2.

    mem-summary.py > mem-summary.txt

Reads the mem-TL03R2-*.txt samples beside this script (from the R3
mem-sample.sh, every 0.3 s: host used and available MiB, CmaFree kB and the
agent's VmRSS kB) and reports each light-on capture block from events.csv
(log-extract.py) that the samples cover. The samplers for the exposure
blocks and the overview pass ran in the idle minutes before those blocks, not
during them (the starting ssh waited for the sampler), so those blocks have no
samples.
"""
import calendar
import csv
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load():
    rows = set()
    for path in sorted(HERE.glob("mem-TL03R2-*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            d = dict(p.split("=") for p in parts[1:])
            rows.add((float(parts[0]), int(d["used"]), int(d["avail"]), int(d["cmafree"]), int(d["rss"])))
    return sorted(rows)


def stamp(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp()


def main():
    rows = load()
    with (HERE / "events.csv").open(newline="", encoding="utf-8") as handle:
        events = list(csv.DictReader(handle))
    blocks, on = [], None
    for e in events:
        if e["event"] == "light on" and on is None:
            on = e["utc"]
        elif e["event"] == "light off" and on is not None:
            blocks.append((on, e["utc"]))
            on = None
    first = rows[0][0]
    print(f"{len(rows)} samples, {datetime.fromtimestamp(first, timezone.utc):%H:%M:%S} to "
          f"{datetime.fromtimestamp(rows[-1][0], timezone.utc):%H:%M:%S} UTC")
    print("light on (UTC)        samples  host used (MiB)  lowest available  CmaFree (kB)        agent RSS (MiB)")
    for start, stop in blocks:
        t0, t1 = stamp(start), stamp(stop)
        w = [r for r in rows if t0 <= r[0] <= t1]
        label = f"{start[11:19]}-{stop[11:19]}"
        if not w:
            print(f"{label}   none")
            continue
        print(f"{label}  {len(w):7d}  {min(r[1] for r in w)}-{max(r[1] for r in w):<11d} {min(r[2] for r in w):>8d} MiB"
              f"      {min(r[3] for r in w)}-{max(r[3] for r in w):<12d} {max(r[4] for r in w) // 1024:>6d}"
              f"   (from {datetime.fromtimestamp(w[0][0], timezone.utc):%H:%M:%S})")
    idle = [r for r in rows if all(not (stamp(a) <= r[0] <= stamp(b)) for a, b in blocks)]
    print(f"outside the light-on blocks: host used {min(r[1] for r in idle)}-{max(r[1] for r in idle)} MiB, "
          f"CmaFree {min(r[3] for r in idle)}-{max(r[3] for r in idle)} kB")
    zero = [r for r in rows if r[3] == 0]
    print(f"samples with CmaFree 0 kB: {len(zero)}")


if __name__ == "__main__":
    main()
