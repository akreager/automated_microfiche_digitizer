# TL-MFDIG-04 — Capture-node command socket bench log

**Status:** CS-15 passed in R6 on V2: 200 tiles and ten session reopens, with `cma_alloc_fail` 0 → 0. HW1 adopts 384 MiB CMA and two buffers. One lost controller reply was recovered without operator action. R5 had failed on tile 77, when no completion reply reached the node (finding 13). R3 complete. HW1 is qualified for bench use with CS-11 waived by the operator. In run R1 on 2026-12-04, CS-01 to CS-06, CS-08 and CS-10 passed. CS-07 and CS-13 were recorded, CS-09 missed its latency target, and CS-12 was partial. In run R2 on 2026-12-05, on the image from `0cb0082`, CS-01, CS-02, CS-05, CS-06 with levels and CS-10 passed again, and CS-14 and CS-12 passed. R2 also measured the case-light PWM period (998 µs) and logged the light-bed heat with the blower off and on. In run R3 on 2026-12-05, on the image from `577d388`, ten CS-10 stops ran with no stall, so finding 2 is fixed. `still.full` saved unencoded raw tiles with sidecars under the locked controls, with banding at the predicted 0.03 % level. CS-13 was recorded again.

**Paired plan:** [TP-MFDIG-04](TP-MFDIG-04.md)

## Offline checks, 2026-12-04 (not hardware)

On an amd64 workstation with Python 3.13, `python3 -m unittest discover -s capture-node/tests` ran 74 tests. All 68 new socket, controller, dialect, config, YUV and focus-sweep tests passed against both simulators. The 4 serial tests in `test_hw1.py` failed because this workstation rejects 250000 baud on a pty. They also failed on the unchanged tree. A temporary copy of those tests at 115200 baud passed. A separate process run of `fake_marlin.py`, `serve` and `mfdig-cli.py sweep` found the fake camera's peak, saved `still.full`, and turned the relay off on SIGTERM.

The arm64 image was not built in this session, so CS-01 is still open.

## HW1, 2026-12-04, run R1

CS-01 and CS-02 were run over SSH from the workstation, with no motion. Earlier that day, `pinctrl` had driven GPIO22 low, so the controller was already powered. The backlight was still on at `M355 S1 P10` from that session. Timestamps are UTC, which was already 2026-12-05.

**Auto-exposed reference.** At 00:56 UTC, `rpicam-still -n --width 4056 --height 3040 --metadata - -o /dev/null` on the host, with the backlit fiche at the unhomed Z, reported these values. They are the source for the locked camera controls in `node.yaml`:

| ExposureTime | AnalogueGain | DigitalGain | ColourGains [R, B] | ColourTemperature | SensorTemperature |
|---:|---:|---:|---|---:|---:|
| 41 562 µs | 4.0 | 1.00 | [2.441, 2.298] | 3144 K | 21 °C |

**Banding.** The CS-02 still shows horizontal bands with a 36-row period. Its row-mean residual is 0.8 DN RMS against a mean of 148 DN. Two earlier HW1 stills with the light on show the same period. Case-light PWM interacting with the rolling shutter could explain the bands. That cause has not been measured. The 36-row period is too coarse to bias a variance-of-Laplacian score much. Record whether it persists in the locked-exposure ROIs in CS-09, and refer it to DN-MFDIG-15. In the 42 000 µs locked ROI at Z 39.22, the strongest row component is at 86 rows, not 36. The auto-exposed full tile from CS-12 still peaks at 35.9 rows, with 0.59 DN RMS. Because the ROI contains text, this does not isolate the banding.

**Command-socket runs.** `serve` ran with `LOG_LEVEL=DEBUG` in three sessions, with every controller line logged. Run evidence is in [HW1-2026-12-04-TL04-R1](../assets/images/HW1-2026-12-04-TL04-R1/SHA256SUMS).

| Log | Tests | `node.yaml` SHA-256 |
|---|---|---|
| [serve-R1-1.log](../assets/images/HW1-2026-12-04-TL04-R1/serve-R1-1.log) | CS-03 | `ef30c3ea…`, with bare `on:`/`off:` output keys |
| [serve-R1-2.log](../assets/images/HW1-2026-12-04-TL04-R1/serve-R1-2.log) | CS-04, CS-05, CS-07, first CS-06 attempt | `ef30c3ea…` |
| [serve-R1-3.log](../assets/images/HW1-2026-12-04-TL04-R1/serve-R1-3.log) | CS-06 to CS-10, CS-12, CS-13 | `6f0919cc…`, [attached](../assets/images/HW1-2026-12-04-TL04-R1/node.yaml). It is `config/hw1-marlin.yaml` as it was during R1, with the locked camera controls set. The shipped template has since been returned to null controls, with a pointer to these values. The log runs until the heat probe stopped `serve` at 03:30 UTC. It also covers the 50 % checks made after R1. |

**Fiche position.** Homing leaves the camera at X 0, Y 0, which is off the backlight, and every image there is black (0.3 DN at the locked exposure). The operator gave (93.9, 160.2, 42.7) mm as the fiche position. Every image from CS-06 on was taken at X 93.9, Y 160.2.

**Backlight at power-up.** The operator confirmed that the HW1 case light defaults to off at power-up. M115 reports `Cap:EEPROM:0`, so no brightness or state is kept. After each `relay.on`, a client must send `io.backlight on` before imaging. In R1 this was done in CS-06 and in each later script. After R1 the operator set a rule: keep the light off except while capturing.

**XY scale and frame layout.** These were measured after the formal tests. Small X and Y moves at Z 39.22 gave 548 px/mm in X and 570 px/mm in Y. That is about 1.8 µm per pixel and a field of view of about 7.4 × 5.5 mm. Image +x is machine +X, and image up is machine +Y. The camera is rotated about 1.2–1.3° to the machine axes. Returning to X 93.9 from the other side shifted the image by 19 px, so X lost motion is about 35 µm. The correlation peaks were weak, so the 4 % difference between the X and Y scales is unconfirmed. Check X and Y steps/mm before trusting it. A 3 × 3 full-view mosaic, placed with these scales, puts the first frame at about X 89.6–98.2, Y 154.1–160.9 mm. It is a clear frame on dark film, about 8.6 × 6.75 mm, with the next frame starting about 0.8 mm below. A frame is larger than one field of view. [Mosaic](../assets/images/HW1-2026-12-04-TL04-R1/mosaic-3x3-x93.9-y160.2.png) · [scale data](../assets/images/HW1-2026-12-04-TL04-R1/xy-scale.txt)

**Backlight at 50 %, after R1.** After R1, the operator set the case light to 50 % on the TFT, which is about `P128` against the R1 value of `P10`. The node's `io.backlight on` line still sends `M355 S1 P10` and would undo the change. At 03:00 UTC, with the camera at X 93.9, Y 160.2 and Z 48 (defocused on purpose), these checks ran through the socket. The locked R1 controls (41 976 µs, gain 4.0) now saturate: every pixel of the centre 512 × 512 ROI read 254 or more, as did 62 % of a full-frame ROI. `still.full` at 50 % with auto-exposure has a 36-row component of 0.053 % of the mean, against 0.75 % in the CS-02 still at `P10`. That is 14 times smaller and only 2.5 times the noise floor between 20 and 60 rows. This fits case-light PWM at about 1 kHz. At P10 (4 % duty), the R1 exposure of 41.6 ms covered about 41.6 PWM periods, and a first-order model gives about 0.7 % banding in the gamma-encoded image. At 50 %, auto-exposure most likely held at its 10 000 µs stage, which would be a whole number of periods. `rpicam-still` did not record the exposure it chose, so that is an inference. The PWM period and the line time remain unmeasured. The controlled sweep in [pwm-sweep.py](../assets/images/HW1-2026-12-04-TL04-R1/pwm-sweep.py) has not run, because it needs root on the Pi. Afterwards the camera was returned to Z 39.22. [Numbers](../assets/images/HW1-2026-12-04-TL04-R1/pwm50-check.txt) · [row means](../assets/images/HW1-2026-12-04-TL04-R1/pwm50-rowmeans.csv)

**Light-bed heat, blower and thermistor, after R1.** The operator reported that after a few minutes at 50 %, the light bed, the fiche and the glass cover are warm to the touch. A blower now cools the LEDs. The operator identified the wiring: the blower is on FAN0 (`PC6`), the motor-driver cooling fan in the case is on FAN1 (`PC7`), and a thermistor taped to the lights is on TH0 (`PA0`), configured in the firmware as the chamber sensor (DN-MFDIG-14 §3). [heat-probe.sh](../assets/images/HW1-2026-12-04-TL04-R1/heat-probe.sh) then ran on the Pi. It stopped `serve`, which dropped the relay at 03:30 UTC, and powered the controller with `pinctrl`. With no fan command the blower stayed off. The first attempt stopped at its first G-code line, because `run-hw1.sh` only auto-detects a controller whose by-id name contains `marlin`, and HW1 enumerates as `usb-LeafLabs_Maple-if00`. The second attempt passed `MARLIN_DEVICE`. Starting at 03:33:44 UTC, M105 returned `ok C:29.61 /0.00 @:0`, so the flashed build reads the thermistor. The blower started on `M106 P0 S255` and stopped on `M107 P0`. The operator stopped the probe at the FAN1 step and confirmed the FAN1 wiring instead. The light was on at 50 % for the checks at 03:00 UTC and was off by 03:30 UTC at the latest. Room temperature was not recorded, so the 29.6 °C reading does not yet show a temperature rise. No chamber heater is defined, so the firmware only reports this sensor, and `CHAMBER_MAXTEMP` stops nothing. [Probe logs](../assets/images/HW1-2026-12-04-TL04-R1/heat-probe-20261205T033344Z.log)

### Findings

