# Config

Node configuration files are machine-specific and mounted into the capture container. Proposed configuration categories (schema and file format TBD):

| Category | Parameters |
|---|---|
| Identity | Node ID, hardware revision |
| Motion | Firmware type, serial device, baud rate if applicable, timeouts |
| Limits | X/Y/Z travel boundaries and command speed limits |
| Geometry | Scan origin, axis orientation, tile spacing |
| Autofocus | Z window, coarse/fine steps, settle delay |
| Settling | XY/Z delays, optional accelerometers |
| Illumination | Interface and intensity |
| Camera | Capture settings |
| Staging | Path, capacity limits |
| Network | Processing server address |

Controller settings such as steps/mm, motor current, microstepping, acceleration, homing and physical travel limits are calibrated and stored separately on the controller. Maintain reproducible exports under [firmware](../../hardware/firmware/README.md). The capture agent may verify settings but must not overwrite calibrated controller settings on startup. Do not populate unmeasured numerical defaults.
