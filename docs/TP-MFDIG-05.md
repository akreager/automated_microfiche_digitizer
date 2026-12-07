# TP-MFDIG-05 — Scan job and node supervision qualification

**Status:** Draft, 2026-12-06. Phase A (offline) is ready to run. Phase B (HW1 bench) is an outline and gets its procedure in a dated revision before the bench run.  
Revised 2026-12-07: JO-18 and JO-19 added (architect, after TL-MFDIG-04 R5).  
**Paired log:** [TL-MFDIG-05](TL-MFDIG-05.md)  
**Design:** [DN-MFDIG-16](DN-MFDIG-16.md) (job, dataset and supervision contract), [command socket](../capture-node/agent/server/README.md)

## Objective

Qualify the node side of DN-MFDIG-16 on HW1:

- the `job.*` and `dataset.*` commands and the job states (§10, §11);
- the staging layout, dataset files and acknowledgement (§7, §8);
- `map` and `per_tile` focus with warm-up (§6.4);
- the supervisor: TH0 input, blower curve, light rules and cutoffs (§9);
- the failure table (§12).

Phase A runs offline against the simulators. Phase B runs a 3 × 3 vertical slice on HW1, tests `map` focus between grid nodes and answers Q9. Nothing in DN-MFDIG-16 counts as qualified until Phase B passes.

## Rules for every test

- Nothing restores power, unlocks, resumes or rehomes by itself (AGENTS.md, DN-16 §12).
- Every final Z move approaches from below.
- No tile is exposed before the completion barrier, a fresh position report within tolerance and the settle delay.
- Thresholds marked placeholder in DN-16 come from the node config, not from code constants. Tests set them explicitly.

## Phase A — offline

### Preparation

Extend the simulators before the tests that need them:

- **Fake Marlin:** auto-report `C:<t> /0.00 @:0` lines at the `M155 S<n>` interval from a scripted TH0 curve, answer `M105`, and record every `M106`, `M107`, `M355` and `M84` line it receives.
- **TH0 script:** a list of (time, °C) points, interpolated, with a heat term while the light is on and a cooling term with the blower level. A flat-line or dropout segment stops the reports.
- **Failure injection:** serial loss, controller alarm or reset, command timeout, position mismatch, camera error, settle violation, staging write error and disk full.
- **Clock:** the supervisor and job runner take an injectable clock, so that timers (link timeout, light idle, max pause, warm-up, 30 s slope) run in test time.

Offline tests use the fakes and must pass at every commit (AGENTS.md).

### Procedure

