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

Requests on one connection run concurrently and replies can arrive out of order, so match them by `id`. Commands that share a lock still run one at a time. Events are `relay`, `controller`, `disconnected`, `alarm`, `homed`, `session`, with the [supervisor](#supervisor) `thermal`, `power` and `link`, and during a [scan job](#scan-jobs) `job`. A `controller` event with `"kind": "lost_reply"` reports each [lost-reply recovery](#lost-replies): `line`, `resent`, `surplus_oks`, `ms` (from the line's write to the end of recovery) and `recovered`.

### Sessions

Exactly one client controls the node. The first `session.claim` wins. If `server.auth_token` is set, the claim must include it as `token`. Other clients may run the commands marked read-only below. A claim ends with `session.release` or when its connection closes.

If the controlling client disconnects while motion is in progress, the node stops motion, except under a running job, which pauses after the move in flight instead. `motion.stop` is accepted from **any** client, deliberately, so a second terminal can always stop the machine; during a job, that fails the job.

The session holder is the server link (DN-MFDIG-16 §5). With the [supervisor](#supervisor), the link is up while the holder has a request in flight, or has sent one or had its reply within `job.link_timeout_s`. It is lost when the holder disconnects or releases the session, or after that time with nothing in flight. Then the light goes off at once, and on a timeout motion stops too, except under a running job, which pauses after the move in flight so position stays trusted (§11). A holder that waits longer between requests sends `system.ping`. The next request restores the link; the light stays off until asked for again, and a paused job until `job.resume`. Each change emits `link`: `up`, and when lost `reason`.

## Commands

`system.list_commands` returns this table from the code, with parameter types and docs. Units are mm, mm/min and sensor pixels, in machine coordinates.

| Command | Params | Notes |
|---|---|---|
| `system.ping` / `system.info` / `system.status` / `system.list_commands` | none | Read-only. `info` reports the dialect, firmware string, Picamera2 version and sensor size. `status` reports `motion.lost_replies`, the lost-reply recoveries run since the agent started, and `supervisor`: whether it runs, the last TH0 and its age, the light, the blower level and request, the link, the cause of any relay drop it made (`tripped`) and its config. Null without a supervisor section. |
| `session.claim` / `session.release` | `token?` | |
| `relay.on` / `relay.off` | none | `on` energizes the relay, waits `relay.boot_delay_s`, opens serial and initializes. On Marlin, initializing includes `M118 MFDIGSYNC0`, which must be echoed or `on` fails with `CONTROLLER_ERROR`. With the supervisor it then starts TH0 reports (`M155 S<n>`) and reads TH0 once (`M105`). It does not home. `off` closes serial first, then drops the relay. Every relay drop emits a `power` event with its cause. |
| `relay.status` | none | Read-only |
| `motion.home` | `axes?` (`["Z"]`, default all), `after_home?=true` | Also the explicit recovery from a latched fault. When all three axes home and the config sets `positions.after_home`, the node then moves there in the same stop epoch and reports the target as `after_home: [x, y, z]`. A partial home, or `after_home=false`, stays where homing left the machine, and `after_home` is null. |
| `motion.jog` | `axis, distance, feed?, wait?=true` | Relative move. Soft limits are checked on the node. |
| `motion.move` | `x?, y?, z?, feed?, wait?=true` | Absolute move of at least one axis |
| `motion.wait_idle` | `timeout_s?` | Completion barrier, then a fresh position check |
| `motion.position` | none | Confirmed position once homed. Before homing, the controller's report flagged `confirmed: false`. |
| `motion.stop` | none | Bypasses every lock and the line queue |
| `io.backlight` | `state?: on/off` or `level?: 0–255` | Exactly one. Sends the lines from `controller.outputs.backlight`. With a level template, `on` sends `on_level` and `level` 0 sends the `off` lines. The result reports `state`, `level` (null without a template), `sent` and the controller's `reply`. On and levels above 0 take the motion lock. With the supervisor they need a fresh TH0 reading, or fail with `THERMAL_SENSOR`; the blower is set first, and the result adds `blower`. Off does not wait for the motion lock: its line queues behind any line in flight and must be acknowledged within `controller.light_off_timeout_s`, or the node drops the relay and replies `LIGHT_OFF_TIMEOUT` (DN-MFDIG-16 §9.4). |
| `io.output` | `name`, `state?` or `level?` | Any configured output, the same way, under the motion lock. With the supervisor, `backlight` behaves as `io.backlight`, and `led_fan` is a request that may raise the blower but never lower it below the supervisor's level. Its result reports `requested` and the resulting `level`; `sent` is empty when the level did not change. |
| `camera.status` | none | Read-only. Backend, mode, configured `buffer_count` and locked exposure. |
| `still.roi` | `roi?, format?=y8, discard_frames?` | Uncompressed crop taken now, with no motion |
| `still.full` | `path?, settle_ms?, discard_frames?` | Full 4056 × 3040 raw Bayer tile and a JSON sidecar, saved under the staging directory with nothing sent over the socket. See [still.full](#stillfull). |
| `focus.step` | `z, settle_ms?, discard_frames?, roi?, format?=y8, approach?=from_below` | Composite step described below |
| `job.submit` | `job`: the job file's text as a string, stored byte-for-byte as `job.json`, or the object, stored as compact JSON | Validates the job (DN-MFDIG-16 §6.3) and starts it in the background; returns `job_id`, `dataset_id` and `state`. A refusal is `JOB_REJECTED` with `details.reason`: `json`, `schema`, `missing_field`, `node_id`, `invalid`, `out_of_limits`, `focus_window`, `focus_grid`, `pwm`, `job_running`, `job_staged`, `staging_space`, `faulted` or `relay`. Nothing moves and no dataset is made before every check passes. It switches the relay on if it is off. It runs under the power lock, so it waits for a `relay.on`, `relay.off` or another `job.submit` in progress. Needs the `supervisor` and `job` config sections. See [Scan jobs](#scan-jobs). |
| `job.status` | none | Read-only. The current or last job: `state`, `where` (`active`, `ready`, `incomplete`), `tiles` (`total`, `captured`), `elapsed_s`, `fault`, `pause_reason`, `focus` (`mode`, `used`), the last `warmup`, and `sums_sha256` once staged. `job` is null if none was submitted since the agent started. |
| `job.pause` / `job.resume` | none | Pause: light off at once, then the job stops after the step in flight and holds position with the motors energized; replies once paused. Resume, only from `paused`: completion barrier and position check, light on, `job.light_warmup_ms`, then the next uncaptured tile. If TH0 is then outside `job.settle_band_c` of the setpoint, the warm-up runs again first, and if it times out, the focus plan too. Nothing resumes by itself. |
| `job.abort` | `reason?` | Stops after the move in flight, light off; the dataset moves to `incomplete/` with `ABORTED`. Replies once the job has failed. |
| `dataset.list` | none | Read-only. Datasets in `ready/` and `incomplete/`: `dataset_id`, `where`, `state`, `job_id`, `bytes`, `files`, and for `ready/` `sums_sha256`. |
| `dataset.ack` | `dataset_id, sums_sha256` | After the server has pulled and verified a `ready/` dataset (§8): the node compares `sums_sha256` with the SHA-256 of its own `SHA256SUMS`, appends a line to `acks.jsonl`, then deletes the dataset. A mismatch is `ACK_MISMATCH` and deletes nothing. A dataset in `active/` or `incomplete/` is `DATASET_NOT_READY`. The delete runs in a worker thread, so a running job carries on. |

While a job is preparing, capturing or paused it owns motion, the camera and the light: `motion.home`, `jog`, `move`, `wait_idle` and `position`, `io.backlight`, `io.output`, `still.roi`, `still.full` and `focus.step` reply `JOB_ACTIVE`.

Moves wait for completion unless `wait` is false. When they wait, the controller's completion barrier must finish and a fresh position report must match the target within `controller.position_tolerance_mm`. Only then does the reply arrive.

### Stills

`roi` is `[x, y, w, h]` in full-resolution sensor pixels. It is clamped to the sensor and aligned to even values. The result returns the ROI actually used, and the default is the centred 512 × 512 region. Every ROI is a crop of the full 4056 × 3040 frame. It is never binned or scaled, so focus found on a crop transfers to the full tile.

| `format` | Payload |
|---|---|
| `y8` | w × h bytes of luma |
| `rgb888` | w × h × 3 bytes |

No JPEG is used in this path. The Picamera2 session runs at full resolution with locked `camera.exposure_us`, `camera.analogue_gain` and `camera.colour_gains`. All three must be set in the config, or ROI commands and `still.full` return `CAMERA_NOT_CONFIGURED`. The session closes after `camera.idle_timeout_s`. `still.full` takes its frame from the same session and leaves it open. Without Picamera2, each ROI request runs one `rpicam-still --immediate -e yuv420` and crops the result. That fallback is much slower.

Before any exposure, the node refuses to capture if a fault is latched. When axes are homed, it also runs the completion barrier and position check.

### still.full

**Status:** offline-tested against a stub Picamera2 and the fake camera. The bench check is TL-MFDIG-04 R3.

The node does no encoding (DN-MFDIG-16 D1). `still.full` writes the raw buffer of one frame from the locked session exactly as libcamera delivers it, as `<name>.raw`, and a `<name>.json` sidecar beside it. `path` is a relative `.raw` name inside the staging directory, and its parent must exist. The default is `full-<UTC timestamp>.raw`.

1. The stationary check runs as for `still.roi`: no capture while a fault is latched, and with axes homed, the completion barrier and a fresh position report.
2. The frame must begin exposing after the check, and at least `settle_ms` (default `focus.settle_ms`) after the barrier's completion. With no axis homed nothing can have moved, so only the first condition applies. At least `discard_frames` (default `focus.discard_frames`) frames are dropped, and the frame's metadata must show the locked exposure and gain.
3. Both files are written to temporary names, synced, then hard-linked into place, so neither is overwritten and a reader never sees a partial file. If either name exists, the reply is `FILE_EXISTS` and nothing is written.

On HW1 the raw stream is `SBGGR12_CSI2P`, 4056 × 3040, with rows 6112 bytes apart: 18 580 480 bytes per tile. The sidecar records the format from the stream configuration in use, not from constants:

| Sidecar field | Content |
|---|---|
| `schema` | `mfdig.still/1`. The fields follow the DN-MFDIG-16 `mfdig.tile/1` record, without the job fields. |
| `file`, `bytes`, `sha256` | The raw file |
| `format` | `kind: raw`, `fourcc`, `width`, `height`, `stride`, `bytes`, `bit_depth`, `bayer` (for example `BGGR`) and `packing` (`CSI2P`: two 12-bit pixels in three bytes) |
| `commanded`, `confirmed` | The last commanded target and the fresh reported position, in machine mm. Null with no axis homed. |
| `timing` | `t_motion_complete`, `t_settle_end` and `t_exposure_start`, each as `utc` and `boottime_ns`, and `settle_ms` |
| `exposure` | Configured Picamera2 `buffer_count`. Delivered `exposure_us`, `analogue_gain`, `digital_gain` and `colour_gains`; `black_level` per Bayer site in raw DN, in libcamera's R, Gr, Gb, B order; `frames_discarded`; `timestamp_source`; and the `requested` locked controls |
| `metadata` | The frame's Picamera2 metadata, unmodified |

The reply carries `path`, `sidecar`, `bytes`, `sha256`, `format`, `position`, `exposure_us` and `gain` as delivered, `frames_discarded`, `t_start`, `t_saved`, and a `timing` block like `focus.step`'s, with `capture_ms` and `write_ms`. The rpicam fallback cannot deliver the raw buffer without encoding it, so with that backend `still.full` returns `CAMERA_ERROR`.

To view a tile, copy both files to the workstation and run `tools/raw2png.py <name>.raw`. It checks the SHA-256, reports the exposure and the clipped pixels per Bayer site, and writes an 8-bit sRGB PNG at full resolution. For measurements, import it and use `load()`, which returns the linear raw values.

### focus.step

1. Move Z. With `approach=from_below`, a target below the current Z, or level with it after a downward move, is reached via `z - focus.backlash_mm`, so the last travel is always upward.
2. Wait for the completion barrier, then confirm a fresh position report.
3. Settle. The camera drops frames until the first row of a frame began exposing at least `settle_ms` after completion, and until at least `discard_frames` frames have been dropped.
4. Return the ROI.

`result.timing` reports `t_motion_complete`, `t_settle_end` and `t_exposure_start` (Unix seconds), plus phase durations. The node logs the same values as `CLOCK_BOOTTIME` nanoseconds. Picamera2 exposure start is `SensorTimestamp − ExposureTime`. The rpicam fallback reports the process start instead, which is earlier than the real exposure and therefore conservative.

## Scan jobs

A job (DN-MFDIG-16 §6, `mfdig.job/1`) runs on the node with no client in the loop. It goes from `preparing` to `capturing`, and ends `staged`, with its dataset in `ready/`, or `failed`, with it in `incomplete/` (§11). The server watches `job` events or polls `job.status`, pulls `ready/<dataset_id>/`, checks `SHA256SUMS` and calls `dataset.ack`. The layout is in [staging](../staging/README.md).

- **Preparing:** the firmware is recorded and the job's camera controls locked. The node homes if it is not homed; otherwise it runs the completion barrier and a position check. It turns the stepper idle timeout off through the dialect (`M84 S0` on Marlin), so a pause keeps holding current. The light comes on; the job holds it, so `job.light_idle_s` does not apply. Warm-up lasts until TH0 has stayed within `job.settle_band_c` of the setpoint for `job.settle_s`, or `job.warmup_max_s`. Then the focus plan: `fixed` (`z_start`), or `plane` or `map` from two-stage sweeps at `points_xy` (§6.4). A `map` whose leave-one-out check misses a node by more than `job.focus_tolerance_mm`, or a `plane` with a residual over it, falls back to `per_tile`, a sweep at every tile, and `dataset.json` says so.
- **Capturing:** for each tile not yet captured, the move, with every final Z approach from below by `focus.backlash_mm`; the completion barrier and a fresh position check; `focus.settle_ms`, once; then the exposure, no earlier than `job.light_warmup_ms` after the light came on. An exposure that starts before the settle ends is a `CAMERA_ERROR`. The payload is written under a temporary name, synced and renamed, and then its `mfdig.tile/1` record is appended to `tiles.jsonl`.
- **End:** light off, the stepper idle timeout back to `controller.stepper_timeout_s`, the configured camera controls back, `SHA256SUMS`, then the rename to `ready/`. A failure does the same as far as the controller link allows and moves the dataset to `incomplete/`, with the fault in `dataset.json`.
- **Between steps:** a pause, an abort, a fault, the time budget and link loss take effect after the step in flight, so the move finishes and position stays trusted. On `job.pause` and on link loss the light goes off at once, even behind a stuck line; an exposure it cuts is taken again after resume. A pause during preparing repeats the warm-up and the focus plan. After a pause during capturing, the warm-up runs again if TH0 has left `job.settle_band_c`, and the focus plan too if that warm-up times out; `dataset.json` records each warm-up with its `trigger`, `start` or `resume`. A pause longer than the smaller of `limits.max_pause_s` and `job.max_pause_s` fails the job with `PAUSE_TIMEOUT`; running past `limits.max_duration_s` fails it with `TIME_BUDGET`.
- **Restart:** at start the node moves any dataset still in `active/` to `incomplete/` with state `interrupted` (`INTERRUPTED`). The relay starts off.

`job` events carry `job_id`, `dataset_id`, `state`, `tiles_captured` and `tiles_total`; for each tile captured also `tile` (`tile_id`, `seq`, `z`, `source`), for a pause `reason`, for a failure `fault`, and once staged `sums_sha256`. Every node event while the job runs is also appended to its `telemetry.jsonl`.

## Error codes

| Code | Meaning |
|---|---|
| `BAD_REQUEST`, `UNKNOWN_COMMAND`, `INVALID_PARAMS` | Malformed request |
| `NOT_CONTROLLER`, `SESSION_HELD`, `AUTH_FAILED` | Session rules |
| `RELAY_OFF`, `CONTROLLER_NOT_READY`, `NOT_HOMED` | Precondition not met. Nothing was sent to the controller. |
| `OUT_OF_LIMITS` | Target or feed outside the configured limits. Nothing was sent. |
| `FAULTED` | A fault is latched. Motion and capture are inhibited until `motion.home` or a relay cycle. |
| `TIMEOUT`, `CONTROLLER_ERROR`, `POSITION_MISMATCH`, `DISCONNECTED` | Controller failure. These latch a fault. |
| `LOST_REPLY` | A reply was lost and could not be recovered: the line was not idempotent, so it was not resent, or neither it nor its resend was answered before the sync marker. Its outcome is unknown. Latches a fault. |
| `LIGHT_OFF_TIMEOUT` | A backlight off was not acknowledged within `controller.light_off_timeout_s`, was rejected, or could not be sent. The node dropped the relay, which cuts the light's power. Latched until `relay.on`. |
| `THERMAL_SENSOR` | Refused: no fresh TH0 reading, so the light stays off. Latched: no reading for `stale_reports` intervals nor within `stale_query_s` of `M105`, so the supervisor dropped the relay. The fault keeps the last reading (`th0`, `th0_age_s`). Latched until `relay.on`. |
| `THERMAL_RUNAWAY` | The runaway rule or the optional ceiling fired and the supervisor dropped the relay. The fault keeps `th0`, `blower_level` and, for runaway, `th0_earlier`. Latched until `relay.on`. |
| `STOPPED` | `motion.stop` (or the watchdog) aborted this command |
| `UNKNOWN_OUTPUT` | The output or state is not in `controller.outputs`, or a level was asked of an output with no level template |
| `CAMERA_ERROR`, `CAMERA_NOT_CONFIGURED`, `FILE_EXISTS` | Camera and staging |
| `JOB_REJECTED` | `job.submit` refused the job; `details.reason` names the rule. Nothing moved and no dataset was made. |
| `JOB_ACTIVE` | A job owns motion, the camera and the light until it ends |
| `JOB_STATE` | No job, or the job is not in a state the command needs, such as `job.resume` while capturing |
| `ABORTED`, `TIME_BUDGET`, `PAUSE_TIMEOUT`, `INTERRUPTED` | In a failed job's fault: `job.abort`; past `limits.max_duration_s`; a pause past its limit; the agent stopped mid-job |
| `FOCUS_FAILED` | A job's focus sweep found no peak inside its window |
| `STAGING_ERROR` | A dataset file could not be written. The fault has `errno` and `disk_full`. |
| `DATASET_UNKNOWN`, `DATASET_NOT_READY`, `ACK_MISMATCH` | `dataset.ack`: no such dataset; not in `ready/`; the hash differs, and nothing was deleted |
| `INTERNAL` | A bug. The traceback is in the node log. |

## Supervisor

With a `supervisor` section in the config (DN-MFDIG-16 §9; [config](../../config/README.md)), the node supervises the light, the light-bed blower and the controller power whenever the relay is on, with or without a client. It is the only code that switches the light and the blower. TH0 comes from Marlin's chamber sensor, auto-reported every `report_interval_s`; a report is never taken as a command's reply.

- **Blower:** holds TH0 at `setpoint_c` while the light is on, with proportional plus integral control, never below `min_level` and never above 255 (§9.3). From off it starts with `kick_level` for `kick_ms`. At or above `setpoint_c + override_c` it runs at 255. With the light off it runs at 255 until TH0 is below `cool_off_c`, then stops. `M106` goes only on changes of at least `deadband_levels`, or at a limit, at most every 2 s.
- **Light off:** on server link loss, on a job's pause, after `job.light_idle_s` with no capture (not while a job holds the light), on a controller fault, and when TH0 is stale. Every light-off takes the `io.backlight off` path above, without the motion lock.
- **Stale TH0:** no reading for `stale_reports` intervals: light off, blower 255, `M105`. Still none within `stale_query_s`: the relay drops and `THERMAL_SENSOR` latches.
- **Runaway:** blower commanded 255, TH0 at or above `runaway_c` and at least `runaway_rise_c` above its value `runaway_window_s` earlier: the relay drops and `THERMAL_RUNAWAY` latches. So does `ceiling_c` when it is set.
- **Serial loss with the relay on:** the relay drops; `DISCONNECTED` stays latched.

Recovery after a drop is the operator's: `relay.on`, then a home. The node never restores power by itself.

Each report emits `thermal`: `th0`, `setpoint`, `error`, `level` (sent), `output` (the controller's), `limit` (`min`, `max` or null), `saturated` (at 255 for more than `ti_s`), `mode` (`control`, `kick`, `override`, `cooling`, `off`, `no_reading`), `light` and `light_level`. Each relay drop emits `power`: `on: false`, `cause` (`relay off`, `shutdown`, `light_off_timeout`, `thermal_sensor`, `thermal_runaway`, `thermal_ceiling`, `serial_lost`, `relay_on_failed`) and, for a cutoff, `code`, `message` and the readings. While a job runs, every event is also appended to its `telemetry.jsonl`.

## Faults

An alarm, unexpected reset, disconnect, timeout, unrecovered lost reply, rejected motion line, position mismatch, light-off timeout or thermal cutoff latches a fault. The node then clears homed state, aborts work in flight, emits an `alarm` event and refuses motion and capture. It never unlocks, resumes or rehomes on its own. Recovery is an explicit `motion.home`, or `relay.off` followed by `relay.on` and a home.

### Lost replies

TL-MFDIG-04 R5 lost one Marlin reply in about 1,400 barriers (finding 13). On Marlin, a line that gets no `ok` and no `busy` keepalive for `controller.reply_silence_s` starts a recovery. If the line is idempotent (`M400`, `M114`, `M105`, `M115`, `G90`, `M355`, `M106`, `M107` or `M155`), the node resends it. It then sends `M118 MFDIGSYNC<n>`. Marlin runs lines in order, so the echoed marker proves that every earlier line has run. The resend's reply resolves the line, including `M114`'s position, and any surplus `ok` before the marker is discarded and counted. A line that is not idempotent, such as a move, is not resent: the marker's arrival latches `LOST_REPLY`. No marker within `command_timeout_s`, extended by keepalives, latches `TIMEOUT`. No exposure starts while a barrier is unresolved. grblHAL has no recovery and keeps the plain timeouts.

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
