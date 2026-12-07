# Config

Node configuration files are machine-specific and mounted into the capture container.

The command socket reads a YAML file, validated by [`agent/nodeconfig.py`](../agent/nodeconfig.py). The file has these sections: `node`, `server`, `controller` (dialect, serial port, baud, timeouts, output map with optional 0–255 level templates), `limits`, `feeds`, `relay`, `focus`, `camera`, `staging` and `positions` (named machine positions; so far only `after_home`, where a full `motion.home` ends). Software settings such as timeouts and the port have defaults. Machine values have none: soft limits, feeds and locked camera exposure must be written in the file.

`controller.reply_silence_s` (default 5 s) is how long a Marlin line may go without an `ok` or a `busy` keepalive before the node starts a lost-reply recovery. It must be at least 4 s, twice Marlin's 2 s keepalive. `controller.light_off_timeout_s` (default 10 s) bounds a backlight off: unacknowledged by then, the node drops the relay. It must exceed `reply_silence_s` plus 2 s, so a recovery can finish first. See the [command socket](../agent/server/README.md#lost-replies) and TL-MFDIG-04 finding 13.

Set `camera.buffer_count` to an integer from 1 to 4 to request that many buffer sets for the Picamera2 still session. Omitting it requests 2. The count affects memory use and ROI latency ([TL-04 finding 3](../../docs/TL-MFDIG-04.md)). `hw1-marlin.yaml` sets 2, which needs HW1's 384 MiB CMA pool (TL-04 R6, CS-15).

| File | Status |
|---|---|
| [`hw1-marlin.yaml`](hw1-marlin.yaml) | HW1 proposal. Port, baud, relay polarity and backlight command come from the bench record. The backlight `on_level` of 128 (50 %) and the LED blower on FAN0 (`led_fan`) are from the operator, 2026-12-04. The post-home position near the first image of the fiche is from the operator. Limits, feeds, backlash, settle and boot delay are placeholders. Camera exposure is unset here by design; the file points to the 16-period values adopted in TL-MFDIG-03 R2, which the HW1 `node.yaml` uses. |
| [`hw2-grblhal.example.yaml`](hw2-grblhal.example.yaml) | Example only. It shows that the firmware switch is a config change. |
| [`offline-sim.yaml`](offline-sim.yaml) | Simulators, fake relay and fake camera for offline work |

Broader configuration categories still to be placed:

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
