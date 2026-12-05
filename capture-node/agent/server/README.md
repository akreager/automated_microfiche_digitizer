# Command socket

A plain TCP interface inside the capture agent. A workstation client, first the autofocus viewer, uses it to drive the node's relay, motion controller, backlight and camera. It is not a web server and has no UI.

**Status:** Proposed. Tested offline against the Marlin and grblHAL simulators and a fake camera. Not yet run on HW1. [Bench plan](../../../docs/TP-MFDIG-04.md)

## Wire protocol (version 1)

- TCP, port 5555 by default (`server.port`).
- Every message is a 4-byte big-endian length, then that many bytes of UTF-8 JSON (the header). If the header contains `"payload_bytes": N`, exactly N raw bytes follow. Requests never carry a payload. Headers over `server.max_header_bytes` (64 KiB) close the connection.

| Message | Header |
|---|---|
| Request | `{"id": 17, "cmd": "focus.step", "params": {...}}`. `id` is an integer or string, echoed in the reply. |
| Success | `{"id": 17, "ok": true, "result": {...}}`, plus `payload_bytes` when pixels follow |
| Failure | `{"id": 17, "ok": false, "error": {"code": "NOT_HOMED", "message": "...", "details": {...}}}` |
| Event | `{"event": "relay", "data": {"on": true}, "t": 1733321234.12}`, with no `id` |

Requests on one connection run concurrently and replies can arrive out of order, so match them by `id`. Commands that share a lock still run one at a time. Events are `relay`, `controller`, `disconnected`, `alarm`, `homed` and `session`.

### Sessions

Exactly one client controls the node. The first `session.claim` wins. If `server.auth_token` is set, the claim must include it as `token`. Other clients may run the commands marked read-only below. A claim ends with `session.release` or when its connection closes.

If the controlling client disconnects while motion is in progress, the node stops motion. `motion.stop` is accepted from **any** client, deliberately, so a second terminal can always stop the machine.

## Commands

`system.list_commands` returns this table from the code, with parameter types and docs. Units are mm, mm/min and sensor pixels, in machine coordinates.

| Command | Params | Notes |
|---|---|---|
| `system.ping` / `system.info` / `system.status` / `system.list_commands` | none | Read-only. `info` reports the dialect, firmware string, Picamera2 version and sensor size. |
| `session.claim` / `session.release` | `token?` | |
| `relay.on` / `relay.off` | none | `on` energizes the relay, waits `relay.boot_delay_s`, opens serial and initializes. It does not home. `off` closes serial first, then drops the relay. |
| `relay.status` | none | Read-only |
| `motion.home` | `axes?` (`["Z"]`, default all), `after_home?=true` | Also the explicit recovery from a latched fault. When all three axes home and the config sets `positions.after_home`, the node then moves there in the same stop epoch and reports the target as `after_home: [x, y, z]`. A partial home, or `after_home=false`, stays where homing left the machine, and `after_home` is null. |
| `motion.jog` | `axis, distance, feed?, wait?=true` | Relative move. Soft limits are checked on the node. |
| `motion.move` | `x?, y?, z?, feed?, wait?=true` | Absolute move of at least one axis |
| `motion.wait_idle` | `timeout_s?` | Completion barrier, then a fresh position check |
| `motion.position` | none | Confirmed position once homed. Before homing, the controller's report flagged `confirmed: false`. |
| `motion.stop` | none | Bypasses every lock and the line queue |
| `io.backlight` | `state?: on/off` or `level?: 0–255` | Exactly one. Sends the lines from `controller.outputs.backlight`. With a level template, `on` sends `on_level` and `level` 0 sends the `off` lines. The result reports `state`, `level` (null without a template), `sent` and the controller's `reply`. |
| `io.output` | `name`, `state?` or `level?` | Any configured output, the same way |
| `camera.status` | none | Read-only. Backend, mode and locked exposure. |
| `still.roi` | `roi?, format?=y8, discard_frames?` | Uncompressed crop taken now, with no motion |
| `still.full` | `path?` | Full 4056 × 3040 PNG saved under the staging directory, with nothing sent over the socket |
| `focus.step` | `z, settle_ms?, discard_frames?, roi?, format?=y8, approach?=from_below` | Composite step described below |

Moves wait for completion unless `wait` is false. When they wait, the controller's completion barrier must finish and a fresh position report must match the target within `controller.position_tolerance_mm`. Only then does the reply arrive.

