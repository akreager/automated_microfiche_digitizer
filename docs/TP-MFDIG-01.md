# TP-MFDIG-01 — Motion Controller Qualification

**Document type:** Test Plan
**Project:** MFDIG — Microfiche Digitizer
**Status:** Draft
**Recorded:** 2026-11-30
**Paired log:** [TL-MFDIG-01](TL-MFDIG-01.md)

## Objective and preparation

Qualify HW2 grblHAL for standalone XYZ positioning and capture orchestration. Record hardware, wiring, power, firmware and test environment in the log before testing. Verify electrical ratings and safe isolation before energizing. Start with mechanically safe travel, conservative calibrated settings, and an independent power cutoff available. Prevent optical/fixture collisions. Establish numerical limits for displacement error, repeatability, temperature, dwell duration, settling and image quality before claiming a pass. All are TBD pending engineering approval.

## Procedure

Progress from bench build/flash and communication, through driver configuration and individual axis tests, to controlled fault and full scan tests. Use independent displacement measurements rather than relying solely on reported coordinates. For settling, compare a stationary image baseline against repeated captures after representative moves at varied delays; evaluate sharpness and throughput. Record actual values, conditions, evidence and deviations. Execute fault tests under safe conditions, not by inducing uncontrolled travel. Test camera-specific compatibility separately under CR-MFDIG-01.

## Test matrix

| ID | Test | Acceptance criterion |
|---|---|---|
| MC-001 | Build | Reproducible pinned build for exact Pico board |
| MC-002 | Flash and boot | UF2 boots; identity matches build |
| MC-003 | USB enumeration | Pi detects expected serial interface |
| MC-004 | Identification | Valid identity and settings responses |
| MC-005 | Persistence | Settings retained across power cycle |
| MC-006 | TMC2209 UART | Driver communication/configuration verified |
| MC-007 | Current | Verified appropriate to motor and thermal limits |
| MC-008 | Microstepping | Configured resolution verified |
| MC-009 | X motion | Correct direction and calibrated displacement |
| MC-010 | Y motion | Correct direction and calibrated displacement |
| MC-011 | Z motion | Correct direction and calibrated displacement |
| MC-012 | Homing | Correct endstop response and safe sequence |
| MC-013 | Homing repeatability | Meets preapproved measured tolerance |
| MC-014 | Soft limits | Out-of-bound commands prevented |
| MC-015 | Hard limits | Safe fault response in controlled test |
| MC-016 | Holding | No position loss or unacceptable heating during representative dwell |
| MC-017 | Status | Correct states and coordinate reporting |
| MC-018 | Completion | Fresh idle/position gate prevents premature capture |
| MC-019 | Feed hold | Predictable controlled stop |
| MC-020 | Abort/reset | Capture inhibited; defined safe recovery |
| MC-021 | Disconnect | Capture inhibited; buffered motion and independent stop behavior characterized |
| MC-022 | Container restart | State and position validity re-established before movement |
| MC-023 | Docker serial | Reliable communication and qualified re-enumeration procedure |
| MC-024 | Serpentine traversal | Complete representative pattern within approved repeatability |
| MC-025 | Autofocus Z | Bounded repeatable focus motion |
| MC-026 | Settling | Delay meets preapproved image-quality criterion |
| MC-027 | Extended scan | Representative full scan completed without fault |
| MC-028 | Backlight (conditional) | Qualified electrical output, alarm state and no unacceptable banding |

## Disposition

Mandatory tests MC-001–027 must pass against approved criteria before firmware qualification; MC-028 is mandatory only if controller-driven illumination is used. Record justified N/A decisions and unresolved failures. Summarize evidence in [CR-MFDIG-02](CR-MFDIG-02.md). A draft plan is not a test result.
