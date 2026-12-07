# Role brief: coding

**As of:** 2026-12-07, branch `claude/lost-reply` (from `claude/camera-memory`; neither merged into `main`). Offline tests: 116 passing (`cd capture-node && python3 -m unittest discover -s tests`).

## Project

MFDIG digitizes microfiche. A motion stage carries an IMX477 HQ camera over a backlit fiche, a Pi 3B+ capture node takes overlapping raw tiles, and a processing server registers them and runs OCR. HW1 is a modified Monoprice Select Mini with an SKR Mini E3 V2.0 on Marlin 2.1.2.1. The architect writes your task in a handoff in `~/Documents/mfdig/handoffs/`; AGENTS.md applies throughout.

## Code map

| Path | What it is |
|---|---|
| `capture-node/agent/nodeconfig.py` | YAML config loader. It rejects unknown keys, and machine values have no defaults. Quote `"on"` and `"off"` keys, because YAML 1.1 reads them as booleans. |
| `capture-node/agent/motion/` | `controller.py`: transactions, the `M400` completion barrier, a fresh `M114` position check, fault latching, and lost-reply recovery: after `reply_silence_s` with no `ok` or keepalive, an idempotent line is resent behind an `M118 MFDIGSYNC<n>` marker; any other latches `LOST_REPLY`. `dialects/`: Marlin and grblHAL, including the marker and which lines may be resent. All firmware-specific text stays here. `link.py`: serial. |
| `capture-node/agent/camera/` | `backends.py`: the locked Picamera2 session and `capture_raw`. `raw.py`: SBGGR12_CSI2P pack and unpack. `manager.py`: the session closes after 30 s idle. `yuv.py`. |
| `capture-node/agent/server/` | Framed-JSON TCP socket on port 5555. `registry.py` holds the commands; each module in `commands/` is one command group. `node.py` owns the relay, the locks and `light_off`, which skips the motion lock and drops the relay at `light_off_timeout_s`. `README.md` has the protocol and the error codes. |
| `capture-node/agent/hw/relay.py` | gpiod relay on GPIO22, active-low on HW1. |
| `capture-node/agent/staging/publish.py` | Atomic, exclusive publish: temporary file, fsync, link, directory fsync. |
| `capture-node/tools/` | `mfdig-cli.py` (`call`, `step`, `sweep`), `raw2png.py` (workstation viewer), `hw-smoke.py`. |
| `capture-node/tests/` | unittest suite with fake Marlin, grblHAL and controller. The fake Marlin can drop, delay or hold replies and refuse `M118`. `support.py` runs every test at HW1's reply timing scaled by 1/10. |
| `capture-node/config/` | `hw1-marlin.yaml` is shipped. Its camera controls stay null, and `test_shipped_configs_load` checks that. Also `hw2-grblhal.example.yaml` and `offline-sim.yaml`. |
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

The architect's handoff sets the detail and the order.

1. **DN-MFDIG-16 on the node:**
   - commands: `job.submit`, `job.status`, `job.pause`, `job.resume`, `job.abort`, `dataset.list`, `dataset.ack`;
   - the `active/`, `ready/` and `incomplete/` staging dirs and `acks.jsonl`;
   - `tiles.jsonl`, `focus.jsonl` and `telemetry.jsonl`;
   - `map` and `per_tile` focus;
   - the supervisor: TH0 parsing, blower curve, light rules, link-loss light-off and relay cutoffs;
   - a `calibration` config section;
   - `illumination.pwm_period_us`.

   Extend the simulators first, with scripted TH0 ramps and failure injection (planned TP-MFDIG-05).
2. **Camera memory:** CMA headroom, with `cma-384` or `buffer_count` 1, then a soak of about 200 tiles.
3. **Speed:** select frames by sensor timestamp instead of a fixed discard count, and overlap the tile write with the next move.

## Working rules

- **Branches:** work on a `claude/<topic>` branch. Make small commits and stage files by name. Push only when the operator asks.
- **Large files:** anything over 1 MB goes to `~/Documents/mfdig/evidence/<run-id>/`, with `SHA256SUMS` there and a committed `SHA256SUMS.evidence` copy.
- **Finishing a handoff:** add the `**Completed on:**` line with the commits, or a `**Status:**` line if you stop early.
