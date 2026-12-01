# AGENTS.md

## Start here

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
  operator UI.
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
