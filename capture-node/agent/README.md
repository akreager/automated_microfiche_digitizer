# Agent

Main Python agent process entry point and top-level coordination logic.

Run it as `python3 -m agent serve --config node.yaml`. In the image this is the entrypoint.

| Path | Role |
|---|---|
| `main.py` | Starts `serve`, the command socket. The HW1 bring-up commands `gcode` and `capture` were retired on 2026-12-11: they sent G-code around the controller and encoded PNGs on the node (D1) |
| `nodeconfig.py` | Loads and validates the node YAML. Machine values have no defaults. |
| `server/` | Command socket: framing, sessions, registry and commands ([README](server/README.md)) |
| `motion/` | `MotionController` and firmware dialects ([README](motion/README.md)) |
| `camera/` | `CameraManager`, the only code that opens the camera ([README](camera/README.md)) |
| `hw/relay.py` | Controller power relay through libgpiod |
| `clock.py` | `CLOCK_BOOTTIME`, the shared clock for motion and frame timestamps |
| `errors.py` | Error codes returned to clients |

Job sequencing, staging and transfer to the processing server are not implemented yet. See `staging/`.
