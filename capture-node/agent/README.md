# Agent

Main Python agent process entry point and top-level coordination logic.

Run it as `python3 -m agent {gcode,capture,serve}`. In the image this is the entrypoint.

| Path | Role |
|---|---|
| `main.py` | Dispatches the HW1 one-shot commands (`hw1.py`) and `serve` |
| `hw1.py` | One-shot `gcode` and full-resolution `capture`, unchanged from the HW1 bring-up image |
| `nodeconfig.py` | Loads and validates the node YAML. Machine values have no defaults. |
| `server/` | Command socket: framing, sessions, registry and commands ([README](server/README.md)) |
| `motion/` | `MotionController` and firmware dialects ([README](motion/README.md)) |
| `camera/` | `CameraManager`, the only code that opens the camera ([README](camera/README.md)) |
| `hw/relay.py` | Controller power relay through libgpiod |
| `clock.py` | `CLOCK_BOOTTIME`, the shared clock for motion and frame timestamps |
| `errors.py` | Error codes returned to clients |

Job sequencing, staging and transfer to the processing server are not implemented yet. See `staging/`.