1. **Output keys parsed as booleans.** PyYAML follows YAML 1.1, so it read the bare keys `on:` and `off:` under `controller.outputs.backlight` as `True` and `False`. The loader stored them as the strings `"True"` and `"False"`. `io.backlight on` then returned `UNKNOWN_OUTPUT`, and nothing was sent to the controller. `test_shipped_configs_load` loads each shipped config, but it does not check output keys, and the controller tests build configs from Python dicts. The keys are now quoted in all three config files. After that change, all 74 tests in `capture-node/tests` passed on the workstation (Python 3.14.4). The loader still accepts boolean keys without an error. It should normalize or reject them, and the shipped-config test should check the output states.
2. **Stop acknowledgement race.** After `M410`, Marlin sends two `ok`s about 2 ms apart, one for the pending `M400` and one for the queued `M410`. In CS-10 part B, the second `ok` reached `_on_line` while `_current` still held the `M400` transaction that the first `ok` had resolved. The node discarded it, and `_extra_oks` stayed at 1. The next command, `motion.position`, waited the full `command_timeout_s` (10 s), then logged `stop acknowledgement did not arrive`. Part A happened not to hit the race. No reply was misattributed, but `_on_line` should treat a done transaction as no command in flight.
3. **ROI latency.** Picamera2 delivered full-resolution frames about every 280–325 ms, not at the sensor's frame rate. With `buffer_count` 2, `still.roi` always dropped two frames that began before the request, even with `discard_frames=0`. The minimum is therefore three frames, about 0.9 s.
4. **Two focal planes.** The coarse sweep has two peaks. The fiche emulsion is sharp at Z 39.2, and dust, probably on the glass, is sharp at Z 40.5–40.6. At 0.5 mm steps, variance-of-Laplacian scored them almost equally (19.92 and 19.98). Autofocus needs a window narrow enough to exclude the dust plane, or a way to tell the planes apart. [Coarse sweep ROIs at Z 36, 39, 40.5 and 44](../assets/images/HW1-2026-12-04-TL04-R1/coarse-z36-z39-z40.5-z44.png)
5. **Z home phase.** Marlin printed `Selected home phase 896 too close to endstop trigger phase N. Pick a different phase for Z` on every home, with N = 984, 184, 968 and 440. The fine-sweep peak was Z 39.2245 after the second home and 39.2231 after the fourth, so no focus shift was seen across these homes. The warning still belongs in DN-MFDIG-14 as a firmware setting to review.
6. **`still.full` is auto-exposed.** It reuses the HW1 one-shot `rpicam-still` command, which runs AE and AWB. It does not use the locked ROI controls. The CS-12 tile has a yellow-green cast and a different exposure from the ROIs.
7. **Marlin boot.** USB enumerated 1.9 s after the relay energized. Marlin printed its TMC connection checks at 6.5 s. The agent sent `G21` at 5.0 s, after `boot_delay_s` and `connect_settle_s`, while Marlin was still in setup. The line was acknowledged after setup, and the handshake completed in 7.3 s on all three power-ups.
8. **`hw-smoke.py` does not position X and Y.** It homes, then calls `focus.step` at X 0, Y 0, where HW1 images are black. CS-08 used a client script at the fiche position instead. With `positions.after_home` (added after R1) set, `hw-smoke.py` starts its steps at the fiche.

## Run block

| Field | Entry |
|---|---|
| Run ID, date, operator and image tag/digest | R1, 2026-12-04. Allen at the bench, and Claude over SSH. `mfdig-capture:node`, image ID `sha256:a7789ddb9977e3a7c06a20e649cea35c06edb157f483e386e7e3a86f3ff7b916`, built 2026-12-04T17:04:53Z from `c918311`. `mfdig-node.tar` SHA-256 `de7795056573f96d9f7571550f52031d216c31a68e96a938059d4969ba1da713`, checked on the Pi with `SHA256SUMS-node` |
| Host OS release, kernel, Docker version | Raspberry Pi OS Lite 64-bit (Debian 13 trixie, pi-gen reference 2026-12-03). Kernel `6.18.65+rpt-rpi-v8`. Docker 26.1.5+dfsg1 (Debian package). 904 MiB RAM, CMA 256 MiB |
| `python3-picamera2` and `libcamera` versions | In the container: `python3-picamera2` 0.3.39-1, `libcamera0.8`, `libcamera-ipa` and `python3-libcamera` 0.8.0+rpt20261104-1, `rpicam-apps-lite` 1.15.0-1, `python3-libgpiod` 2.2.1, NumPy 2.2.4, Python 3.13.5. The host's `libcamera0.8` and `rpicam-apps-lite` are the same versions. |
| `node.yaml` (attach), with the source of each machine value | [node.yaml](../assets/images/HW1-2026-12-04-TL04-R1/node.yaml). `limits.z` [0, 100] is the full firmware range. The operator stated that the lens cannot reach the fiche anywhere in Z, that homed Z 0 is about 2 mm from the fiche surface, and that the firmware soft endstops are on. Camera controls come from the auto-exposed reference above. X and Y limits, feeds, backlash, settle time and boot delay remain placeholders. |
| Fiche ID and focus window used | Fiche ID not recorded. Its header reads "KT-…" and "593S/…". At X 93.9, Y 160.2, the fiche-plane focus peak is Z 39.22 (fine-sweep parabola fit), about 0.4 mm wide at half height. Sweeps covered Z 36–50, 38–41 and 38.9–39.6. |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| CS-01 Image build | Pass | The image loaded, and `python3 -m agent --help` ran. The image is 672 MB (671 953 324 B), against 202 MB for `mfdig-capture:hw1`, 3.3 times larger. The archive is 243 MB, against 61 MB. Versions are in the run block. |
| CS-02 One-shot regression | Pass | Both commands used `CAPTURE_IMAGE=mfdig-capture:node`. `run-hw1.sh gcode M115` returned the same `FIRMWARE_NAME` line as TL-MFDIG-03, including the Marlin 2.1.2.1 build date, `MACHINE_TYPE` and UUID. The reply included `Cap:EMERGENCY_PARSER:1` and a final `ok`. `run-hw1.sh capture cs02_node.png` saved a 4056 × 3040 8-bit RGB PNG from the SRGGB12 4056×3040 mode, SHA-256 `957c9b641e0a1f433cf8d240fc5c2874e8e109fe08145e151af0b6b191db61a2`, kept on the Pi. The fiche is backlit and out of focus. |
| CS-03 Relay sequencing | Pass | GPIO22 was low (relay on) before start. The agent requested it at the inactive level 0.6 s after container start, and USB dropped 0.28 s later. On `relay.on`, USB enumerated in 1.91 s, against `boot_delay_s` 3. The controller connected at 7.26 s, as in finding 7. `relay.off` dropped USB in 0.23 s. During `docker stop` with the relay on, the agent dropped the relay on SIGTERM, and USB was gone 0.24 s after the stop was issued. GPIO22 stayed an output driven high after the container exited. |
| CS-04 Preconditions | Pass | With the relay off, `motion.home`, `motion.jog` and `focus.step` returned `RELAY_OFF`. After `relay.on`, before homing, `motion.jog` and `focus.step` returned `NOT_HOMED`. The DEBUG log shows only `G21`, `G90` and `M115` from initialization, plus `M114` from a `motion.position` query. |
| CS-05 Home, jog, limits | Pass, displacement not measured | `G28` took 24.0 s from about Z 41, or about 9 s from Z 5–6. It homes Z first at about 3 mm/s, raises Z to 5.00, then homes X and Y. Z 5.00 corresponds to 5488 counts, or 1097.6 steps/mm. Jog Z +1 mm went to 6585 counts, and −1 mm returned to 5488. +Z moves away from the fiche, consistent with Z-min next to it and focus at Z 39. These requests were refused with `OUT_OF_LIMITS`, and nothing was sent: Z 101, a jog to Z −1, feed 500 mm/min, and X 127. No independent indicator was used. |
| CS-06 Backlight | Pass on retry | The first attempt failed with `UNKNOWN_OUTPUT` (finding 1). After the keys were quoted, `on` sent `M355 S1 P10` and Marlin replied `echo:Case light: 10`. `off` sent `M355 S0`, and Marlin replied `echo:Case light: OFF`. Centre 512 × 512 ROI at the fiche: 176.5 and 178.9 DN with the light on, 2.3 DN with it off. |
| CS-07 Picamera2 in container | Recorded, Picamera2 works | `camera.status` reports backend `picamera2`. The log shows the full-size raw mode, `4056x3040-SBGGR12_1X12`, with a `4056x3040-YUV420` main stream, `buffer_count` 2, AE and AWB off, and `ExposureTime` 42000, `AnalogueGain` 4.0, `ColourGains` (2.44, 2.3). Frames report 41 976 µs. The `rpicam` fallback was not needed. |
| CS-08 focus.step timing | Pass, with a procedure change | Three `focus.step` calls at X 93.9, Y 160.2, 1024 × 1024 centre ROI: Z 39.5, then 39.0 (a downward target, approached via 38.8), then 39.22. Each call met `t_exposure_start ≥ t_settle_end = t_motion_complete + 200 ms`. Results are in the table below and in the node log as `CLOCK_BOOTTIME` ns. [Results](../assets/images/HW1-2026-12-04-TL04-R1/cs08_09.json) and images saved. Run from a client script, not `hw-smoke.py` (finding 8). |
| CS-09 ROI latency | Recorded, target missed | 10 × `still.roi`, 512 × 512, y8, one connection, warm session: median `capture_ms` 890, against a target under 500 ms. See finding 3. |
| CS-10 Watchdog and stop | Pass, with finding 2 | A: `motion.jog Z +5 F60` from Z 39.22. The client was killed with SIGKILL 1.5 s in. The node logged the disconnect at 01:16:30.402 and sent `M410` at 30.404. Z stopped at 40.61, which is 1.39 mm, consistent with an immediate stop. Homed was cleared. B: after re-homing, the same jog from Z 5 was stopped by `motion.stop` from a second, read-only client. The `M410` went out 2 ms after the request, client A got `STOPPED`, Z stopped at 6.36, and homed was cleared. The next command stalled 10 s (finding 2). |
| CS-11 Fault inhibit | Waived by the operator | Operator decision, 2026-12-04: the controller USB cable is enclosed inside the machine body and cannot be reached for an unplug test, and it is unlikely to come loose. The `DISCONNECTED` latch and its inhibit are covered only by the offline tests and have not been exercised on HW1. |
| CS-12 Focus sweep and tile | Partial | Sweeps at X 93.9, Y 160.2 with a 1024 × 1024 centre ROI: [coarse, Z 36–50, 0.5 mm](../assets/images/HW1-2026-12-04-TL04-R1/sweep-coarse-z36-50.csv), and [fine, Z 38–41, 0.1 mm](../assets/images/HW1-2026-12-04-TL04-R1/sweep-fine-z38-41.csv), with a parabola peak at 39.2245. A repeat at Z 38.9–39.6, 0.05 mm, after re-homing peaked at 39.2231. The [full tile at Z 39.22](../assets/images/HW1-2026-12-04-TL04-R1/cs12_full_z39.22.png) is 4056 × 3040, saved in 8.8 s, and its header text is sharp and readable (finding 6). This area has large header type, not fine text, so BL-01 still needs a frame with fine text. |
| CS-13 Memory | Recorded | `docker stats` reports 0 B because this host's kernel does not enable memory cgroup accounting. The figures are host `free -m`, CmaFree and agent RSS instead. Idle `serve`: 381 MiB used, 523 MiB available, CmaFree 74 MB, agent 181 MiB. Picamera2 session open: 451 MiB used, CmaFree 25 MB, at one point 0.6 MB, agent 188 MiB. Through `focus.step` and `still.full` ([samples](../assets/images/HW1-2026-12-04-TL04-R1/cs13-mem.txt)): at most 563 MiB used, at least 341 MiB available, CmaFree down to 256 kB, agent up to 234 MiB. No OOM and no allocation failure. |
| CS-14 Post-home travel | Not run | Added after R1. The R1 image predates `positions.after_home`. |

