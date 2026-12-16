# DN-MFDIG-11 — Motion Controller Firmware Selection

**Document type:** Design Note
**Project:** MFDIG — Microfiche Digitizer
**Status:** Active / Pending Qualification
**Recorded:** 2026-11-30
**Source:** Project discussion on SKR Pico firmware selection, standalone capture nodes and Docker.

## 1. Purpose and authority

Select the baseline HW2 embedded motion firmware and record rationale, requirements and qualification gates. HW2 build and hardware tests are pending. HW1's forward firmware choice remains open.

## 2. Context

MFDIG needs precise discrete XYZ positioning, not extrusion, thermal management, print jobs or printer-specific operator interfaces. A headless Raspberry Pi 3B+ runs a thin capture agent; the Dell Optiplex hosts the dashboard and handles final processing. On 2026-12-16 Allen selected separate [local panels](DN-MFDIG-17.md) for HW1.5 and HW2. Their firmware forks leave the motion firmware selection unchanged. Docker is the intended deployment strategy (DN-MFDIG-12). OctoPrint is out of scope.

| Hardware | Motion board | Firmware |
|---|---|---|
| HW1 | BTT SKR Mini E3 V2.0 | As-built Marlin 2.1.2.1, identified over USB in the [HW1 bench run](TL-MFDIG-03.md). Forward selection open. |
| HW2 | BTT SKR Pico V1.0, RP2040 and TMC2209 | grblHAL, pending qualification |

## 3. Requirements

Standalone embedded motion planning and step generation; USB serial; three-axis positioning in explicit units and coordinate systems; homing/endstops; calibrated stepper driver settings; persistent configuration; travel limits; configurable acceleration and velocity; motor holding between captures; status and alarm reporting; motion completion detection; controlled interruption and safe recovery. No printer host service is required.

## 4. Alternatives

| Candidate | Advantages | Limitations / disposition |
|---|---|---|
| grblHAL | CNC-oriented standalone control; RP2040 driver and SKR Pico board definition identified; runtime settings; native status protocol | Selected for HW2; compilation, flashing, driver support and operational qualification pending |
| Marlin | Familiar standalone motion controller; upstream SKR Pico support identified | Printing-oriented configuration and command semantics; fallback candidate; specific build not verified |
| Klipper | Manufacturer-supported Pico path; mature resonance testing/input shaping | Host-side process and deployment coupling; not baseline; reconsider only if necessary |
| Original GRBL | Simple CNC protocol | Original AVR implementation is not a native RP2040 target |
| FluidNC | CNC-oriented | ESP32 target, not the SKR Pico baseline |
| Custom firmware | Maximum control | Unnecessary development and maintenance until a demonstrated requirement demands it |

## 5. Decision

Use grblHAL as the preferred HW2 firmware pending hardware qualification. Prefer unmodified upstream source, reproducible build options and persistent settings over a custom fork. Pin revisions and retain checksummed qualified firmware artifacts and per-machine calibration exports. Do not infer HW1 compatibility from the Pico board definition.

## 6. Responsibility boundary

- Controller: real-time planning, step generation, driver configuration, homing, limits and machine state.
- Capture agent: job sequencing, geometry, movement requests, verified motion completion, autofocus, settling, illumination, image capture and staging/transfer.
- Processing server: operator UI, jobs/status, ingest, database, stitching, segmentation, normalization and outputs. No direct motor control.

Isolate firmware protocol details in the capture-node motion module. A mock controller may support offline development; no fallback adapter is required until justified.

## 7. Motion and fault semantics

`ok` acknowledges a command, not completed travel. Verify fresh post-acceptance idle status and expected reported position, then apply a separately qualified settling interval. Reported position is open-loop. Enforce coordinate and autofocus boundaries and timeouts. Inhibit capture on alarms, unexpected reset, communication failure or position uncertainty. Qualify buffered-motion behavior on host disconnect and independent safe-stop provisions.

## 8. Illumination and vibration

Spindle or auxiliary outputs may be evaluated for backlight control, but no pin, circuit, PWM frequency or command mapping is selected. Check rolling-shutter banding and alarm behavior. Initial vibration management uses qualified motion parameters and fixed delays. Optional Pi-connected accelerometers may characterize camera/fiche vibration; input shaping and adaptive settling remain future investigations.

## 9. Qualification and open items

Use [CR-MFDIG-02](CR-MFDIG-02.md), [TP-MFDIG-01](TP-MFDIG-01.md) and [TL-MFDIG-01](TL-MFDIG-01.md) to establish build/flash, USB, driver settings, homing, limits, XYZ repeatability, holding, status, fault/recovery, container access and settling. Determine voltage, wiring, firmware revision, calibrated currents and settings from actual HW2 testing. The HW1 forward firmware and illumination interface decisions remain open.

## 10. Historical disposition and references

[DN-MFDIG-06](DN-MFDIG-06.md) preserves earlier Marlin command and capture-control rationale; its historical commands are not active implementation requirements. [DN-MFDIG-07](DN-MFDIG-07.md) preserves the abandoned Klipper/Moonraker/Mainsail host proposal. This decision resolves the HW2 firmware trade study without changing those historical records.

- [grblHAL RP2040](https://github.com/grblHAL/RP2040)
- [grblHAL core](https://github.com/grblHAL/core)
- [BTT SKR Pico](https://github.com/bigtreetech/SKR-Pico)
- [Firmware management](../hardware/firmware/README.md)
- [Motion interface](../capture-node/agent/motion/README.md)
