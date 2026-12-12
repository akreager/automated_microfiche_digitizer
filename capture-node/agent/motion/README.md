# Motion

Controller-independent interface for XYZ positioning, homing, jogging, serpentine traversal, dwell and autofocus Z-axis control. USB serial transport uses `pyserial`.

## Firmware

The HW1 one-shot tool identified the SKR Mini E3 V2.0 over USB with `M115`. The board reported Marlin 2.1.2.1. Z jogging, homing and motion completion still need on-machine checks. HW1's forward firmware choice is open. See the [HW1 test log](../../../docs/TL-MFDIG-03.md).

HW2 uses grblHAL on the BTT SKR Pico, pending qualification, with Marlin as a fallback candidate. Keep command generation, parsing, and state handling isolated from scan orchestration. A mock controller can support offline development.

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

## Implementation (proposed, offline-tested)

`controller.py` provides `MotionController`, the semantic API the command socket uses: `connect`, `disconnect`, `home`, `move`, `jog`, `wait_idle`, `position`, `stop` and `set_output`. One writer task sends a line, waits for its `ok`, and applies a timeout. Marlin `busy:` keepalives extend the timeout up to the homing limit. A Marlin line that hears neither an `ok` nor a keepalive for `controller.reply_silence_s` starts a lost-reply recovery (TL-MFDIG-04 finding 13): the line is resent if the dialect calls it idempotent, then a sync marker follows. The marker's echo proves every earlier line has run, because Marlin runs lines in order. The resend's reply resolves the line, and `ok`s before the marker that belong to neither are discarded. A line that is not idempotent latches `LOST_REPLY`, and no echo within `command_timeout_s` latches `TIMEOUT`. Connect checks the marker once (`MFDIGSYNC0`). Each recovery emits a `controller` event with `kind: lost_reply` and counts in `lost_replies`. Soft limits and feed caps from the node config are checked before anything is sent. The controller tracks homed axes. Alarms, resets, disconnects, timeouts, rejected motion lines and position mismatches latch a fault. Recovery is an explicit home or a relay cycle.

Only `dialects/` emits firmware text:

| Semantic | Marlin (`marlin.py`, HW1) | grblHAL (`grblhal.py`, unqualified) |
|---|---|---|
| Init | `G21`, `G90` | Nothing: moves restate modes, and the power-up alarm rejects G-code |
| Home | `G28` / `G28 Z` | `$H` / `$HZ` |
| Absolute move | `G90`, then `G1 X.. Z.. F..` | `G21 G90 G53 G1 ... F..` |
| Jog | `G91`, `G1 Z.. F..`, `G90` | `$J=G21 G91 Z.. F..` |
| Completion | `M400`, then `M114` | `G4 P0`, then poll `?` until `Idle` |
| Stop | `M410` (needs `EMERGENCY_PARSER`). Homed state is cleared. | `0x85` and `!`, then `0x18` once `Hold:0` |
| Outputs | From `controller.outputs` in config | From `controller.outputs` in config |
| Sync marker (lost-reply recovery) | `M118 MFDIGSYNC<n>`, echoed as `MFDIGSYNC<n>`. Resent if lost: `M400`, `M114`, `M105`, `M115`, `G90`, `M355`, `M106`, `M107`, `M155`. | None: plain timeouts |

Marlin's line numbers and checksums (`N<n> ... *<cs>`, with `Resend:` requests) would also catch a line corrupted or lost on its way to Marlin. They are not used yet; they are an option for later.

After the barrier, the node compares the reported position with the commanded target. Marlin's `M114` prints two decimals, so `position_tolerance_mm` defaults to 0.02. `tests/fake_marlin.py` and `tests/fake_grblhal.py` are pty simulators with timed motion. The same test suite runs against both.

## Settling

Initial operation uses qualified acceleration, velocity and fixed settling delays. Optional Pi-connected accelerometers on camera and fiche assemblies may characterize vibration. Adaptive timing and input shaping are not initial prerequisites.

## References

- [DN-MFDIG-11](../../../docs/DN-MFDIG-11.md)
- [CR-MFDIG-02](../../../docs/CR-MFDIG-02.md)
- [grblHAL RP2040](https://github.com/grblHAL/RP2040)