### focus.step timing

| Z (mm) | t_motion_complete | t_settle_end | t_exposure_start | Margin (ms) | Frames discarded | Score |
|---:|---:|---:|---:|---:|---:|---:|
| 39.50 | 1796433346.419449 | 1796433346.619450 | 1796433347.579814 | 960.4 | 2 | 19.13 |
| 39.00 | 1796433349.212091 | 1796433349.412091 | 1796433349.542459 | 130.4 | 3 | 20.09 |
| 39.22 | 1796433350.746685 | 1796433350.946686 | 1796433351.163771 | 217.1 | 3 | 22.88 |

### still.roi latency

| Backend | ROI | Samples | Median capture_ms | Min | Max |
|---|---|---:|---:|---:|---:|
| Picamera2 | 1772, 1264, 512, 512 | 10 | 890 | 877 | 902 |

**Disposition after R1:** The command socket is qualified for HW1 bench use, with CS-11 waived by the operator. CS-02 to CS-06, CS-08 and CS-10 passed, and CS-07, CS-09 and CS-13 were recorded. CS-09 missed its 500 ms target (finding 3). CS-12 is not a disposition criterion, and BL-01 still needs a fine-text tile. Before unattended sweeps:

- Fix finding 2 and harden the loader for finding 1 in a new image. On that image, run CS-01, CS-02, CS-05, CS-06 and CS-10 again, and run CS-14.
- Replace the placeholder X and Y limits, feeds, backlash, settle time and boot delay in `config/hw1-marlin.yaml` with measured values.
- Narrow `limits.z` to the measured focus window so that sweeps exclude the dust plane (finding 4).
- Measure new locked camera controls at the chosen backlight level, using an exposure that is a whole number of PWM periods once the sweep has measured the period. The R1 controls saturate at 50 %. After R1, `config/hw1-marlin.yaml` gained `io.backlight level`, `on_level: 128` (50 %, operator) and a `led_fan` output for the FAN0 blower. The image on the Pi predates these, so run CS-06 again on the next image. Keep the light off except while capturing (operator). Before going above 50 %, log the thermistor (M105 `C:`) with the light on, with and without the blower, against a recorded room temperature.

## HW1, 2026-12-05, run R2

R2 runs the re-tests from the R1 disposition on the image built from `0cb0082`: CS-01, CS-02, CS-05, CS-06 with levels, CS-10, and the new CS-14. That image rejects bare `on:`/`off:` output keys (finding 1). It does not fix finding 2. R2 also measured the case-light PWM banding and logged the light-bed heat with the blower off and on. Then it set locked camera controls for 50 % and took a fine-text tile. Allen was at the bench, typed every sudo command and confirmed the blower by eye. Claude drove the socket from the workstation and read the logs over SSH. Timestamps are UTC.

CS-01 and CS-02 ran with `serve` stopped. `serve` then ran with `LOG_LEVEL=DEBUG` in two sessions, with every controller line logged. Run evidence is in [HW1-2026-12-05-TL04-R2](../assets/images/HW1-2026-12-05-TL04-R2/SHA256SUMS).

| Log | Tests | `node.yaml` SHA-256 |
|---|---|---|
| [cs02-r2.log](../assets/images/HW1-2026-12-05-TL04-R2/cs02-r2.log) | CS-02 | Not used. One-shot commands. |
| [serve-R2-1.log](../assets/images/HW1-2026-12-05-TL04-R2/serve-R2-1.log) | CS-14, CS-05, CS-06, CS-10, PWM sweep, heat log | `ad2a245c…`, [node-R2-1.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-1.yaml). This is `config/hw1-marlin.yaml` at `0cb0082` (`45208420…`), with null camera controls, plus a `temp_report` output (`M155 S30` / `M155 S0`) for the heat log. |
| [serve-R2-2.log](../assets/images/HW1-2026-12-05-TL04-R2/serve-R2-2.log) | Locked controls, CS-12 at the second frame, fine-text tile | `6b9350e4…`, [node-R2-2.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-2.yaml). This is `node-R2-1.yaml` plus the locked camera controls below. |

**Light.** The operator's rule is to keep the light off except while capturing. During R2 the light was on for about 20 s in CS-02, inside the one-shot sequence from 14:08:46 to 14:09:18. It was on for under 0.5 s in CS-06 (14:13:31). It was on for the heat log, which included the PWM sweep and the camera-control checks (14:30:38–14:47:15). It was also on for 75 s for the fine-text tile (15:01:51–15:03:06). It was turned off after each step.

**Homing and Z scale.** Every home printed the Z home-phase warning from finding 5. The trigger phases were 568, 504, 504, 824, 680, 568, 984 and 808. The Z counts match the configured 1097.5 steps/mm (DN-MFDIG-14): Z 42.70 reads 46863 counts and Z 43.70 reads 47961, which is z × 1097.5 rounded. R1's figure of 1097.6 came from dividing the 5488 counts at Z 5.00 by 5. Those counts are 5487.5 rounded. X 93.90 (8733 counts) and Y 160.20 (14899) match 93 steps/mm.

**Stop timing.** In all three R2 stops the final position fits an immediate stop. In CS-10 A and B, the position Marlin auto-reported about 0.5 s after `M410` was already final. But Marlin's two `ok`s came 1.0 s after `M410`, as they also did in R1, so the `STOPPED` reply arrives about 1 s after the motion has stopped. The finding-2 stall depends on the gap between those two `ok`s:

| Stop | Gap between the `ok`s | Stall |
|---|---:|---|
| R1 CS-10 B | 2 ms | yes |
| R2 CS-10 A | 1 ms | yes, 10.0 s |
| R1 CS-10 A | 4 ms | no |
| R2 CS-10 B | 3 ms | no |
| R2 CS-14 | 4 ms | no |

The stall followed every stop with a gap of 2 ms or less, and none with 3 ms or more. Finding 2 is still open.

**Thermistor auto-report.** M115 reports `Cap:AUTOREPORT_TEMP:1`. `io.output name=temp_report state=on` sent `M155 S30`. From 30 s later, Marlin printed `C:<temp> /0.00 @:0` every 30 s, and `serve` logged each line at DEBUG. Homes, moves and ROI captures ran while reports were on, with no warning, stall or position-parse error. The CS-10 stops came before reporting was turned on. The output is only in the R2 `node.yaml` files, not in the shipped config.

**Case-light PWM sweep.** This ran at X 93.9, Y 160.2, Z 48 (defocused on purpose), with the light at P128 and the blower off. The R1 script, `pwm-sweep.py`, started at 14:30:50 and stopped at 5900 µs with `ExposureTime 5900 us never applied`. The sensor floors exposures to whole lines, and for that request it delivered 5858 µs. That is 42 µs short, outside the script's 40 µs acceptance. The script saves only at the end, so nothing was kept ([console](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep-attempt1-console.txt)). [pwm-sweep-r2.py](../assets/images/HW1-2026-12-05-TL04-R2/pwm-sweep-r2.py) accepts 60 µs, skips an exposure it cannot set, and always saves. It ran from 14:33:12 to 14:34:26, while the thermistor rose from 38.4 to 42.8 °C. It kept all 144 frames, 36 exposures × 4, with a peak of 1972 DN against the 4095 limit. [pwm-analyse.py](../assets/images/HW1-2026-12-05-TL04-R2/pwm-analyse.py) detrends each green row profile and finds the banding period from the exposures up to 2 ms. It takes each frame's lock-in amplitude at that period, then fits A(E) = k·|sin(πE/T)|/(πE/T), the attenuation of the PWM fundamental over an exposure E.

| Quantity | Value |
|---|---|
| Banding period | 36.15 rows |
| PWM period T | 998.0 µs (1.002 kHz) |
| k | 1.317. An ideal 50 % square wave gives 4/π = 1.273. |
| RMS residual of the fit | 0.075 % of the mean |
| Line time, T ÷ period | 27.61 µs |
| Exposure step, from the delivered exposures | 27.63 µs |

The two line-time estimates agree within 0.1 %. The amplitude was 28.0 % at 1.49 ms, 9.3 % at 4.48 ms, and 3.1–4.0 % at the half-period exposures from 10.5 to 13.5 ms. At whole numbers of periods it fell to 0.07–0.43 %, against a noise floor of about 0.02 %. This confirms the R1 explanation: the bands are case-light PWM at about 1 kHz, sampled by the rolling shutter. A request for a whole number of milliseconds is delivered up to 45 µs short, so it is close to whole periods but not exact. Choose the delivered exposure: a request of 7990 µs, for example, gives 7986 µs, which is 8 periods. Level 255, where no PWM is expected, was not measured. [Analysis](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep-analysis.txt) · [per exposure](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep-exposures.csv) · [per frame](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep-frames.csv) · [profiles](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep.npz) · [log](../assets/images/HW1-2026-12-05-TL04-R2/pwm50-sweep-r2.log)

**Light-bed heat.** The TH0 thermistor is taped to the LEDs (operator, R1), so it reads the light bed, not the fiche. The operator set 50 °C as the stop temperature and chose `M155` reporting through `serve` (option A). A watcher on the workstation would have turned the light off at 50 °C. The blower-off phase was still rising quickly at 48 °C, so the same watcher turned the blower on at 48 °C. That threshold was Claude's choice. It kept a light-on, blower-on phase below the operator's stop.

| Phase (UTC) | Light | Blower | Thermistor |
|---|---|---|---|
| 14:16:12–14:30:12 | Off | Off | 22.90–23.13 °C. Room temperature is taken as 23.0 °C from this flat baseline. No thermometer was read. |
| 14:30:38–14:37:13 | P128 | Off | 23.3 to 48.9 °C in 6.5 min, still rising 2.3 °C/min. No plateau below the stop temperature. |
| 14:37:13–14:47:15 | P128 | On, `M106 P0 S255` | 48.9 to 37.7 °C, falling 0.1 °C/min at the end. That is about 14.7 °C above room temperature. |
| 14:47:15–15:00:12 | Off | On | 37.7 to 24.0 °C in 13 min |

At 50 %, then, the blower holds the light bed near 38 °C. Without it, the bed passes 48 °C in under 7 minutes. For the tile, the blower was off after the `serve` restart, and 75 s of light raised the thermistor from 24.0 to 34.2 °C. [Heat log](../assets/images/HW1-2026-12-05-TL04-R2/heat-log.csv), extracted from `serve-R2-1.log` by [heat-log-extract.py](../assets/images/HW1-2026-12-05-TL04-R2/heat-log-extract.py)

**Locked camera controls at 50 %.** At 14:36, in heat phase 2 (P128, thermistor about 47 °C), with the camera at X 93.9, Y 160.2, Z 39.22, `rpicam-still -n --width 4056 --height 3040 --metadata - -o /dev/null` on the host reported:

