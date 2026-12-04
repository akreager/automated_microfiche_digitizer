"""One-shot controller and camera commands for the Hardware 1 capture node."""

import argparse
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time

from PIL import Image
import serial


TILE_SIZE = (4056, 3040)
SERIAL_SETTLE_SECONDS = 2


def command_line(value):
    # The HW1 firmware's MAX_CMD_SIZE is 96 including its terminating NUL.
    if not re.fullmatch(r"[GMT][0-9]+[ -~]*", value) or len(value) > 95:
        raise argparse.ArgumentTypeError(
            "supply one unnumbered G-, M-, or T-command of up to 95 printable ASCII bytes"
        )
    return value


def positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("timeout must be a finite positive number")
    return seconds


def reply_lines(port, timeout):
    deadline = time.monotonic() + timeout
    pending = b""
    while (remaining := deadline - time.monotonic()) > 0:
        readable, _, _ = select.select([port], [], [], remaining)
        if not readable:
            break
        data = port.read(4096)
        if not data:
            raise RuntimeError("controller disconnected before acknowledging the command")
        *lines, pending = (pending + data).split(b"\n")
        for line in lines:
            yield line.decode("ascii", errors="replace").strip()
        if len(pending) > 8192:
            raise RuntimeError("controller sent an unterminated response")
    raise RuntimeError("timed out waiting for the controller's reply; command outcome is unknown")


def send_gcode(command, device, baud, timeout):
    check_identity = re.match(r"^M0*115(?![.0-9])", command)
    saw_marlin = False
    with serial.Serial(device, baud, timeout=0, write_timeout=timeout, exclusive=True) as port:
        # Opening some USB serial interfaces resets the board. Discard its boot chatter.
        time.sleep(SERIAL_SETTLE_SECONDS)
        port.reset_input_buffer()
        payload = (command + "\n").encode("ascii")
        if port.write(payload) != len(payload):
            raise RuntimeError("incomplete command write; command outcome is unknown")
        for line in reply_lines(port, timeout):
            print(line, flush=True)
            lower = line.lower()
            if lower.startswith(("error:", "!!", "echo:unknown command", "resend:", "rs ")) or lower == "start":
                raise RuntimeError("controller rejected the command or restarted")
            if lower.startswith("firmware_name:marlin"):
                saw_marlin = True
            if lower == "ok" or lower.startswith("ok "):
                if check_identity and not saw_marlin:
                    raise RuntimeError("M115 was acknowledged without a Marlin firmware identity")
                return


def capture(output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"capture destination already exists: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".hw1-") as work:
        tile = Path(work) / "tile.png"
        subprocess.run(
            [
                "rpicam-still", "--nopreview", "--timeout", "2000", "--encoding", "png",
                "--width", str(TILE_SIZE[0]), "--height", str(TILE_SIZE[1]),
                "--output", str(tile),
            ],
            check=True,
            timeout=60,
        )
        with Image.open(tile) as image:
            if image.format != "PNG" or image.size != TILE_SIZE:
                raise ValueError(f"expected a {TILE_SIZE} PNG, received {image.format} {image.size}")
            image.verify()
        with Image.open(tile) as image:
            image.load()
        # Publish the verified tile atomically. A simultaneous capture cannot overwrite it.
        os.link(tile, output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    gcode = modes.add_parser("gcode", help="send one Marlin command and wait for acknowledgement")
    gcode.add_argument("command", type=command_line, help="one G-code line, e.g. 'M115'")
    gcode.add_argument("--port", default="/dev/marlin", help="serial device (default: /dev/marlin)")
    gcode.add_argument("--baud", type=int, default=250000, help="serial baud rate (default: 250000)")
    gcode.add_argument("--timeout", type=positive_seconds, default=10.0, help="reply timeout in seconds")
    still = modes.add_parser("capture", help="capture one full-resolution PNG")
    still.add_argument("output", type=Path, help="new file in an existing output directory")
    args = parser.parse_args()
    try:
        if args.mode == "gcode":
            send_gcode(args.command, args.port, args.baud, args.timeout)
        else:
            capture(args.output)
    except (OSError, ValueError, RuntimeError, SyntaxError, subprocess.SubprocessError) as error:
        print(f"{args.mode}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