| ID | Procedure | Pass criterion and evidence |
|---|---|---|
| JO-01 | Submit-time validation (DN-16 §6.3, §6.2, §9.6). One case per reason: unknown schema major, missing required field, `node_id` mismatch, job running, staged dataset with the same `job_id`, tile outside soft limits, focus point or sweep outside the calibrated focus window, staging space below 1.2 × tiles × payload bytes, controller faulted, relay off and cannot switch on, exposure not within one line time of a whole number of PWM periods. | Each case returns a structured error naming its reason. The simulator log shows no motion, light or blower line after the submit. No dataset directory is created. |
| JO-02 | Happy path: a 3 × 3 tile job with `map` focus on a 3 × 3 grid, `payload: raw`, run to `staged`. | Dataset in `ready/` only. Every §7.2 file present. `job.json` byte-identical to the submitted job. `sha256sum -c SHA256SUMS` passes. Nine `mfdig.tile/1` records, each with `t_exposure_start` > `t_settle_end`, `confirmed` within `position_tolerance_mm` of `commanded`, and `focus.source` `map`. `dataset.json` carries the calibration snapshot with a source and a `measured` or `placeholder` flag on every value. |
| JO-03 | Two-stage sweep (§6.4) on the fake camera with a known peak. | Coarse then fine sweep as specified. Fine peak within 5 µm of the scene's focus. 90 % depth recorded. Every final Z move in the log approaches from below. |
| JO-04 | `map` interpolation and leave-one-out. (a) A surface that is exactly bilinear per cell. (b) The same surface with one interior node raised 100 µm. (c) Raised 60 µm. | (a) Every tile Z within 1 µm of the surface. (b) The node exceeds the 75 µm tolerance, the job runs `per_tile` and `dataset.json` says so. (c) Stays `map`. Every sweep and every leave-one-out difference is in `focus.jsonl`. |
| JO-05 | Warm-up before mapping (§6.4). (a) A TH0 ramp that flattens. (b) A ramp that never flattens. | (a) Mapping starts once TH0 rises less than the configured rate (placeholder 0.2 °C a minute). (b) Mapping starts at `warmup_max_s`. Light and blower on throughout; both recorded in `telemetry.jsonl`. |
| JO-06 | Pause and resume (§10, §11). Pause mid-job, resume, run to the end. Then a second job paused past `max_pause_s`. | Pause finishes the current tile, light off, position held. Resume runs the completion barrier and position check, light on, waits `light_warmup_ms`, then continues with the next uncaptured tile. No tile is missing or duplicated. The second job fails and moves to `incomplete/`. Both pauses are in the pause log. |
| JO-07 | Server link loss (§5, §9.5). Drop the TCP session mid-capture. Separately, hold the session but send nothing for longer than `link_timeout_s`. Reconnect afterwards. | Light off and motion stop within one supervisor tick. Job `paused`, dataset still in `active/`. The blower follows its curve until TH0 is below the off point. Reconnecting does not resume the job. |
| JO-08 | Blower curve and light-on floor (§9.3). Step TH0 through the curve up and down. | Level equals the larger of the curve (with hysteresis) and the floor. `M106 P0` is sent only on a change and at most once every 2 s. |
| JO-09 | Light rules (§9.4): job end, pause, fault, `light_idle_s` with no capture, TH0 older than three report intervals. A bench client's light request with no job. | Light off in each case within one supervisor tick. A bench request switches the light through the supervisor, and `io.backlight` and `io.output name=led_fan` are requests to it. |
| JO-10 | Stale TH0 (§9.5). Stop reports for three intervals. (a) Reports resume after `M105`. (b) Nothing within 10 s more. | Light off, blower 255, `M105` sent. (b) Relay dropped and `THERMAL_SENSOR` latched. Last reading kept in the fault and in `telemetry.jsonl`. Nothing re-energizes the relay. |
| JO-11 | Runaway (§9.5). (a) Blower at 255, TH0 ≥ 55 °C and at least 0.2 °C above its value 30 s earlier. (b) 55 °C but flat. (c) Rising past 55 °C with the blower below 255. (d) With the 60 °C ceiling enabled in config: a slow climb that stalls at 60 °C. | (a) Relay dropped, `THERMAL_RUNAWAY` latched, job failed and moved to `incomplete/`. (b) and (c) no drop. (d) drop, and with the ceiling disabled no drop. A `power` event names the cause. |
| JO-12 | Serial loss with the relay on (§9.5). | Relay dropped, `DISCONNECTED` latched, job failed, dataset in `incomplete/`. |
| JO-13 | Failure table (§12). Inject every row: controller alarm, reset, timeout, position mismatch, camera error, settle violation, staging write error, disk full, operator abort, time budget (`max_duration_s`). | For each row the light, motion, relay, job and dataset outcomes match the table. Each case is one test. |
| JO-14 | Restart mid-job. Kill the agent during capture and start it again. | On start the dataset moves from `active/` to `incomplete/` with state `interrupted`, and the relay starts off. Every `tiles.jsonl` line written before the kill parses. No payload exists under its final name without its record's bytes on disk. |
| JO-15 | Transfer and acknowledgement (§8). `dataset.list`. Copy `ready/<id>/` with `rsync -a` to a temporary server root, verify `SHA256SUMS`, then `dataset.ack` with (a) the right hash, (b) a wrong hash, (c) an `incomplete/` dataset. | (a) A line in `acks.jsonl` and the dataset deleted. (b) Refused, nothing deleted. (c) Refused. No code path deletes an unacknowledged dataset. |
| JO-16 | Pause with motors energized (§11). | The job disables the stepper idle timeout through the dialect at start (`M84 S0` on Marlin) and restores it at the end, or fails a pause that would outlast it. The Marlin text stays in `agent/motion/dialects/`. |
| JO-17 | Config and contracts. Load the shipped configs and `offline-sim.yaml`. | New sections (calibration, supervisor, job timers, `illumination.pwm_period_us`) load and reject unknown keys. Each calibration entry has a value, source and flag. `hw1-marlin.yaml` still keeps the camera controls null, and its test passes. The server README lists the new commands, events and error codes. DN-16 notes any contract change in a dated line. |
| JO-18 | Lost controller reply during a job: drop the `ok` of a tile's `M400`, drop an incoming `M400`, and drop the `ok` of a `G1`. | The two barrier cases recover, the job continues, no tile is missing or duplicated, and `telemetry.jsonl` records each `lost_reply`. The `G1` case latches `LOST_REPLY`, fails the job and moves the dataset to `incomplete/`. |
| JO-19 | Supervisor light-off behind a stuck command: hold a line with no reply or keepalive, then trigger link loss, pause and a stale TH0. | Each light-off ignores the motion lock. If unacknowledged at `light_off_timeout_s`, the relay drops and `LIGHT_OFF_TIMEOUT` is latched. |

### Phase A disposition

Phase A passes when JO-01 to JO-19 pass offline on one commit, with the full offline suite green. Record the commit, the test count and the run time in TL-MFDIG-05.

## Phase B — HW1 bench (outline)

To be written as a dated revision of this plan before the bench run. It will cover:

| ID | Scope |
|---|---|
| JB-01 | Image build and load; offline suite at that commit; `node.yaml` with the calibration section and its hash. |
| JB-02 | Supervisor on HW1 with real TH0: blower curve, light-on floor, telemetry. Check Marlin's stepper idle timeout on the HW1 build. |
| JB-03 | Link loss on the bench: kill the session holder mid-job; light off, job paused, no automatic resume. |
| JB-04 | A 3 × 3 vertical-slice job with `map` focus after warm-up, staged to `ready/`. |
| JB-05 | `map` check: extra sweeps midway between grid nodes, against the 75 µm tolerance. |
| JB-06 | Q9: map two fiches and one reseat; does the surface repeat within 75 µm after one offset? |
| JB-07 | Pull with rsync over SSH from the workstation, verify, acknowledge; the node deletes only after the ack. |
| JB-08 | Memory through the job (CS-13 style), with the TL-MFDIG-04 CS-15 result in force. |

Cutoffs that drop the relay on heat (JO-10, JO-11) stay offline-only unless the operator asks for a bench test.