| ExposureTime | AnalogueGain | DigitalGain | ColourGains [R, B] | ColourTemperature | SensorTemperature |
|---:|---:|---:|---|---:|---:|
| 8373 µs | 1.0 | 1.00 | [2.543, 2.149] | 3340 K | 21 °C |

That exposure is 8.39 PWM periods. Two fixed stills then used those colour gains at 8 and 9 periods (`--shutter 7990` and `--shutter 8990`, with `--gain 1 --awbgains 2.543,2.149`). They delivered 7986 and 8981 µs, and no pixel clipped in any channel. Their 36.15-row components were 0.13 % and 0.18 %, against 0.22 % at neighbouring periods, so there is no banding above the image content. The auto-exposed CS-02 still has 2.4 % at 36.15 rows, against 0.33 % ([row means](../assets/images/HW1-2026-12-05-TL04-R2/stills-50pc-rowmeans.csv)). `node-R2-2.yaml` sets 7990 µs, gain 1.0 and [2.543, 2.149]. `serve-R2-2.log` shows those controls and the full-size `SBGGR12_1X12` mode. The tile reported `exposure_us` 7986. These values are measured, but only for this setup: the light at P128, this fiche and this lens.

**Fine-text tile.** At X 93.9, Y 150.0, below the title frame, the camera sees a parts drawing with small labels, the gap below it, and the top of the next frame. A sweep with `focus.step` over a 1024 × 1024 ROI on the labels peaked at Z 39.169, against 39.22 at Y 160.2 in R1. Every step met the settle condition, with margins of 33–326 ms. The tile was taken at Z 39.17 as a full-sensor `still.roi` in `rgb888`, under the locked controls. It was not taken with `still.full`, which auto-exposes and would band at 50 % (finding 9). At 1:1 the labels are sharp and readable, for example "Slide switch (POWER TYPE) (S31-2131-05)", "AC outlet\* (E03-)" and "CAUTION / RISK OF ELECTRIC SHOCK DO NOT OPEN". The finest print, the panel's compliance paragraph, is only marginally legible. Edges show blue and yellow lateral colour fringes. The tile includes clear base, which is the page, and a dense region, which is the gap between frames. No pixel is clipped, and its 36.15-row component is 0.35 %, against 0.44 % at neighbouring periods. [Tile](../assets/images/HW1-2026-12-05-TL04-R2/bl01-x93.9-y150.0-z39.17.png) · [metadata](../assets/images/HW1-2026-12-05-TL04-R2/bl01-x93.9-y150.0-z39.17.json) · [1:1 crop](../assets/images/HW1-2026-12-05-TL04-R2/bl01-crop-labels-1to1.png) · [sweep](../assets/images/HW1-2026-12-05-TL04-R2/cs12-sweep-x93.9-y150.0-z38.8-39.7.csv)

### Findings, R2

Findings 1 to 8 are from R1. Finding 1 is fixed in this image. Finding 2 reproduced in CS-10 A. Findings 3 to 8 were not re-tested, apart from the finding-5 warning, which appeared on every home.

9. **Auto-exposed stills band at 50 %.** Finding 6 now affects image quality. Auto-exposure chose 8373 µs at Z 39.22, which is not a whole number of PWM periods, and the auto-exposed CS-02 still shows 2.4 % banding at 36.15 rows. `still.full` and the one-shot `capture` should use the locked controls, at an exposure that is a whole number of periods.
10. **The blower must run while the light is on at 50 %.** Without the blower, the thermistor reached 48.9 °C after 6.5 min and was still rising 2.3 °C/min. With the blower it settled near 37.7 °C. The node does not switch the blower with the light. Whether it should is an open question for the operator.

### Run block, R2

| Field | Entry |
|---|---|
| Run ID, date, operator and image tag/digest | R2, 2026-12-05. Allen at the bench, and Claude over SSH and the socket. `mfdig-capture:node`, image ID `sha256:620790a330764914396f4321ade902c32a533950c189087fbfd74c0c2c4348e1`, created 2026-12-05T03:51:35Z. The operator built it from `0cb0082`. `mfdig-node.tar` SHA-256 `34db74e8f5cee8e2af2c0dee1df449090e6916f8f54468df134f4fe69116378e`, checked on the Pi with `sha256sum` |
| Host OS release, kernel, Docker version | Unchanged from R1: Debian 13 trixie, kernel `6.18.65+rpt-rpi-v8`, Docker 26.1.5+dfsg1. Host `rpicam-apps` v1.15.0. |
| `python3-picamera2` and `libcamera` versions | Unchanged from R1 (`dpkg-query -W` in the container): `python3-picamera2` 0.3.39-1; `libcamera0.8`, `libcamera-ipa` and `python3-libcamera` 0.8.0+rpt20261104-1; `rpicam-apps-lite` 1.15.0-1; `python3-libgpiod` 2.2.1-2+deb13u1; `python3-numpy` 2.2.4; Python 3.13.5 |
| `node.yaml` (attach), with the source of each machine value | [node-R2-1.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-1.yaml) and [node-R2-2.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-2.yaml). The limits and `positions.after_home` have the same sources as in R1, from the operator. `on_level` 128 and `led_fan` are from the operator, 2026-12-04. The camera controls are the R2 measurement above. The X and Y limits, feeds, backlash, settle time and boot delay are still placeholders. |
| Fiche ID and focus window used | Fiche ID not recorded. Its header reads "KT-593/ 593S/1050L". At X 93.9, Y 150.0, below the title frame, the fiche is in focus at Z 39.169 (fine sweep from 38.8 to 39.7 in 0.05 mm steps). |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| CS-01 Image build | Pass | The image ID matches the config digest of the built archive. It is 671 970 304 B, against 671 953 324 B in R1 and 201 813 178 B for `mfdig-capture:hw1`. `python3 -m agent --help` ran. Versions are in the run block and match R1. |
| CS-02 One-shot regression | Pass | Run from 14:08:46 to 14:09:18 with `CAPTURE_IMAGE=mfdig-capture:node` and `MARLIN_DEVICE` set. The controller was powered with `pinctrl` inside the operator's sudo command. `run-hw1.sh gcode M115` returned a `FIRMWARE_NAME` line byte-identical to the 2026-12-03 bring-up log, then `ok`. `M355 S1 P128` replied `echo:Case light: 128`. `run-hw1.sh capture cs02_r2.png` saved a 4056 × 3040 8-bit RGB PNG, SHA-256 `3363ac6c0dab05c111ed51de7a19e5fdf4dc1eb0b63fe8ab14dece748f68f065`, kept on the Pi. `M355 S0` replied `OFF`, and the relay was then turned off. |
| CS-05 Home, jog, limits | Pass, displacement not measured | The first `G28` took 23.1 s from about Z 39.2. Jogging Z +1 mm went from 46863 to 47961 counts, and −1 mm returned to 46863 (see the Z-scale paragraph). These requests were refused with `OUT_OF_LIMITS`, and nothing was sent: Z 101, a jog of −50 mm from Z 42.7, feed 500 mm/min, and X 127. No independent indicator was used. |
| CS-06 Backlight and outputs | Pass | `state=on` sent `M355 S1 P128`, and Marlin replied `echo:Case light: 128`, with level 128. `level=64` sent `M355 S1 P64` and got `echo:Case light: 64`. `level=0` sent `M355 S0` and got `echo:Case light: OFF`, with state `off` and level 0. `level=256` returned `INVALID_PARAMS`, and nothing was sent. `io.output name=led_fan state=on` sent `M106 P0 S255`, and the operator confirmed that the blower ran. `state=off` sent `M107 P0`, and the operator confirmed that it stopped. The camera did not image the light during this sequence, because `node-R2-1.yaml` has no camera controls. Later captures imaged the lit fiche after each `io.backlight on`. |
| CS-10 Watchdog and stop | Pass, with finding 2 | **A:** the same jog as R1, `motion.jog Z +5 F60` from Z 39.22. The client was killed with SIGKILL at 14:14:15.608. The node logged the disconnect at 15.609 and sent `M410` at 15.611. Z stopped at 40.55, after 1.33 mm. Homed was cleared, and the jog returned `STOPPED`. The next command waited 10.0 s and logged `stop acknowledgement did not arrive; continuing` (finding 2). **B:** after `motion.home after_home=false`, the same jog from Z 5 was stopped by `motion.stop` from a second, read-only client. `M410` went out 1 ms after the request. Z stopped at 6.36, as in R1. Client A got `STOPPED`, and homed was cleared. The next command took 12 ms. |
| CS-12 Focus sweep and tile | Pass, with a procedure change | The sweep and the tile are described above. The peak is Z 39.169. The full tile is readable at the peak. It was a full-sensor `still.roi` under the locked controls, not `still.full` (finding 9). The tile is input for BL-01 in TL-MFDIG-03. It was taken through the socket's Picamera2 path, not with standalone `rpicam-still`. |
| CS-14 Post-home travel | Pass | **Full home** from unhomed, at 14:10:27: `G28` took 23.1 s. The log then shows `homed; travelling to positions.after_home`, followed by one `G1 X93.9 Y160.2 Z42.7 F3000`, which took 12.9 s. The fresh `M114` read `X:93.90 Y:160.20 Z:42.70`, and the reply had `after_home: [93.9, 160.2, 42.7]`. **`axes=["Z"]`:** sent `G28 Z` (17.7 s) with no travel. X and Y stayed at 93.9 and 160.2, Z was 0.00, and `after_home` was null. **`after_home=false`:** `G28` (9.9 s) with no travel, ending at X 0, Y 0, Z 5.00, with `after_home` null. **Stop:** the travel started at 14:12:09.949. `motion.stop` came from a second client 4.3 s into the travel, and `M410` went out 1 ms later. The home returned `STOPPED`, `M114` read X 30.48, Y 52.00, Z 17.24, short of the target, and homed was cleared. The next command did not stall. |
| CS-03, CS-04, CS-07 to CS-09, CS-11, CS-13 | Not repeated | Not required by the R1 disposition. `serve-R2-2.log` shows Picamera2 opening the full-size raw mode with the locked controls (CS-07). The CS-12 sweep steps met the CS-08 timing condition. |

**Disposition after R2:** HW1 is still qualified for bench use, with CS-11 waived by the operator. On the image from `0cb0082`, every re-test from the R1 disposition passed: CS-01, CS-02, CS-05, CS-06 with levels, and CS-10. CS-14 passed. Before unattended sweeps:

