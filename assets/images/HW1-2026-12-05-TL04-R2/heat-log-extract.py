"""Extract the TL-MFDIG-04 R2 light-bed heat log from a DEBUG serve log.

    python3 heat-log-extract.py serve-R2-1.log > heat-log.csv

One row per Marlin M155 auto-report (" C:<temp> /0.00 @:0", TH0 thermistor
taped to the LEDs) or M105 reply, with the case-light PWM level and blower
state that the node last sent before that reading.
"""
import re
import sys

LINE = re.compile(r"^(\S+) DEBUG mfdig\.motion: (TX|RX) (.*)$")
TEMP = re.compile(r"^(?:ok )?C:\s*(-?\d+\.\d+)")


def main(path):
    light, blower = 0, 0
    print("utc,temp_c,light_level,blower")
    with open(path) as fh:
        for raw in fh:
            m = LINE.match(raw.rstrip("\n"))
            if not m:
                continue
            stamp, direction, text = m.groups()
            if direction == "TX":
                if text.startswith("M355"):
                    on = re.search(r"\bS1\b", text)
                    level = re.search(r"\bP(\d+)", text)
                    light = int(level.group(1)) if on and level else (255 if on else 0)
                elif text.startswith("M106 P0"):
                    speed = re.search(r"\bS(\d+)", text)
                    blower = int(speed.group(1)) if speed else 255
                elif text.startswith("M107 P0"):
                    blower = 0
                continue
            t = TEMP.match(text)
            if t:
                print(f"{stamp}Z,{t.group(1)},{light},{blower}")


if __name__ == "__main__":
    main(sys.argv[1])
