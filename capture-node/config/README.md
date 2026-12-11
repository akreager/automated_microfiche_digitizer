# Config

Node configuration files are machine-specific and mounted into the capture container.

The command socket reads a YAML file, validated by [`agent/nodeconfig.py`](../agent/nodeconfig.py). The file has these sections: `node`, `server`, `controller` (dialect, serial port, baud, timeouts, output map with optional 0–255 level templates), `limits`, `feeds`, `relay`, `focus`, `camera`, `staging`, `positions` (named machine positions; so far only `after_home`, where a full `motion.home` ends), and the optional `supervisor`, `job`, `illumination` and `calibration` below. Software settings such as timeouts and the port have defaults. Machine values have none: soft limits, feeds, locked camera exposure and every supervisor and job value must be written in the file.

**`supervisor` and `job`** (DN-MFDIG-16 §9, §5, §6.4) go together; without them the node does not supervise, as on HW2, whose grblHAL has no temperature input yet (Q4). See the [command socket](../agent/server/README.md#supervisor) for the behaviour.

| Key | HW1 | Meaning |
|---|---|---|
| `supervisor.report_interval_s` | 2 | TH0 auto-report interval, `M155 S<n>`: whole seconds, 1–60 |
| `supervisor.stale_reports`, `stale_query_s` | 3, 10 | No reading for 3 intervals: light off, blower 255, `M105`; none within 10 s more: relay drop |
| `supervisor.runaway_c`, `runaway_rise_c`, `runaway_window_s` | 55, 0.2, 30 | The operator's runaway rule (D2) |
| `supervisor.ceiling_c` | null | Optional absolute ceiling; operator decision pending (§9.5) |
| `supervisor.tick_s` | 0.5 (default) | How often the timers are checked |
| `supervisor.blower.setpoint_c` | 40.0 | TH0 held while the light is on (§9.3). Must be above what full blower reaches at the working light level (37.7 °C at P128), or the blower saturates |
| `supervisor.blower.kp`, `ti_s` | 30, 180 | Proportional gain in levels per °C; integral time |
| `supervisor.blower.min_level`, `kick_level`, `kick_ms` | 47, 255, 500 | Minimum running level with the light on (TL-MFDIG-05 R1: the stop level + 16); start kick from off (Q3). A fan that idles at PWM 0, such as a 4-wire fan, may set `min_level` 0 and `kick_ms` 0 (no kick) |
| `supervisor.blower.override_c` | 3 | 255 at or above `setpoint_c + override_c` |
| `supervisor.blower.cool_off_c` | 30 | Light off: 255 until TH0 is below this, then off |
| `supervisor.blower.deadband_levels` | 8 | Smallest change sent, except at a limit |
| `supervisor.blower.send_interval_s` | 2 (default) | At most one `M106` this often (§9.3) |
| `job.link_timeout_s` | 15 | Server link lost after this with no request from the session holder and none in flight |
| `job.light_idle_s` | 60 | Light off after this with no capture |
| `job.light_warmup_ms`, `warmup_max_s`, `settle_band_c`, `settle_s`, `max_pause_s` | 500, 1800, 0.3, 300, 1800 | For the job runner (§6.4, §9.4, §11). `warmup_max_s` from TL-MFDIG-05 R1, which settled at 23.8 min. A job's own `limits.max_pause_s` can only shorten `max_pause_s` |
| `job.focus_tolerance_mm` | 0.075 | Largest leave-one-out miss of a `map` node, or plane residual, before the job falls back to a sweep at every tile (§6.4) |

With a `job` section the loader also requires `controller.stepper_timeout_s` and the calibration entry `focus_window_mm`, below.

**`controller.stepper_timeout_s`** is the stepper idle timeout the controller runs with outside a job, in seconds; 0 keeps the steppers energized. A job turns the timeout off at its start and restores this value at its end (JO-16). HW1.5's Marlin 2.1.2.10 build sets 0 (`DEFAULT_STEPPER_TIMEOUT_SEC 0`); a stock build uses 120. TP-MFDIG-05 JB-02 checks it on the build in use.

Every HW1 value except the operator's runaway rule is a placeholder until TL-MFDIG-05 R1. The loader requires `setpoint_c + override_c` below `runaway_c`, 0 ≤ `min_level` ≤ `kick_level` ≤ 255, positive `kp` and `ti_s`, `cool_off_c` below the setpoint, `ceiling_c` (if set) above `setpoint_c + override_c`, a Marlin dialect, and `backlight` and `led_fan` outputs with level templates. There are no blower-curve or light-on-floor keys; setpoint control replaced them (§9.3, 2026-12-07).

**`illumination.pwm_period_us`** is the light's PWM period (998 µs on HW1, TL-MFDIG-04 R2). Leave it unset for DC drive. `job.submit` rejects an exposure that is not within one sensor line time (the calibration entry `line_time_us`) of a whole number of periods (§9.6).

**`calibration`** records the calibration in force for the dataset (§7.5): each entry has a `value` (any YAML value), a `source` naming the document it comes from, and a `flag` of `measured` or `placeholder`. It does not set the camera or motion. Every job copies it into `dataset.json`. Two entries are read: `focus_window_mm`, `[low, high]` inside `limits.z`, which every focus `z_start` and sweep must stay inside (required with a `job` section), and `line_time_us`, for the PWM check.

`controller.reply_silence_s` (default 5 s) is how long a Marlin line may go without an `ok` or a `busy` keepalive before the node starts a lost-reply recovery. It must be at least 4 s, twice Marlin's 2 s keepalive. `controller.light_off_timeout_s` (default 10 s) bounds a backlight off: unacknowledged by then, the node drops the relay. It must exceed `reply_silence_s` plus 2 s, so a recovery can finish first. See the [command socket](../agent/server/README.md#lost-replies) and TL-MFDIG-04 finding 13.

Set `camera.buffer_count` to an integer from 1 to 4 to request that many buffer sets for the Picamera2 still session. Omitting it requests 2. The count affects memory use and ROI latency ([TL-04 finding 3](../../docs/TL-MFDIG-04.md)). `hw1-marlin.yaml` sets 2, which needs HW1's 384 MiB CMA pool (TL-04 R6, CS-15).

| File | Status |
|---|---|
| [`hw1-marlin.yaml`](hw1-marlin.yaml) | HW1 proposal. Port, baud, relay polarity and backlight command come from the bench record. The backlight `on_level` of 128 (50 %) and the LED blower on FAN0 (`led_fan`) are from the operator, 2026-12-04. The post-home position near the first image of the fiche is from the operator. Limits, feeds, backlash, settle and boot delay are placeholders, and so are the supervisor and job values. Camera exposure is unset here by design; the file points to the 16-period values adopted in TL-MFDIG-03 R2, which the HW1 `node.yaml` uses. |
| [`hw2-grblhal.example.yaml`](hw2-grblhal.example.yaml) | Example only. It shows that the firmware switch is a config change. |
| [`offline-sim.yaml`](offline-sim.yaml) | Simulators, fake relay and fake camera for offline work, with HW1's supervisor values |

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