- Fix finding 2. R2 shows that the stall follows when Marlin's two `ok`s arrive 2 ms or less apart.
- Replace the placeholder X and Y limits, feeds, backlash, settle time and boot delay (finding 7) with measured values.
- Narrow `limits.z` to the measured focus window, which excludes the dust plane (finding 4). The fiche-plane peak was Z 39.22 at Y 160.2 and Z 39.169 at Y 150.0, so allow for variation across the fiche.
- Make `still.full` and the one-shot `capture` use the locked controls (findings 6 and 9). Keep every locked exposure a whole number of PWM periods of the delivered value. The measured period is 998 µs, and the line step is 27.6 µs.
- Run the blower whenever the light is on at 50 % (finding 10). Before going above 50 %, log the heat at the new level with the blower on, and check whether level 255 removes the banding.
- The shipped `config/hw1-marlin.yaml` keeps null camera controls, with a pointer to the R2 values. The `temp_report` output stays in the R2 `node.yaml` files only.

## HW1, 2026-12-05, run R3

R3 tests the image built from `577d388`. That image fixes finding 2 (`af31259`, with the regression test `fae64cd`). Its `still.full` now takes the frame from the locked Picamera2 session and writes the raw Bayer buffer unencoded, with a JSON sidecar (`795c983`, `577d388`). This answers findings 6 and 9 and follows the draft DN-MFDIG-16 decision D1 that capture nodes do no encoding. R3 repeats CS-10 five times each way. It then takes `still.full` tiles at the R2 fine-text position and checks them on the workstation with `capture-node/tools/raw2png.py`. Allen built, copied and loaded the image and started `serve`. Claude drove the socket from the workstation and read the logs over SSH. Timestamps are UTC.

Run evidence is in [HW1-2026-12-05-TL04-R3](../assets/images/HW1-2026-12-05-TL04-R3/SHA256SUMS). The three raw tiles and the PNG of tile a are over 1 MB. They are in `~/Documents/mfdig/evidence/HW1-2026-12-05-TL04-R3/` and listed in [SHA256SUMS.evidence](../assets/images/HW1-2026-12-05-TL04-R3/SHA256SUMS.evidence).

| Log | Tests | `node.yaml` SHA-256 |
|---|---|---|
| [serve-R3-1.log](../assets/images/HW1-2026-12-05-TL04-R3/serve-R3-1.log) | CS-10, `still.full`, CS-13 | `6b9350e4…`, unchanged from R2: [node-R2-2.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-2.yaml) |

**Light.** The light was on twice at P128. It was on for 6.4 s from 21:26:12.670, for the focus step and tile a, and for 5.4 s from 21:29:22.489, for tiles b and c. Each time the node sent `M106 P0 S255` about 75 ms before `M355 S1 P128`, and `M107 P0` about 75 ms after `M355 S0`. Nobody checked the blower by eye during R3. The relay was turned off at the end of the run, at 21:35:08.

**Homing.** All 11 homes printed the finding-5 Z home-phase warning. The trigger phases were 648, 488, 568, 552, 728, 744, 72, 56, 24, 56 and 184.

**Stop timing.** Each CS-10 A stop killed the jogging client with SIGKILL 1.5 s into `motion.jog Z +5 F60` from Z 39.22, after a full home and a move. Each CS-10 B stop sent `motion.stop` from a second, read-only client 1.5 s into the same jog from Z 5, after `motion.home after_home=false`. Every home was a separate, explicit command. [cs10.sh](../assets/images/HW1-2026-12-05-TL04-R3/cs10.sh) ran each stop, and [cs10-stops.py](../assets/images/HW1-2026-12-05-TL04-R3/cs10-stops.py) took the figures from the log ([per stop](../assets/images/HW1-2026-12-05-TL04-R3/cs10-stops.csv)).

| Stop | `M410` sent | Trigger to `M410` | Gap between the `ok`s | Next `motion.position` | Z after |
|---|---|---:|---:|---:|---:|
| A1 | 21:19:17.438 | 3 ms | 3 ms | 15.6 ms | 40.55 |
| A2 | 21:20:09.301 | 3 ms | 3 ms | 16.1 ms | 40.54 |
| A3 | 21:21:19.701 | 3 ms | 2 ms | 15.7 ms | 40.54 |
| A4 | 21:22:10.229 | 3 ms | 2 ms | 15.2 ms | 40.55 |
| A5 | 21:22:57.867 | 3 ms | 2 ms | 16.2 ms | 40.52 |
| B1 | 21:23:30.338 | 0 ms | 4 ms | 20.8 ms | 6.40 |
| B2 | 21:23:50.799 | 1 ms | 3 ms | 13.2 ms | 6.39 |
| B3 | 21:24:04.922 | 1 ms | 2 ms | 14.0 ms | 6.38 |
| B4 | 21:24:24.506 | 0 ms | 4 ms | 13.2 ms | 6.59 |
| B5 | 21:24:38.804 | 2 ms | 3 ms | 13.1 ms | 6.38 |

In every stop Marlin's two `ok`s came 1.0 s after `M410`, as in R1 and R2. Every jog returned `STOPPED`, and homed was cleared. Five stops had the `ok`s 2 ms apart. In R1 and R2, every stop with a gap of 2 ms or less stalled. In R3 none stalled: the next command took 13–21 ms, and `stop acknowledgement did not arrive` never appeared. A3 has the same log pattern as the stalled R2 stop: `RX ok`, the `STOPPED` reply, then the second `RX ok` 2 ms later. In B4 the stop request reached the node 213 ms after the node refused the second client's session claim. The delay was in the client, and Z ran 0.2 mm further. As in the other stops, the node sent `M410` within 2 ms of the request. Finding 2 is fixed.

**`still.full`.** After a full home and `motion.move x=93.9 y=150.0`, the blower and then the light went on. `focus.step z=39.17` opened the camera session, and `still.full` took tile a 0.2 s after the step returned. The light went off, then the blower. About 3 minutes later, with no motion in between, tiles b and c were taken back to back with the blower and light on, for the banding check below.

| Tile | Camera session | Exposure start after settle end | Frames discarded | Capture | Write | Total |
|---|---|---:|---:|---:|---:|---:|
| a | Open, from the focus step | 220.0 ms | 3 | 1007 ms | 1227 ms | 2257 ms |
| b | Opened by this call | 1010.1 ms | 2 | 1790 ms | 1220 ms | 3027 ms |
| c | Open | 123.0 ms | 3 | 876 ms | 1298 ms | 2196 ms |

Each tile is `SBGGR12_CSI2P`, 4056 × 3040, with a stride of 6112 and 18 580 480 bytes. The sidecar takes these from the stream configuration. They match the configuration that Picamera2 logged when the session opened, and the R2 value. The sidecar gives BGGR order, `CSI2P` packing, a bit depth of 12, and a black level of 256 DN at every site, from `SensorBlackLevels` 4096 on the 16-bit scale. The delivered exposure was 7986 µs for a 7990 µs request, with analogue gain 1.0, digital gain 1.0005 and colour gains [2.543, 2.149]. In each tile `t_exposure_start` (`SensorTimestamp` − `ExposureTime`) is later than `t_settle_end`.

`still.full` waits `settle_ms` (200 ms) after the completion barrier of its own stationary check. It therefore waits 200 ms even when the machine has been still for longer, as it had been for tile a. With two full-size streams, Picamera2 delivered frames about every 277 ms, as in R1 (finding 3). The write column covers the SHA-256 and the synced, exclusive publication of both files to the SD card.

The session stayed open after each `still.full`: `camera.status` reported mode `still_session`. It closed about 30 s after the last capture, at 21:26:48.434 and 21:29:57.116. On the bench, `still.full` returned `FILE_EXISTS` for a name already used, and `INVALID_PARAMS` for `../escape.raw` and for `probe.png`, all before any capture. The `probe.png` call, made before `relay.on`, also showed that `serve` ran the new image.

**Conversion and legibility.** On the workstation, `raw2png.py` matched each tile's SHA-256 to its sidecar ([report](../assets/images/HW1-2026-12-05-TL04-R3/raw2png-r3.txt)). No raw pixel is clipped. The highest value in any tile is 1607 DN, against a 4095 DN white level. Converting tile a to a 4056 × 3040 RGB PNG took 7.0 s, with an 832 MiB peak RSS, and clipped no value. At 1:1 the labels read as in R2, for example "Slide switch (POWER TYPE) (S31-2131-05)", "AC outlet\* (E03-)" and "AC power cord (E30-)". Edges show the same lateral colour fringes. The PNG has no colour matrix, denoise or tone curve, so it looks flatter than R2's ISP tile. [1:1 crop](../assets/images/HW1-2026-12-05-TL04-R3/r3-bl01-crop-labels-1to1.png) · [tile a sidecar](../assets/images/HW1-2026-12-05-TL04-R3/r3-bl01-x93.9-y150.0-z39.17.json) · PNG and raw tiles in the evidence folder

**Banding.** [tile-banding.py](../assets/images/HW1-2026-12-05-TL04-R3/tile-banding.py) runs the R2 check ([output](../assets/images/HW1-2026-12-05-TL04-R3/tile-banding.txt)). On the R2 tile it reproduces R2's figures: 0.345 % at 36.145 rows, against a 0.436 % median at the neighbouring periods. On the raw green sites of tile a, the 36.145-row component is 0.569 %, against a 0.382 % neighbour median. That is above its neighbours, which the R2 tile was not. But in one tile, image content dominates every period. Over 28–46 rows, tile a's amplitude has a median of 0.448 %, a 90th percentile of 0.919 % and a maximum of 1.056 % at 40.05 rows, with no peak at 36.145. Tiles b and c give the same figures within 0.03 %. The gamma-encoded PNG of tile a gives 0.358 %, close to the R2 tile, which is also gamma-encoded.

Banding and content can be separated with two frames of the same scene. The content is the same in both, but the PWM phase changes from frame to frame. Tiles b and c were 2.3 s apart and did not move against each other (−0.01 rows, +0.02 columns), so dividing one row profile by the other cancels the content. The ratio has 0.363 % rms. Its 36.145-row component is 0.041 %, against a median of 0.015 % over 20–60 rows. Its largest component over that range is 0.049 % at 36.30 rows. That residual is the difference between the two frames' PWM banding. The R2 fit predicts 0.033 % in each frame at 7986 µs, which is 8.002 periods, so the difference between two frames can be up to 0.07 %. The locked tile therefore bands at the level R2 predicts. That is about 1/70 of the auto-exposed R2 still (2.4 %), and far below the image content.

**Tile shift.** Tile a and tile b are 3 minutes apart, with no commanded motion between them, but the image moved by −0.96 rows and −2.99 columns. The ratio of their profiles has 1.31 % rms, against 0.36 % between b and c (finding 11).

**Memory (CS-13).** [mem-sample.sh](../assets/images/HW1-2026-12-05-TL04-R3/mem-sample.sh) logged host `free -m`, CmaFree and the agent's VmRSS every 0.3 s ([samples](../assets/images/HW1-2026-12-05-TL04-R3/cs13-mem-R3.txt), and a second sampler over the second session, [cs13-mem-R3b.txt](../assets/images/HW1-2026-12-05-TL04-R3/cs13-mem-R3b.txt)).

