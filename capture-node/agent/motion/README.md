# Motion

Controller-independent interface for XYZ positioning, homing, jogging, serpentine traversal, dwell and autofocus Z-axis control. USB serial transport uses `pyserial`.

## Firmware

grblHAL is selected for HW2 (BTT SKR Pico), pending qualification. HW1 firmware is TBD. Keep command generation, parsing, and state handling isolated from scan orchestration. A mock controller is desirable for development; a Marlin adapter is a fallback, not an immediate implementation requirement.

## Responsibilities

- Identify the firmware and establish serial communication.
- Home configured axes and manage absolute/relative coordinates explicitly.
- Execute motion requests; expose state, position and timeouts.
- Enforce configured scan and autofocus boundaries in addition to controller limits.
- Handle alarms, resets, feed hold, abort and communication failures.
- Maintain motor holding during normal capture dwell.

## Candidate grblHAL protocol

| Operation | Command/mechanism |
|---|---|
| Identify / settings | `$I` / `$$` |
| Home | `$H` |
| Millimeters | `G21` |
| Absolute / relative | `G90` / `G91` |
| Positioning | `G0` / `G1` |
| Machine coordinates | `G53` with supported motion command |
| Jog | `$J=` |
| Status | `?` |
| Feed hold / resume | `!` / `~` |
| Dwell | `G4` (verify units) |
| Completion | Post-command `Idle` and expected position |

Verify protocol and available settings against the pinned build. Do not replay historical Marlin `G28`, `M114`, `M400` or `M355` commands as equivalents. In particular, GRBL `G28` is not a homing cycle.

## Motion completion and recovery

A response of `ok` is command acceptance, not arrival. Serialize capture moves; after acceptance obtain a fresh status response confirming `Idle` and expected reported position in the configured coordinate system. Reject stale status and apply timeouts. Apply the qualified mechanical settling interval before exposure. Position reporting is open-loop and does not detect missed steps.

On alarm, reset, disconnect, uncertain position or timeout, inhibit capture, mark the job incomplete and execute only a defined recovery procedure. Do not automatically unlock, resume or rehome. Do not assume serial disconnect or container exit stops buffered motion; qualify controller-side behavior and the independent safe-stop/power isolation strategy.

## Candidate interface

`connect()`, `disconnect()`, `home()`, `move_absolute()`, `move_relative()`, `jog()`, `get_position()`, `get_state()`, `wait_until_idle()`, `feed_hold()`, `resume()`, `abort()`.

Exact signatures and error semantics remain implementation decisions. Keep machine and work coordinates distinct. Use explicit units, scan origin and orientation, and bounded autofocus Z travel.

## Settling

Initial operation uses qualified acceleration, velocity and fixed settling delays. Optional Pi-connected accelerometers on camera and fiche assemblies may characterize vibration. Adaptive timing and input shaping are not initial prerequisites.

## References

- [DN-MFDIG-11](../../../docs/DN-MFDIG-11.md)
- [CR-MFDIG-02](../../../docs/CR-MFDIG-02.md)
- [grblHAL RP2040](https://github.com/grblHAL/RP2040)
