# Microfiche Digitizer

A custom RepRap-derived system for automated microfiche digitization.

On December 3, 2026, the assembled HW1 saved its first two 4056 × 3040 PNGs from the CSI camera. The same Pi Docker image queried Marlin over USB. [Test log and original images](docs/TL-MFDIG-03.md#hw1-2026-12-03--first-stationary-captures)

On December 5, [TL-03 R2](docs/TL-MFDIG-03.md) recorded a BL-01 pass with focused fine text through the node session. [TL-04 R3](docs/TL-MFDIG-04.md) qualified the command socket for HW1 bench use with CS-11 waived by the operator.

## Components

- **motion controller** — Standalone embedded XYZ positioning controller communicating over USB serial. HW1 runs Marlin today. Its future firmware choice is open. HW2 uses grblHAL on the BTT SKR Pico, pending qualification.
- **capture-node** — Lightweight Python agent on Raspberry Pi 3B+ nodes, intended for Docker deployment. Handles motion orchestration, autofocus, tile capture, local staging, and batch transfer to the processing server.
- **processing-server** — FastAPI + SQLite server on the Dell Optiplex, intended for Docker deployment. Handles ingest, image processing, fiche database, and web dashboard.

## Architecture

Capture nodes run headless Linux without a local operator-facing web server. The motion controller executes positioning independently of the host OS. The processing server hosts the dashboard and handles image stitching and processing. Allen selected [local operator panels](docs/DN-MFDIG-17.md) on 2026-12-16. HW1.5 will reuse the original Select Mini V2 display with forked mpsm-display firmware. Each of two HW2 builds gets a BTT TFT35 with forked BTT firmware. The proposed Pi bridge runs outside the capture path. OctoPrint is out of scope; Moonraker and Mainsail are not part of the baseline.

See [DN-MFDIG-11](docs/DN-MFDIG-11.md) for firmware selection and [DN-MFDIG-12](docs/DN-MFDIG-12.md) for container deployment.

## Documentation

See [docs/README.md](docs/README.md) for the full document register.

## Hardware

| Role | Hardware |
|---|---|
| Capture Node (×2) | Raspberry Pi 3B+ |
| HW1 Motion Controller | BTT SKR Mini E3 V2.0 running Marlin 2.1.2.1 |
| HW2 Motion Controller | BTT SKR Pico V1.0; grblHAL pending qualification |
| Processing Server | Dell Optiplex MFF, i5 9th gen, 16 GB DDR4 |
| Camera | Raspberry Pi HQ Camera Module (IMX477, 12.3 MP) |