| Phase (UTC) | Host used | Lowest available | CmaFree | Agent RSS |
|---|---:|---:|---|---:|
| Idle, 21:25:13–21:26:14 | 388–392 MiB | 512 MiB | 85.3–86.5 MB | 184 MiB |
| Session open: focus step and tile a, 21:26:15–21:26:19 | up to 495 MiB | 409 MiB | down to 4.3 MB | up to 207 MiB |
| Session idle, 21:26:19–21:26:48 | 467–494 MiB | 410 MiB | 4.8–19.6 MB | 189 MiB |
| Closed, 21:26:48–21:29:22 | 394–417 MiB | 487 MiB | 77.6–91.0 MB | 189 MiB |
| Session open: tiles b and c, 21:29:23–21:29:30 | 468–487 MiB | 417 MiB | 0 kB from 21:29:24.8 to 21:29:27.1, otherwise up to 29.6 MB | up to 207 MiB |
| Session idle, 21:29:30–21:29:57 | 481–492 MiB | 412 MiB | 120–324 kB | 207 MiB |
| Closed, to 21:32:12 | 405–412 MiB | 492 MiB | 71.7–74.9 MB | 207 MiB |

In R1, `still.full` ran `rpicam-still`. It reached 563 MiB used, at least 341 MiB available, CmaFree down to 256 kB and the agent up to 234 MiB. In R3 the host stayed below 495 MiB used. But the open session left CmaFree at 0 kB for 2.3 s, then under 0.4 MB while idle. Nothing failed, and the log has no allocation error. After the second session the agent's RSS stayed at 207 MiB, against 189 MiB after the first.

### Findings, R3

Finding 2 is fixed. `still.full` now uses the locked controls, which answers findings 6 and 9 for `still.full`. The one-shot `capture` still auto-exposes by decision: it is the CS-02 regression. Finding 5's warning appeared on every home.

11. **Tiles move between captures with no motion.** Over 3 minutes at X 93.9, Y 150.0, Z 39.17, the image moved 0.96 rows and 2.99 columns. Two tiles 2.3 s apart did not move. The light was off between the two sets of tiles, and the cause was not investigated. It could be the light bed, fiche or glass warming and cooling, or the mechanics settling after the move.

### Run block, R3

| Field | Entry |
|---|---|
| Run ID, date, operator and image tag/digest | R3, 2026-12-05. Allen at the controls for the build, load and `serve` start, and Claude over SSH and the socket. `mfdig-capture:node`, built by the operator from `577d388` with a clean tree, created 2026-12-05T21:09:21Z. Image config digest in the archive: `sha256:bb0c496dbe9ff859b6e9579845c0633724f6f8fccfcad7f3cee8a206ac6a186f`. `mfdig-node.tar` SHA-256 `4f154f23b6a60a8a3b7e1a3ab591444147070abdb557a1ed8e43289f6a04fabc`, the same on the workstation and on the Pi. The loaded image ID was not read, because `docker images` needs sudo. The new `still.full` path error showed that `serve` ran this image. |
| Host OS release, kernel, Docker version | Unchanged: Debian 13 trixie, kernel `6.18.65+rpt-rpi-v8`, Docker 26.1.5+dfsg1, host `rpicam-apps` v1.15.0 |
| `python3-picamera2` and `libcamera` versions | `system.info` reports Picamera2 0.3.39 and Python 3.13.5, and the log shows libcamera v0.8.0+rpt20261104, as in R2. The container's package list was not read again. |
| `node.yaml` (attach), with the source of each machine value | Unchanged from R2: [node-R2-2.yaml](../assets/images/HW1-2026-12-05-TL04-R2/node-R2-2.yaml), `6b9350e4…`. The camera controls are R2's measured values, and the placeholders listed in R2 remain. |
| Fiche ID and focus window used | The fiche and position of R2's tile: X 93.9, Y 150.0, Z 39.17. The focus was not swept again. |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| CS-10 Watchdog and stop | Pass, finding 2 fixed | Five A stops (SIGKILL of the jogging client) and five B stops (`motion.stop` from a second client), with explicit homes between them. `M410` went out 0–3 ms after the trigger. The `ok`s were 2–4 ms apart, five of them 2 ms apart. No stop stalled, and the next command took 13–21 ms. See the stop-timing table above. |
| CS-12 Focus sweep and tile | Pass, tile only | No sweep: the R2 focus was used. Three `still.full` tiles at X 93.9, Y 150.0, Z 39.17, raw `SBGGR12_CSI2P` with `mfdig.still/1` sidecars, taken under the locked controls at 7986 µs. Nothing was clipped, and the labels are readable at 1:1. Banding at 36.15 rows is at the level the R2 model predicts. Each tile took 2.2 s with the session open and 3.0 s when the call opened it. `FILE_EXISTS` and the path checks held on the bench. |
| CS-13 Memory | Recorded | See the memory table above. At most 495 MiB used and at least 409 MiB available. CmaFree reached 0 kB for 2.3 s with the session open. No OOM and no allocation failure. |
| CS-01 to CS-09, CS-11, CS-14 | Not repeated | Not needed for these two changes. The image build is recorded in the run block. |

**Disposition after R3:** HW1 is still qualified for bench use, with CS-11 waived by the operator. Finding 2 is fixed: in ten stops, five of them with the `ok`s 2 ms apart, the next command never stalled. `still.full` now saves the tile under the locked controls, as an unencoded raw frame with a sidecar, with banding at the predicted 0.03 % level. Before unattended sweeps:

- Replace the placeholder X and Y limits, feeds, backlash, settle time and boot delay with measured values (finding 7).
- Narrow `limits.z` to the measured focus window (finding 4).
- Run the blower whenever the light is on at 50 % (finding 10). Giving the node control of both is a separate change under DN-MFDIG-16 section 9. Before going above 50 %, log the heat with the blower on, and check whether level 255 removes the banding.
- Decide whether `still.full` should wait `settle_ms` after its own stationary check when the machine has not just moved. That wait costs 200 ms per tile.
- Measure how far tiles move over time, with the light on and off, before stitching relies on commanded positions (finding 11).
- Watch CmaFree and the agent's RSS through the first long run of tiles, because the open session leaves less than 0.4 MB of CMA free.

## HW1, 2026-12-06, run R4 — camera memory and 200-tile soak

R4 stopped after both screens failed the 20 MB free CMA criterion. CS-15 failed at screening. The 200-tile soak was not run. Times below are UTC. Allen handled privileged deployment. Codex used SSH and the command socket. The [run directory](../assets/images/HW1-2026-12-06-TL04-R4/) contains the driver, analysis code, host records, call and memory logs, configurations and checksums. Large evidence is under `~/Documents/mfdig/evidence/HW1-2026-12-06-TL04-R4/`. [SHA256SUMS.evidence](../assets/images/HW1-2026-12-06-TL04-R4/SHA256SUMS.evidence) identifies each copied file.

| Run parameter | Value |
|---|---|
| Image | `mfdig-capture:node` built from `6f36c74`, ARM64, archive config digest `sha256:3a0d475e11d40811d1045c3335de251d601799d52e5cbc848618ae67a4779586`. Verified the running buffer setting over the socket. |
| Archive SHA-256, both hosts | `bc5a07351fe47494a74771022575ea9b469f1e97b165b167ff01ebda938e89f2` |
| Original node.yaml SHA-256 | `34241d80fc8cb235e416eaa8e13f91e92b17bd814802ebfd639ba418ec9aa884`, TL-03 R2 at 16 periods. Exposure 15980 µs, analogue gain 1, colour gains [2.543, 2.149]. |
| Host | Pi 3B+, kernel `6.18.65+rpt-rpi-v8`. Initial overlay `dtoverlay=vc4-kms-v3d`. Each preflight records free space, CMA and configuration. |
| Offline checks | 100 capture-node tests passed in 39.781 s. Eight workstation procedure tests passed after the timing correction in `dec046f`. |

The first V1 attempt reached the 600 s warm-up limit and completed the sweeps. The workstation driver then looked for `capture_ms` outside `timing` in the first ROI reply. It shut down before any grid tile. The corrected attempt started with a new home and warm-up. The first attempt's calls, console and memory samples are retained separately. Both V1 attempts share `serve-TL04R4-1.log`.

At (54.5, 95.1) mm the fine-text ROI was (1516, 1008, 1024, 1024) from TL-03 R2. The coarse sweep ended at 40.2 mm to respect the exclusive 40.3 mm dust bound. The fine sweep covered ±0.2 mm in 0.02 mm steps. Each grid began from (17, 37) mm. Each tile used a 256 × 256 focus step from below and a locked full still. The blower was commanded to 255 before P128 illumination. The driver monitored the 30 s TH0 reports, with a 45 °C cutoff. Light and blower switch times appear in the call logs, with the most recent TH0 report for each tile. Sampling was detached and bracketed the captures. Timing columns are workstation round trips, except the node's ROI capture time.

### V1 — 256 MiB CMA, 1 buffer

Overlay `dtoverlay=vc4-kms-v3d`. Configuration SHA-256 `d3ce4bd426c001bc685bd86b4c13f4a5e4b11c7a7e1f71d1c446564efff8a187`. Service log `logs/serve-TL04R4-1.log`. TH0 went from 33.54 °C before illumination to 36.79 °C at the rate threshold. Fine peak 39.1201 mm. Grid 19:05:25.558–19:06:44.720. Largest gap between tiles 0.000 s. See [V1 summary](../assets/images/HW1-2026-12-06-TL04-R4/V1-summary.json) for session opening timestamps.

| 20-tile screen | Observed | Limit |
|---|---:|---:|
| Minimum free CMA | 0 KiB | ≥20 MB |
| Median full still | 2.557 s | ≤2.6 s |
| Median focus step | 1.019 s | ≤1.2 s |
| Call errors / allocation log matches | 0 / 0 | 0 |
| 10 warm ROI captures, median | 1206.4 ms | R1 finding 3 measured 890 ms |
| Screen result | Fail on free CMA only | The other three limits passed |

| Memory during capture blocks | Observed |
|---|---|
| Lowest free CMA | 0 KiB at 19:05:44.480 |
| RSS at tile 20 / 100 / 200, nearest sample to reply | 212192 / — / — KiB |
| Host used / lowest available | 393–492 / 412 MiB |
| Kernel OOM kill counter before / after | 0 / 0 |

| Grid call | Median (s) | 95th percentile (s) |
|---|---:|---:|
| move | 0.318 | 0.410 |
| step | 1.019 | 1.321 |
| full | 2.557 | 2.602 |

