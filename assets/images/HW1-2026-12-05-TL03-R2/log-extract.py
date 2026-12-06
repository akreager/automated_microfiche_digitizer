#!/usr/bin/env python3
"""TH0 trace and light, blower and home events from serve DEBUG logs.

    log-extract.py serve-TL03R2-1.log serve-TL03R2-2.log [...]

Writes th0.csv (utc, th0_c) from Marlin's M155 auto-reports ("C:<t> /0.00")
and events.csv (utc, event, detail) for the lines sent to the case light
(M355), the FAN0 blower (M106 P0 / M107 P0), the TH0 report (M155), homes
(G28) with the Z home-phase warning, relay changes and camera sessions.
Then it prints the light-on intervals with TH0 at each end.
"""
import csv
from datetime import datetime, timezone
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
STAMP = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}) ")
TEMP = re.compile(r"RX C:(-?\d+\.\d+) /")
EVENTS = [
    (re.compile(r"TX (M355 S1 P\d+)"), "light on"),
    (re.compile(r"TX (M355 S0)"), "light off"),
    (re.compile(r"TX (M106 P0 S\d+)"), "blower on"),
    (re.compile(r"TX (M107 P0)"), "blower off"),
    (re.compile(r"TX (M155 S\d+)"), "TH0 report"),
    (re.compile(r"TX (G28.*)"), "home"),
    (re.compile(r"RX Selected home phase \d+ too close to endstop trigger phase (\d+)"), "home phase warning"),
    (re.compile(r"(relay energized|relay de-energized|relay off|relay on\b.*)"), "relay"),
    (re.compile(r"(camera session (?:opened|closed).*)"), "camera"),
]


def parse(paths):
    temps, events = [], []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            m = STAMP.match(line)
            if not m:
                continue
            t = m.group(1)
            tm = TEMP.search(line)
            if tm:
                temps.append((t, float(tm.group(1))))
                continue
            for pattern, name in EVENTS:
                em = pattern.search(line)
                if em:
                    events.append((t, name, em.group(1)))
                    break
    return temps, events


def seconds(t):
    return datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp()


def th0_at(temps, t):
    before = [x for x in temps if x[0] <= t]
    after = [x for x in temps if x[0] >= t]
    return (before[-1] if before else None), (after[0] if after else None)


def main(paths):
    temps, events = parse(paths)
    with (HERE / "th0.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["utc", "th0_c"])
        writer.writerows(temps)
    with (HERE / "events.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["utc", "event", "detail"])
        writer.writerows(events)
    print(f"{len(temps)} TH0 reports, {temps[0][0] if temps else '-'} to {temps[-1][0] if temps else '-'}; "
          f"{len(events)} events")
    on = None
    total = 0.0
    for t, name, detail in events:
        if name == "light on" and on is None:
            on = t
        elif name == "light off" and on is not None:
            span = seconds(t) - seconds(on)
            total += span
            b0, _ = th0_at(temps, on)
            b1, _ = th0_at(temps, t)
            print(f"light {on[11:]} to {t[11:]} UTC ({span:6.1f} s); TH0 last report before on "
                  f"{b0[1] if b0 else '-'} C, before off {b1[1] if b1 else '-'} C")
            on = None
    print(f"light on in total {total:.1f} s; TH0 range {min(x[1] for x in temps):.2f}-{max(x[1] for x in temps):.2f} C")
    warnings = [d for _, n, d in events if n == "home phase warning"]
    print(f"homes {sum(1 for _, n, _ in events if n == 'home')}, Z home-phase warnings {len(warnings)} "
          f"(trigger phases {', '.join(warnings)})")


if __name__ == "__main__":
    main(sys.argv[1:])
