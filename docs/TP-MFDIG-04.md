# TP-MFDIG-04 — Capture-node command socket bench qualification

**Status:** Draft, 2026-12-04  
Revised 2026-12-06: CS-15 memory soak added (architect).

Revised 2026-12-06: CS-15 criterion changed from free CMA to allocation failures and session reopens (architect, after R4).

Revised 2026-12-16 for future runs. Allen confirmed the original cable modification. The new CS-03 measurements do not change the scope or results of prior TL-04 runs.

**Paired log:** [TL-MFDIG-04](TL-MFDIG-04.md)  
**Design:** [Command socket](../capture-node/agent/server/README.md), [motion interface](../capture-node/agent/motion/README.md), [camera](../capture-node/agent/camera/README.md)

## Objective

Qualify the `serve` mode of the capture-node image on HW1. It covers relay sequencing, motion preconditions and faults, settled ROI stills, and the disconnect watchdog. The software passed offline tests against the Marlin and grblHAL simulators with a fake camera. None of the results below are established until they are measured here.

## Preparation

Use HW1 as recorded in [TL-MFDIG-03](TL-MFDIG-03.md). Clear the stage. Before the first motion, establish the Z direction and lens-to-fiche clearance by hand. Narrow `limits.z` in `node.yaml` to a window the lens cannot crash through. Keep the 12 V supply's own switch within reach. Run `serve` with `LOG_LEVEL=DEBUG` so every controller line is logged, and keep the log with the run.

**USB prerequisite.** Identify the [modified HW1 cable](../hardware/README.md#hw1-controller-power-and-usb). With both ends unplugged, verify that VBUS is open end to end and the data pair and ground have continuity. Record the cable ID and result. Stop on a failed check. Reconnect with power off. Keep the Pi powered and USB connected throughout CS-03.

| ID | Procedure | Pass criterion and evidence |
|---|---|---|
| CS-01 | Build `mfdig-capture:node` for arm64 and load it on the Pi. Record the image size against `mfdig-capture:hw1`, the package versions of `python3-picamera2` and `libcamera`, and the host OS release and kernel. | Image loads, and `python3 -m agent --help` runs. Versions recorded. |
| CS-02 | One-shot regression with the new image: `run-hw1.sh gcode M115` and `run-hw1.sh capture`. Set `CAPTURE_IMAGE=mfdig-capture:node`. | Same identity reply as TL-MFDIG-03, and a 4056 × 3040 PNG |
| CS-03 | Start `run-node.sh` with the relay off. Record the SKR 12 V input, onboard 5 V rail and USB presence. Run `relay.on`, time enumeration against `relay.boot_delay_s`, then run `relay.off`. Repeat with an explicit `relay.on` followed by an operator container stop with a client connected. Measure both rails and USB presence after each transition. | At startup and after each cutoff both rails decay to 0 V within meter uncertainty and the SKR is absent from USB. On each power-up the SKR enumerates and connects. Log voltages, meter uncertainty, discharge times and USB events. Stop before motion if either rail stays powered. |
| CS-04 | With the relay off, run `motion.home`, `motion.jog` and `focus.step`. After `relay.on` and before homing, run `motion.jog` and `focus.step`. | `RELAY_OFF` and `NOT_HOMED` errors, and no motion line in the DEBUG log |
| CS-05 | `motion.home`, then jog Z +1 mm and −1 mm, then request a move outside `limits`. Measure displacement independently if an indicator is available. | Direction correct. Out-of-limit move refused with `OUT_OF_LIMITS` and nothing sent. Measured displacement recorded. |
| CS-06 | `io.backlight on` and `off`. On images with level support, also `io.backlight level=N` for one value from 1 to 254, then `level=0`. | Light follows. The reply echoes the configured lines, and Marlin's `echo:Case light:` reply shows the level sent, then `OFF`. |
| CS-07 | Check that Picamera2 opens the IMX477 in the container at 4056 × 3040 with the full-size raw mode. If it fails, record the error and use the `rpicam` fallback. | `camera.status` shows `picamera2` and the sensor mode is logged. Otherwise the failure and fallback are recorded. |
| CS-08 | `focus.step` at three Z values inside the safe window: `tools/hw-smoke.py --z A B C`. | Every step shows `t_exposure_start ≥ t_settle_end = t_motion_complete + settle_ms` in its reply and the node log. Images saved. |
| CS-09 | At least 10 × `still.roi`, 512 × 512, y8, with a persistent session. Repeat with the fallback if CS-07 failed. | Median `timing.capture_ms` recorded. Target: under 500 ms with Picamera2. Fallback latency recorded. |
| CS-10 | Start a slow Z jog of a few millimetres from the CLI and kill the client process mid-move. Separately, issue `motion.stop` from a second client. | Motion stops within the controller's response time. Homed state is cleared on Marlin. Logs recorded. |
| CS-11 | Safe fault check: with the machine idle, unplug the controller's USB. Then request `still.roi` and `motion.jog`. | `DISCONNECTED` fault latched and capture and motion refused. Recovery by relay cycle and home works. |
| CS-12 | `sweep` across the measured focus window on a fiche with fine text. Then run `still.full` at the best Z. On images where `still.full` writes a raw tile, convert it on the workstation with `tools/raw2png.py`. | Score curve and parabola peak recorded. Full tile is readable at the peak, which feeds BL-01 in TP-MFDIG-03. |
| CS-13 | Run `free -m` and record container memory before and during a Picamera2 session and during `still.full`. | Peak memory and CMA use recorded, with no OOM |
| CS-14 | Images with `positions.after_home` support only. Set it in `node.yaml` (HW1: near the first image). Run a full `motion.home`, then `motion.home axes=["Z"]`, then `motion.home after_home=false`. Separately, send `motion.stop` from a second client during the post-home travel. | The full home ends at the configured position, confirmed by a fresh position report, and returns it in `after_home`. The partial home and `after_home=false` do not travel. The stop aborts the travel with `STOPPED`. |
| CS-15 | Memory soak. With the camera configuration under test: record `CmaTotal`, and `cma_alloc_success` and `cma_alloc_fail` from `/proc/vmstat`. Take 200 tiles in a serpentine grid with `focus.step` and `still.full` at each, the light at P128 and the blower on. Then, with the light off and the tiles still in page cache, let the camera session close and reopen it ten times with one `still.roi` each. Log host memory, `Cached`, CmaFree and agent RSS throughout. | `cma_alloc_fail` does not increase from start to end. No `CAMERA_ERROR`, failed capture, allocation error in the service log or OOM kill. All ten reopens succeed. Agent RSS at tile 200 is within 16 MiB of tile 20. Host available memory stays at or above 300 MiB. Free CMA and timing are recorded but are not criteria: page cache occupies free CMA (TL-MFDIG-04 finding 12). |

## Disposition

The command socket is qualified for HW1 bench use when CS-02 to CS-06, CS-08, CS-10 and CS-11 pass (and CS-14, for images that support `positions.after_home`), and CS-07, CS-09 and CS-13 are recorded. Before unattended sweeps, replace the placeholder limits, feeds, backlash and settle time in `config/hw1-marlin.yaml` with measured values and cite their source. grblHAL behaviour stays unqualified until HW2 exists. Run it under TP-MFDIG-01 then.