20 tiles in 79.16 s, 15.16 tiles/min. Each sidecar matched the Pi payload SHA-256, 4056 × 3040 SBGGR12_CSI2P, stride 6112 and 18,580,480 bytes. Scanning every payload gave a maximum of 3060 DN and 0 saturated pixels. Five distributed payloads were copied and independently decoded with `raw2png.load()`. Their hashes, all sidecars and `V1-pi.sha256` are in the evidence manifest.

### V2 — 384 MiB CMA, 2 buffers

Overlay `dtoverlay=vc4-kms-v3d,cma-384`. Configuration SHA-256 `3a89710562c1719b3553d0abc7f94df35cada5580ef45bf2a0b3bf45ec9e66b4`. Service log `logs/serve-TL04R4-2.log`. TH0 went from 29.04 °C before illumination to 36.45 °C at the rate threshold. Fine peak 39.1363 mm. Grid 19:24:09.356–19:25:18.121. Largest gap between tiles 0.000 s. See [V2 summary](../assets/images/HW1-2026-12-06-TL04-R4/V2-summary.json) for session opening timestamps.

| 20-tile screen | Observed | Limit |
|---|---:|---:|
| Minimum free CMA | 3096 KiB | ≥20 MB |
| Median full still | 2.131 s | ≤2.6 s |
| Median focus step | 0.949 s | ≤1.2 s |
| Call errors / allocation log matches | 0 / 0 | 0 |
| 10 warm ROI captures, median | 756.2 ms | R1 finding 3 measured 890 ms |
| Screen result | Fail on free CMA only | The other three limits passed |

| Memory during capture blocks | Observed |
|---|---|
| Lowest free CMA | 3096 KiB at 19:24:44.848 |
| RSS at tile 20 / 100 / 200, nearest sample to reply | 211168 / — / — KiB |
| Host used / lowest available | 359–471 / 434 MiB |
| Kernel OOM kill counter before / after | 0 / 0 |

| Grid call | Median (s) | 95th percentile (s) |
|---|---:|---:|
| move | 0.321 | 0.366 |
| step | 0.949 | 1.129 |
| full | 2.131 | 2.298 |

20 tiles in 68.77 s, 17.45 tiles/min. Each sidecar matched the Pi payload SHA-256, 4056 × 3040 SBGGR12_CSI2P, stride 6112 and 18,580,480 bytes. Scanning every payload gave a maximum of 3091 DN and 0 saturated pixels. Five distributed payloads were copied and independently decoded with `raw2png.load()`. Their hashes, all sidecars and `V2-pi.sha256` are in the evidence manifest.

| Test | Disposition |
|---|---|
| CS-15 | R4 stopped after both screens failed the 20 MB free CMA criterion. CS-15 failed at screening. The 200-tile soak was not run. |

Counting only memory samples between the first grid move and the last full reply, V1 was below 20,000,000 bytes in 217 of 233 samples, first on tile 1. V2 was below it in 20 of 205 samples, first on tile 9. Both minima occurred during the grid. Each grid stayed in one camera session. The Z home-phase warning appeared on all three homes (trigger phases 584, 1000 and 216). No home retry was needed.

### Architect review after R4

12. **Free CMA counts page cache, not camera headroom.** With the relay off and the camera closed, V2 had 37.6 MiB of 384 MiB free at preflight, and V1's first attempt 7.8 MiB of 256 MiB. During the V2 grid, free CMA fell 13–20 MiB at each `still.full`, about one tile written to page cache, then recovered in steps (3.0 → 49.7 → 92.3 MiB over two tiles) as the kernel migrated pages out. No allocation failed. The camera allocates its buffers when the session opens, so the measure of headroom is the kernel's `cma_alloc_fail` count and session reopens under a full cache, not free CMA. The architect withdrew the free-CMA criterion on 2026-12-06 (TP-MFDIG-04 CS-15 revision). Judged by the revised criterion, the R4 screens show no allocation failure in the service log; the kernel counter was not read.

Page migration is the architect’s interpretation of the samples. R4 did not trace page ownership or migration.

**Disposition after R4.** Neither candidate meets the specified headroom. Both 20-tile screens completed without allocation errors or OOM kills. The 200-tile soak, RSS comparison at tile 200 and post-soak focus drift remain unmeasured. No setting was adopted in the shipped HW1 YAML. Both the buffer count and the boot reservation changed between trials, and V2 followed a reboot. The difference cannot be attributed to either setting alone.

HW1 remains configured for the V2 trial (384 MiB CMA and two buffers). The original overlay is backed up in `/boot/firmware/config.txt.before-TL04R4` and the original node config in `~/mfdig-hw1-transfer/node-before-TL04R4-1.yaml`. The final socket check shows the relay off, camera idle, no axes homed and no motion fault. The 40 screen tiles and their sidecars remain on the Pi. Only five payloads per variant were retained on the workstation. The handoff stops after the two failed screens, pending architect review. TP-05 Phase A has not begun.

HW1 stays on V2 for R5, which was faster than V1 in every timing (architect review, 2026-12-06). The grid move median was an exception (0.321 s on V2 and 0.318 s on V1).

## HW1, 2026-12-06, run R5: 200-tile soak on V2

| Test | Result | Evidence |
|---|---|---|
| CS-15 | **Fail (procedure interrupted)** | 76/200 tiles. The workstation timed out awaiting `focus.step` on tile 77. No full capture was requested at that position. The counters cover the partial grid only. |

### Run block

| Field | Entry |
|---|---|
| Date and operator | 2026-12-06 local (EST), Allen attending, Codex driving. UTC 2026-12-06 23:45:58 preflight through 2026-12-07 00:03:27 shutdown. |
| Source | `claude/camera-memory`, driver `43a25f5`, plan `4b2a40c`. Nine procedure tests passed before motion. The 100 capture-node tests passed in 39.704 s after the run. |
| Host and controller | Pi 3B+, kernel `6.18.65+rpt-rpi-v8`, Marlin 2.1.2.1, 22,958,344 KiB available on staging at preflight. Z home warning, selected phase 896 and trigger phase 1000. One home. |
| Existing image | R4 deployment from `6f36c74`. `mfdig-node-TL04R4-6f36c74.tar` SHA-256 `bc5a07351fe47494a74771022575ea9b469f1e97b165b167ff01ebda938e89f2` on workstation and Pi. No build, deployment, service restart or reboot. |
| Config | `node.yaml` SHA-256 `3a89710562c1719b3553d0abc7f94df35cada5580ef45bf2a0b3bf45ec9e66b4`, R4 V2. `CmaTotal` 393216 KiB, two buffers, 15980 µs, gain 1, colour gains [2.543, 2.149]. |
| Heat and focus | TH0 23.29 °C before illumination, 36.59 °C at the 600 s warm-up limit (rate threshold unmet), maximum reported 37.42 °C. Blower 255 before light P128. Centre (54.5, 95.1) mm, fitted fine peak 39.11616 mm. |
| Grid | 10 × 20 serpentine from (20, 40) mm, pitch (6.6, 5) mm, Z 39.116 mm. Complete through `r07c04`. |
| Logs | [R5 evidence in git](../assets/images/HW1-2026-12-06-TL04-R5/). Service log is the R5 suffix of `logs/serve-TL04R4-2.log` starting at byte offset 152639. `V2.jsonl` records every call with its start and reply/error time, including light and blower requests. |

### Memory through the interrupted run

3,464 samples bracket relay-on through the final relay status, with a largest interval of 0.310 s. The end column follows the idle camera close and relay drop. The [analysis](../assets/images/HW1-2026-12-06-TL04-R5/V2-summary.json) excludes later samples.

| Metric | Start | End | Observation |
|---|---:|---:|---|
| `cma_alloc_success` | 30 | 49 | +19 |
| `cma_alloc_fail` | 0 | 0 | Unchanged throughout |
| `oom_kill` | 0 | 0 | Unchanged throughout |
| Host used (MiB) | 387 | 401 | 384–489 |
| Host available (MiB) | 518 | 504 | Minimum 416, limit ≥300 |
| Cached (KiB) | 473004 | 439468 | 439356 at tile 76 |
| CmaFree (KiB) | 70668 | 75148 | Minimum 0, descriptive only |
| Agent RSS (KiB) | 211172 | 214012 | 213960 at tile 20, 213984 at tile 76 (nearest samples). Tile 200 comparison unavailable. |

No `CAMERA_ERROR` or allocation error in the R5 service log. Allen supplied the [filtered kernel log](../assets/images/HW1-2026-12-06-TL04-R5/operator-dmesg.txt) after shutdown. It records the 384 MiB reservation and no allocation failure. Chat formatting has been removed.

| Session reopens | Before reopen (CmaFree / Cached) | Reply / capture time |
|---|---|---|
| 0/10 attempted | Unmeasured | Unmeasured |

One session served the sweeps and partial grid. It closed on idle during the stall. The post-grid drift sweep was never reached.

| Completed grid calls (76 of each) | Median (s) | 95th percentile (s) |
|---|---:|---:|
| XY move | 0.319 | 0.491 |
| Focus step | 0.970 | 1.105 |
| Full still | 2.114 | 2.341 |

76 tiles in 263.258 s (17.32 tiles/min), excluding the stall. Median warm ROI capture time was 745.0 ms over ten calls before the grid.

### Finding 13 — no motion completion reply on tile 77

| UTC, December 7 | Observation |
|---|---|
| 00:02:23.106 | XY move for `r07c03` completed with fresh reported (39.80, 75.00, 39.12) mm. |
| 00:02:23.128–.129 | Marlin acknowledged `G1 Z39.116 F180`. The agent logged `TX M400`. No subsequent `ok` or position check appears. The 76 earlier barriers following the same Z command had a median reply time of 2 ms and a maximum of 519 ms. |
| 00:02:37.939 / 00:03:07.939 | TH0 reports continued at 37.32 and 37.42 °C. Camera session closed at 00:02:52.078. No exposure was initiated for the pending step. |
| 00:03:23.170 | The workstation's 60 s socket timeout expired before the configured 120 s node motion timeout. The light-off call waited behind the motion lock and timed out after 4 s. No light-off line reached the controller log. Separate blower-off and report-off calls were skipped. |
| 00:03:27.216 | `relay.off` removed controller power. The pending step ended with `DISCONNECTED` during shutdown. The driver confirmed relay off. A [fresh socket check](../assets/images/HW1-2026-12-06-TL04-R5/final-status.json) also showed camera idle, controller disconnected, no axes homed and no motion fault. |

The log establishes the missing acknowledgement at the node. It cannot establish whether the controller received the barrier or sent a reply. The position after the Z command is unconfirmed. A focused offline regression could withhold the barrier reply while continuing TH0 reports and verify exposure inhibition and independent relay shutdown.

### Evidence and disposition

All 76 sidecars matched the Pi payload SHA-256 and expected raw format and byte count. The pixel scan covered all 76 payloads (maximum 3085 DN, 0 saturated pixels). Five distributed raw samples were independently decoded and verified. Their hashes, all sidecars and `V2-pi.sha256` are in [SHA256SUMS.evidence](../assets/images/HW1-2026-12-06-TL04-R5/SHA256SUMS.evidence) for `~/Documents/mfdig/evidence/HW1-2026-12-06-TL04-R5/`. All 76 R5 and 40 R4 payloads remain on the Pi.

