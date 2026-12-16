# AGENTS.md

## Start here

- If the operator gave you a role, read its brief in `.AGENTS/roles/` first.
- Read `README.md`, `docs/README.md`, and the README for the component you are
  changing. Use the documentation register to find the active design note,
  compatibility report, and qualification plan for the task.
- Preserve historical design notes as records of earlier decisions. Use active
  notes for the current design and test logs for measured results. Keep proposed,
  as-built, and qualified configurations distinct.

## Architecture

- `capture-node/` is the lightweight Python agent for the headless Raspberry Pi
  3B+ and CSI-connected IMX477 camera. It coordinates motion, autofocus,
  illumination, settling, full-resolution still capture, and local staging.
  Keep the capture path free of live preview, camera-streamer, and a local
  operator UI. The planned HW1.5 Select Mini V2 and HW2 BTT TFT35 panels
  have separate firmware forks. Keep their proposed Pi bridge outside the
  agent and use the command socket (see `docs/DN-MFDIG-17.md`).
- The embedded controller owns real-time XYZ motion, homing, limits, and machine
  state. Keep firmware-specific commands and parsing inside
  `capture-node/agent/motion/`. Keep board settings and machine calibration
  separate from scan orchestration.
- `processing-server/` owns the operator dashboard, jobs, ingest, SQLite
  database, and image processing on the Dell Optiplex. Communicate with capture
  nodes through the job, status, and dataset interfaces. Keep direct motor
  control on the capture node and embedded controller.
- Docker is the intended deployment for both hosts. Persist configuration,
  staged captures, databases, and outputs outside disposable containers.
  Qualify camera and USB serial access on the target host before treating a
  deployment as supported. OctoPrint, Moonraker, and Mainsail are outside the
  current baseline.

## Hardware and capture

- HW1 uses the BTT SKR Mini E3 V2.0. Its as-built Marlin configuration is
  documented in `docs/DN-MFDIG-14.md`. The forward firmware choice remains open.
- HW2 uses the BTT SKR Pico V1.0. grblHAL is selected pending qualification.
  Check `docs/DN-MFDIG-11.md` before changing the motion interface and
  `hardware/firmware/README.md` before adding firmware artifacts or settings.
- Make units and coordinate frames explicit. Bound scan and autofocus travel.
  Before exposing a tile, require fresh post-command idle status and the
  expected reported position, then apply the qualified settling delay. A serial
  `ok` means command acceptance. Reported position is open-loop.
- On an alarm, reset, disconnect, timeout, or uncertain position, inhibit
  capture and mark the batch incomplete. Follow the defined recovery procedure.
  In particular, avoid automatic unlock, resume, or rehome after a fault.
- Stage each fiche as a complete batch before transfer. Keep partial batches
  local and retain completed batches until transfer is acknowledged. Preserve
  the job and dataset contracts when changing capture, transfer, or ingest.
- Treat backlight designs and power options as candidates until measured.
  Use `docs/DN-MFDIG-13.md` for HW2 power and `docs/DN-MFDIG-15.md` for
  illumination and the assembled capture comparison.

## Changes and verification

- Keep changes scoped to the task. Update affected producers, consumers, and
  documentation together when changing a job, dataset, or configuration contract.
- Run the affected component's documented checks when available. Use mocks or
  fixtures for offline work. Use the matching test plan for bench verification,
  and report which checks ran and which still need hardware.
- Prefer Markdown for project documentation. Use CSV, spreadsheets, diagrams, or
  other formats where they better fit the work. Follow `TT-MFDIG-NN` naming,
  pair each test plan with a same-numbered test log, and update `docs/README.md`
  when adding a registered document.

## Commits

- Commit small and often: one logical change per commit, with the tests
  passing at each one. Commit before switching tasks, before a bench run and
  before writing a handoff. A failing regression test may go in its own
  commit just before its fix.
- Stage files by name. Do not sweep the tree with `git add -A` or
  `git add .`; drafts and transfer files may be in it.
- Push or open a pull request only when the operator asks.

## Files outside the repository

The repository lives at `~/Documents/mfdig/repo` on the operator's
workstation. Its sibling folders hold what git should not:

| Folder | Contents |
|---|---|
| `~/Documents/mfdig/handoffs/` | Handoff notes between agents and the operator. |
| `~/Documents/mfdig/evidence/<run-id>/` | Large test evidence: full tiles, raw frames, image stacks, `.npz` arrays. `<run-id>` matches the run's folder under `assets/images/`, for example `HW1-2026-12-05-TL04-R3`. |
| `~/Documents/mfdig/captures/` | Scan datasets under the job and dataset contract (DN-MFDIG-16), once scans run. Not for test evidence. |
| `~/Documents/mfdig/docker_builds/` | Image tarballs for transfer to the Pi. |

- Keep every file over 1 MB out of git. Commit logs, CSVs, configs, scripts,
  checksums and reference crops up to 1 MB in `assets/images/<run-id>/`.
- Write a `SHA256SUMS` in each evidence folder and commit a copy of it as
  `assets/images/<run-id>/SHA256SUMS.evidence`. Test logs cite a large file
  by its path under `~/Documents/mfdig/evidence/` and its SHA-256.
- Leave files already in git history where they are.

## Handoffs

- Write handoffs to `~/Documents/mfdig/handoffs/`, never into the repository.
- When every task in a handoff is done, add a line under its title:
  `**Completed on:** <UTC date and time>, <commits>`, with a short note of
  anything left open.
- If you stop with tasks left, for example a bench run that needs the
  operator, add a `**Status:**` line there instead: what is done, with
  commits, and what remains. Replace it with `**Completed on:**` when the
  rest is done.
