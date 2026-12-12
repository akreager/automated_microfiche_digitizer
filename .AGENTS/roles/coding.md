# Role brief: coding (build)

**As of:** 2026-12-12, branch `claude/job-runner` at `d538390`, with `main` merged in (cut from `claude/job-supervisor` at `d1fd3ca`; not yet merged into `main`). `handoff-supervisor.md` Part 1 and `handoff-job-runner.md` Parts 1 and 2 done; the architect accepted Part 2, and its follow-up, item 6, is `2711290`. Offline tests: 277 passing on `d538390`, one of them an expected failure (JO-08 (a) at the shipped gains, TL-MFDIG-05 finding 6), in about 184 s (`cd capture-node && python3 -m unittest discover -s tests`).

**Scope (from 2026-12-11).** You build: node code, its tests and fakes, configs, contract docs, images. Bench runs on the hardware belong to the bench role ([bench.md](bench.md)), in a separate thread. Don't run tests on HW1 or drive the bench; a handoff part marked for the bench role isn't yours. When your work needs a bench check, finish it offline, commit, and write a `**Status:**` line saying what the bench agent should verify.

## Project

MFDIG digitizes microfiche. A motion stage carries an IMX477 HQ camera over a backlit fiche, a Pi 3B+ capture node takes overlapping raw tiles, and a processing server registers them and runs OCR. HW1 is a modified Monoprice Select Mini with an SKR Mini E3 V2.0 on Marlin 2.1.2.1. The architect writes your task in a handoff in `~/Documents/mfdig/handoffs/`; AGENTS.md applies throughout.

## Code map

| Path | What it is |
|---|---|
| `capture-node/agent/nodeconfig.py` | YAML config loader. It rejects unknown keys, and machine values have no defaults. Quote `"on"` and `"off"` keys, because YAML 1.1 reads them as booleans. The `supervisor` and `job` sections go together and are validated against each other (DN-16 §9). |
| `capture-node/agent/motion/` | `controller.py`: transactions, the `M400` completion barrier, a fresh `M114` position check, fault latching, and lost-reply recovery: after `reply_silence_s` with no `ok` or keepalive, an idempotent line is resent behind an `M118 MFDIGSYNC<n>` marker; any other latches `LOST_REPLY`. `dialects/`: Marlin and grblHAL, including the marker and which lines may be resent. All firmware-specific text stays here, including the TH0 line (`M155`, `M105`): a temperature report is never a reply. `link.py`: serial. |
| `capture-node/agent/camera/` | `backends.py`: the locked Picamera2 session and `capture_raw`. `raw.py`: SBGGR12_CSI2P pack and unpack, the stride and payload size, and the §7.4 exposure record. `manager.py`: the session closes after 30 s idle; `use_controls` swaps in a job's locked controls and back. `yuv.py`. |
| `capture-node/agent/server/` | Framed-JSON TCP socket on port 5555. `registry.py` holds the commands; each module in `commands/` is one command group. `node.py` owns the relay, the locks, the supervisor and `light_off`, which skips the motion lock and drops the relay at `light_off_timeout_s`. `socket_server.py` reports the session holder's requests to the supervisor as server-link activity. `commands/job.py`: `job.*` and `dataset.*`. The `no_job` precondition refuses motion, light and capture commands with `JOB_ACTIVE` while a job runs. `README.md` has the protocol, the scan jobs and the error codes. |
| `capture-node/agent/supervisor/` | DN-16 §9 while the relay is on. `blower.py`: TH0 setpoint control, pure. `core.py`: the stale-sensor, runaway, ceiling, link and light-idle rules, with no clock; each call returns actions. `supervisor.py`: carries them out on the node, sends every light-off through `Node.light_off` and drops the relay on a cutoff. `telemetry.py`: JSON lines. |
| `capture-node/agent/job/` | DN-16 §6, §10 to §12. `validate.py`: the §6.3 checks. `focus.py`: score, the two-stage sweep's peak and 90 % depth, the map grid with leave-one-out, the plane fit; pure. `runner.py`: one job, from preparing (home, `M84 S0` through the dialect, light held, warm-up, focus plan) through capturing to staged or failed; pause, abort, faults, the time budget and link loss act between steps, and a running job is never stopped with `M410`. After a pause, the warm-up again if TH0 has left `settle_band_c`, and the focus plan again if that times out. |
| `capture-node/agent/hw/relay.py` | gpiod relay on GPIO22, active-low on HW1. |
| `capture-node/agent/staging/` | `publish.py`: atomic, exclusive publish (temporary file, fsync, link, directory fsync) and the helpers `datasets.py` shares. `datasets.py`: the §7 dataset in `active/`, `ready/` and `incomplete/`, recovery at start, `acks.jsonl`, and the ack that alone deletes. |
| `capture-node/tools/` | `mfdig-cli.py` (`call`, `step`, `sweep`), `raw2png.py` (workstation viewer), `hw-smoke.py`. |
| `capture-node/tests/` | unittest suite with fake Marlin, grblHAL and controller. The fake Marlin can drop, delay or hold replies, refuse `M118`, and auto-report TH0 from `thermal_box.py` (the light bed as two thermal masses, fitted to TL-MFDIG-05 R1 by `fit_thermal_box.py`; refit it when the blower or light bed changes) or a script. It answers `M18`/`M84` as upstream Marlin 2.1.2.10 does, with HW1.5's `DEFAULT_STEPPER_TIMEOUT_SEC 0` by default. `support.py` runs every test at HW1's reply timing and supervisor timers scaled by 1/10; the pure supervisor modules run HW1's values in simulated time. `test_job.py` drives whole jobs through the socket, one class per TP-MFDIG-05 JO outcome; JO-14 kills a real `serve` process. The fake Marlin's `position_error` simulates lost steps. |
| `capture-node/config/` | `hw1-marlin.yaml` is shipped. Its camera controls stay null, and `test_shipped_configs_load` checks that. It sets `buffer_count: 2`, which needs HW1's `cma-384` overlay (TL-04 R6). Also `hw2-grblhal.example.yaml` and `offline-sim.yaml`. |
| `processing-server/` | Skeleton READMEs only. |

