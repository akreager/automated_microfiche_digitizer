"""Capture-node entry point.

  gcode, capture   the HW1 one-shot commands, unchanged (see hw1.py)
  serve            run the command socket until SIGTERM or SIGINT
"""

import argparse
import asyncio
import dataclasses
import logging
import signal
import sys


USAGE = """usage: mfdig-agent {gcode,capture,serve} ...

  gcode 'M115'          send one Marlin line and print the reply (HW1 one-shot)
  capture first.png     save one full-resolution PNG (HW1 one-shot)
  serve --config FILE   run the command socket (port 5555 by default)

Run a subcommand with --help for its options. The one-shot commands and
serve both use the camera and serial port; do not run them at the same time.
"""


async def run(config):
    from .server.node import Node
    from .server.socket_server import CommandServer

    node = Node(config)
    server = CommandServer(node)
    await server.start()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    try:
        await stop.wait()
    finally:
        logging.getLogger("mfdig").info("shutting down: relay off, camera closed")
        await server.close()
        await node.shutdown()


def serve(argv):
    from . import nodeconfig

    parser = argparse.ArgumentParser(prog="mfdig-agent serve", description="Run the capture-node command socket.")
    parser.add_argument("--config", required=True, help="node YAML file")
    parser.add_argument("--serial", help="override controller.port (for example a simulator pty)")
    parser.add_argument("--log-level", default="INFO", help="DEBUG logs every controller line (default INFO)")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s.%(msecs)03d %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    try:
        config = nodeconfig.load(args.config)
    except (OSError, nodeconfig.ConfigError) as error:
        print(f"serve: {error}", file=sys.stderr)
        return 2
    if args.serial:
        config = dataclasses.replace(config, controller=dataclasses.replace(config.controller, port=args.serial))
    asyncio.run(run(config))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else None
    if mode in ("gcode", "capture"):
        from . import hw1

        sys.argv = ["mfdig-agent", *argv]
        return hw1.main()
    if mode == "serve":
        return serve(argv[1:])
    print(USAGE, end="", file=sys.stdout if mode in ("-h", "--help") else sys.stderr)
    return 0 if mode in ("-h", "--help") else 2


if __name__ == "__main__":
    sys.exit(main())