### Stills

`roi` is `[x, y, w, h]` in full-resolution sensor pixels. It is clamped to the sensor and aligned to even values. The result returns the ROI actually used, and the default is the centred 512 × 512 region. Every ROI is a crop of the full 4056 × 3040 frame. It is never binned or scaled, so focus found on a crop transfers to the full tile.

| `format` | Payload |
|---|---|
| `y8` | w × h bytes of luma |
| `rgb888` | w × h × 3 bytes |

No JPEG is used in this path. The Picamera2 session runs at full resolution with locked `camera.exposure_us`, `camera.analogue_gain` and `camera.colour_gains`. All three must be set in the config, or ROI commands return `CAMERA_NOT_CONFIGURED`. The session closes after `camera.idle_timeout_s`, or before `still.full` runs. Without Picamera2, each ROI request runs one `rpicam-still --immediate -e yuv420` and crops the result. That fallback is much slower.

Before any exposure, the node refuses to capture if a fault is latched. When axes are homed, it also runs the completion barrier and position check.

### focus.step

1. Move Z. With `approach=from_below`, a target below the current Z, or level with it after a downward move, is reached via `z - focus.backlash_mm`, so the last travel is always upward.
2. Wait for the completion barrier, then confirm a fresh position report.
3. Settle. The camera drops frames until the first row of a frame began exposing at least `settle_ms` after completion, and until at least `discard_frames` frames have been dropped.
4. Return the ROI.

`result.timing` reports `t_motion_complete`, `t_settle_end` and `t_exposure_start` (Unix seconds), plus phase durations. The node logs the same values as `CLOCK_BOOTTIME` nanoseconds. Picamera2 exposure start is `SensorTimestamp − ExposureTime`. The rpicam fallback reports the process start instead, which is earlier than the real exposure and therefore conservative.

## Error codes

| Code | Meaning |
|---|---|
| `BAD_REQUEST`, `UNKNOWN_COMMAND`, `INVALID_PARAMS` | Malformed request |
| `NOT_CONTROLLER`, `SESSION_HELD`, `AUTH_FAILED` | Session rules |
| `RELAY_OFF`, `CONTROLLER_NOT_READY`, `NOT_HOMED` | Precondition not met. Nothing was sent to the controller. |
| `OUT_OF_LIMITS` | Target or feed outside the configured limits. Nothing was sent. |
| `FAULTED` | A fault is latched. Motion and capture are inhibited until `motion.home` or a relay cycle. |
| `TIMEOUT`, `CONTROLLER_ERROR`, `POSITION_MISMATCH`, `DISCONNECTED` | Controller failure. These latch a fault. |
| `STOPPED` | `motion.stop` (or the watchdog) aborted this command |
| `UNKNOWN_OUTPUT` | The output or state is not in `controller.outputs`, or a level was asked of an output with no level template |
| `CAMERA_ERROR`, `CAMERA_NOT_CONFIGURED`, `FILE_EXISTS` | Camera and staging |
| `INTERNAL` | A bug. The traceback is in the node log. |

## Faults

An alarm, unexpected reset, disconnect, timeout, rejected motion line or position mismatch latches a fault. The node then clears homed state, aborts work in flight, emits an `alarm` event and refuses motion and capture. It never unlocks, resumes or rehomes on its own. Recovery is an explicit `motion.home`, or `relay.off` followed by `relay.on` and a home.

On Marlin, `motion.stop` sends `M410`, which stops the steppers abruptly. HW1 builds it with `EMERGENCY_PARSER`, so it acts at once. Steps may be lost, so homed state is cleared. On grblHAL, stop sends jog-cancel and feed-hold. It soft-resets once the hold is complete, and homed state is kept.

## Adding a command

Add a module under `commands/` with a decorated async function. The package imports every module in it, so nothing else changes. The command then appears in `system.list_commands`.

```python
from ..registry import Enum, Opt, command

@command("io.fan", params={"state": Enum("on", "off")},
         requires=["relay_on", "controller_ready"], lock="motion")
async def fan(ctx, state):
    """Switch the fan through the 'fan' output mapping."""
    return await ctx.motion.set_output("fan", state)
```

Commands reach hardware only through `ctx.motion` (MotionController), `ctx.camera` (CameraManager) and `ctx.node`. G-code belongs in `motion/dialects/` or in the config's output map, never in a command.