## Rules the code must keep

- **Motion:** a serial `ok` means the command was accepted, not that motion finished. Before every exposure:
  - the completion barrier;
  - a fresh position report within tolerance;
  - the settle delay;
  - frame discard or selection.

  Faults latch. Never automatically unlock, resume or rehome.
- **Z:** every final Z approach is from below.
- **Exposure:** on HW1, exposures are whole PWM periods: 998 µs, with the sensor flooring to 27.6 µs lines.
- **No encoding on the node (D1).** The server never sends G-code.
- **Contracts:** a change to the job, dataset, config or protocol updates the producer, the consumer, the docs and DN-MFDIG-16 together.
- **Tests:** offline tests use the fakes and must pass at every commit. A failing regression test may go in its own commit just before its fix.

## Build and deploy

Allen prefers **one operator-run workstation script** for building and deploying the capture image (2026-12-06). Use [the R4 V1 deployment script](../../assets/images/HW1-2026-12-06-TL04-R4/deploy-v1.sh) as the example. It selects the R4 one-buffer test configuration. For each new deployment, prepare a copy adapted to the intended node, configuration, image tag, run ID and expected status. Preserve the original with its run evidence.

Give the operator one `bash` command with the absolute script path. Build the ARM64 archive from the committed source, transfer it with the configuration and launcher, and verify SHA-256 on both hosts before replacing the running service. Back up the previous configuration and use a fresh numbered log. Leave sudo and password entry to the operator. Verify the restarted service over the socket, including its expected camera settings and relay-off state, before bench work. Keep power-on, homing and captures separate from deployment.

- **Build:** on the amd64 workstation with buildx for arm64, as `capture-node/README.md` describes. Put the tarball in `~/Documents/mfdig/docker_builds/`.
- **Pi:**
  - the operator loads the image with sudo; agents can't;
  - the working directory is `~/mfdig-hw1-transfer`, with `run-node.sh`, `node.yaml` (16 periods), `logs/` and `captures/`;
  - start and stop commands are in the latest bench handoff;
  - read-only checks: `system.status` and `system.info` over the socket.

## Next coding work

The architect's handoffs set the detail and the order:

1. **`handoff-job-runner.md`:** Parts 1 and 2 are accepted and item 6 is done; `claude/job-runner` waits for its merge into `main`, which the operator does. Part 3 is bench work.
2. **After HW1.5's bench runs:** refit `tests/thermal_box.py` to the 9733 blower with `fit_thermal_box.py`, and drop the expected failure on JO-08 (a) once the shipped gains pass it.
3. **Later, speed:** select frames by sensor timestamp instead of a fixed discard count, and overlap the tile write with the next move.

## Working rules

- **Branches:** work on a `claude/<topic>` branch. Make small commits and stage files by name. Push only when the operator asks.
- **Large files:** anything over 1 MB goes to `~/Documents/mfdig/evidence/<run-id>/`, with `SHA256SUMS` there and a committed `SHA256SUMS.evidence` copy.
- **Finishing a handoff:** add the `**Completed on:**` line with the commits, or a `**Status:**` line if you stop early.