**Disposition after R5.** Stopped on the call error. No retry or change of settings. HW1 remains on V2 for testing with the relay off. The shipped configuration remains unchanged. The 200-tile memory criterion and ten reopens are unqualified. TP-05 Phase A awaits architect review under the handoff stop rule.

## HW1, 2026-12-06, run R6: 200-tile soak on V2 with lost-reply recovery

| Test | Result | Evidence |
|---|---|---|
| CS-15 | **Pass** | 200/200 tiles and 10/10 session reopens. `cma_alloc_fail` 0 → 0 and `oom_kill` 0 → 0, unchanged throughout. No `CAMERA_ERROR`, failed capture or allocation error in the service log. Agent RSS at tile 200 was 1144 KiB below tile 20. Host available memory was at least 391 MiB. One lost controller reply was recovered without operator action. |

### Run block

| Field | Entry |
|---|---|
| Date and operator | 2026-12-06 local (EST). Allen attended and ran the deployment; Claude drove the run. UTC 2026-12-07 02:00:51 preflight to 02:30:21 shutdown. |
| Source | `claude/lost-reply`. Node from `cd4b608` (handoff Part 1); image, driver and analysis from `a56677f`. Before deployment, 116 capture-node tests and 16 procedure tests passed. |
| Image | `mfdig-node-TL04R6-a56677f.tar`, built by [`deploy-r6.sh`](../assets/images/HW1-2026-12-06-TL04-R6/deploy-r6.sh) from `git archive HEAD`. SHA-256 `cad44dff560708ab9726bc2ce483a3661129735fe65845113b50a96381db4c3f`; `run-node.sh` `b9068d28e5dd5d659bb5981e3a766814685f600fbb95561bafeafd83f30d6ed9`. Both checked on the workstation and on the Pi. Service restarted at 01:28:50; no reboot. The script's socket check found the relay off, no fault, `lost_replies` 0, camera idle, two buffers and the locked controls. |
| Host and controller | Pi 3B+, kernel `6.18.65+rpt-rpi-v8`. Marlin 2.1.2.1. At preflight, 21,339,488 KiB available on `/`. One home, with the Z home warning: selected phase 896, trigger phase 760. |
| Config | `node.yaml` SHA-256 `3a89710562c1719b3553d0abc7f94df35cada5580ef45bf2a0b3bf45ec9e66b4` (R4 V2, unchanged). `CmaTotal` 393216 KiB, two buffers, 15980 µs, gain 1, colour gains [2.543, 2.149]. The file does not set `reply_silence_s` or `light_off_timeout_s`, so the defaults of 5 s and 10 s applied. |
| Heat and focus | TH0 23.59 °C before illumination, 36.40 °C at the 600 s warm-up limit (rate threshold not met), maximum reported 36.75 °C. Blower 255 before light P128. Centre (54.5, 95.1) mm. Coarse peak 39.182 mm, fitted fine peak 39.16626 mm. Ten warm ROI captures before the grid had a median of 758.8 ms. |
| Grid | 10 × 20 serpentine from (20, 40) mm, pitch (6.6, 5) mm, Z 39.166 mm. Complete through `r19c00`, 02:12:49.274 to 02:24:25.729, with no gap over 0.027 s between tiles. |
| Logs | [R6 evidence in git](../assets/images/HW1-2026-12-06-TL04-R6/). The service log is `logs/serve-TL04R6-1.log` from byte offset 1097, after the deployment check. `V2.jsonl` records every call with its start and reply or error time, including light and blower requests. |

### M118 check

`relay.on` connected the controller and passed the sync-marker check. These are the DEBUG lines from the service log:

| UTC, December 7 | Line |
|---|---|
| 02:00:59.829 | `TX M118 MFDIGSYNC0` |
| 02:00:59.832 | `RX MFDIGSYNC0` |
| 02:00:59.834 | `sync marker 'M118 MFDIGSYNC0' echoed` |

### Memory through the run

5,848 samples cover relay-on through the final relay status, with a largest interval of 0.321 s. The end column was taken after the drift sweep, while the camera session was still open; it closed on idle at 02:30:51.736. The [analysis](../assets/images/HW1-2026-12-06-TL04-R6/V2-summary.json) excludes later samples.

| Metric | Start | End | Observation |
|---|---:|---:|---|
| `cma_alloc_success` | 49 | 258 | +209 |
| `cma_alloc_fail` | 0 | 0 | Unchanged throughout |
| `oom_kill` | 0 | 0 | Unchanged throughout |
| Host used (MiB) | 381 | 488 | 378–514 |
| Host available (MiB) | 523 | 417 | Minimum 391, limit ≥300 |
| Cached (KiB) | 394208 | 286908 | Maximum 445340 |
| CmaFree (KiB) | 135848 | 127004 | Minimum 11388 at 02:14:22.649, during `r02c06`. Recorded only, not a criterion. |
| Agent RSS (KiB) | 185788 | 214460 | 211796 at tile 20, 211820 at tile 100 and 210652 at tile 200 (nearest samples). Tile 200 minus tile 20 is −1144 KiB, against a limit of 16 MiB. |

The service log has no `CAMERA_ERROR` and no allocation error. Allen supplied the [filtered kernel log](../assets/images/HW1-2026-12-06-TL04-R6/operator-dmesg.txt) (`sudo dmesg | grep -iE 'cma|alloc'`) after shutdown. It records the 384 MiB reservation (393216 KiB `cma-reserved`) and no allocation failure. Every line is from boot, the last at 11.5 s.

### Session reopens

The service log shows 11 `camera session opened` lines: one session for the sweeps and the grid, then the ten reopens. Before each reopen the driver polled until `camera.status` showed the session closed. Each reopen took one 512 × 512 y8 `still.roi` at `r19c00`, with the light and blower on only for the capture.

| Reopen | Reply after tile 200 (s) | CmaFree / Cached before (KiB) | Reply (s) / capture (ms) |
|---:|---:|---|---|
| 1 | 30.9 | 189332 / 297512 | 1.281 / 1188.7 |
| 2 | 64.2 | 191976 / 297992 | 1.389 / 1258.7 |
| 3 | 97.3 | 193460 / 298004 | 1.415 / 1154.9 |
| 4 | 130.1 | 194400 / 298044 | 1.242 / 1165.3 |
| 5 | 163.3 | 197232 / 298100 | 1.239 / 1152.9 |
| 6 | 195.4 | 190988 / 298132 | 1.239 / 1156.6 |
| 7 | 227.8 | 194236 / 296632 | 1.510 / 1237.0 |
| 8 | 260.8 | 193092 / 286720 | 1.280 / 1173.2 |
| 9 | 294.0 | 195180 / 286760 | 1.366 / 1149.5 |
| 10 | 327.1 | 192668 / 286800 | 1.416 / 1150.8 |

All ten succeeded. The median capture time was 1161.0 ms and the median reply 1.323 s. Each capture was the first in a new session, so these figures are not comparable with the warm ROI median.

### Timing and drift

| Grid calls (200 of each) | Median (s) | 95th percentile (s) |
|---|---:|---:|
| XY move | 0.319 | 0.473 |
| Focus step | 0.955 | 1.177 |
| Full still | 2.125 | 2.348 |

200 tiles took 696.455 s, 17.23 tiles/min. That includes the 7.232 s full still at `r13c05`, which carried the recovery below.

After the reopens, with the blower and light on, the fine sweep at the centre peaked at 39.18833 mm. That is a drift of +22.07 µm from the pre-grid peak, measured 5.9 min after tile 200. TH0 read 31.08 °C at 02:30:00, because the light had been off between the reopens.

### Lost-reply recoveries

| Tile | Line | Resent | Surplus `ok`s | ms | Recovered |
|---|---|---|---:|---:|---|
| `r13c05` | `M114` | Yes | 0 | 5051.5 | Yes |

| UTC, December 7 | Observation |
|---|---|
| 02:20:33.238–.240 | The `still.full` completion barrier for `r13c05`: Marlin acknowledged `M400`. |
| 02:20:33.242 | `TX M114`. Nothing followed: no position report, no `ok` and no keepalive. |
| 02:20:38.249 | After 5.0 s of silence, the agent resent `M114` and then sent `M118 MFDIGSYNC1`. |
| 02:20:38.279–.281 | The position report (53.00, 105.00, 39.17) mm and the `ok` for the resent `M114` arrived. |
| 02:20:38.293–.295 | `MFDIGSYNC1` was echoed and acknowledged. The agent logged the recovery, with no surplus `ok` to discard. |
| 02:20:40.456 | `still.full` saved `r13c05` at the confirmed position, 7220.0 ms after the request at the node. |

This is the failure in finding 13, this time on a position check instead of a barrier. No reply to the first `M114` reached the node. The log cannot show whether the controller lost the line or the node lost the reply. Exposure waited for the confirmed position. The `r13c05` sidecar and payload checks passed like every other tile's.

### Shutdown, evidence and disposition

No call failed, so the shutdown ran in its usual order on the run's connection. The light went off (`M355 S0`, echoed `Case light: OFF`), then the blower (`M107 P0`), then `temp_report` (`M155 S0`), then `relay.off`. `relay.status` confirmed the relay off at 02:30:21.274. A [later socket check](../assets/images/HW1-2026-12-06-TL04-R6/final-status.json) showed the relay off, controller disconnected, camera idle, no axes homed, no motion fault and `lost_replies` 1.

All 200 sidecars matched the Pi payload SHA-256, with the expected raw format (4056 × 3040 SBGGR12_CSI2P, stride 6112) and 18,580,480 bytes each. The pixel scan covered all 200 payloads: maximum 2925 DN, 0 saturated pixels. Five distributed payloads (`r00c00`, `r04c09`, `r09c00`, `r14c09`, `r19c00`) were copied and decoded independently with `raw2png.load()`. Their hashes, all sidecars and `V2-pi.sha256` are in [SHA256SUMS.evidence](../assets/images/HW1-2026-12-06-TL04-R6/SHA256SUMS.evidence) for `~/Documents/mfdig/evidence/HW1-2026-12-06-TL04-R6/`. The 200 R6, 76 R5 and 40 R4 payloads remain on the Pi.

**Disposition after R6.** CS-15 passes. HW1 adopts 384 MiB CMA and two buffers. The shipped `hw1-marlin.yaml` now sets `buffer_count: 2` explicitly, and the capture-node deployment notes require `dtoverlay=vc4-kms-v3d,cma-384` on HW1. This is the first bench observation of lost-reply recovery: the one lost reply in 200 tiles was recovered in 5.05 s with no operator action, and the run continued.
