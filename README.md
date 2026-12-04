# Microfiche Digitizer

A custom RepRap-derived system for automated microfiche digitization.

## Components

- **motion controller** — Standalone embedded XYZ positioning controller communicating over USB serial. HW2 uses grblHAL on the BTT SKR Pico, pending qualification; HW1 firmware remains TBD.
- **capture-node** — Lightweight Python agent on Raspberry Pi 3B+ nodes, intended for Docker deployment. Handles motion orchestration, autofocus, tile capture, local staging, and batch transfer to the processing server.
- **processing-server** — FastAPI + SQLite server on the Dell Optiplex, intended for Docker deployment. Handles ingest, image processing, fiche database, and web dashboard.

## Architecture

Capture nodes run headless Linux without a local operator-facing web server. The motion controller executes positioning independently of the host OS. All operator interaction and final image stitching and processing are centralized on the processing server. OctoPrint is out of scope; Moonraker and Mainsail are not part of the baseline.

See [DN-MFDIG-11](docs/DN-MFDIG-11.md) for firmware selection and [DN-MFDIG-12](docs/DN-MFDIG-12.md) for container deployment.

## Documentation

See [docs/README.md](docs/README.md) for the full document register.

## Hardware

| Role | Hardware |
|---|---|
| Capture Node (×2) | Raspberry Pi 3B+ |
| HW1 Motion Controller | BTT SKR Mini E3 V2.0; firmware TBD |
| HW2 Motion Controller | BTT SKR Pico V1.0; grblHAL pending qualification |
| Processing Server | Dell Optiplex MFF, i5 9th gen, 16 GB DDR4 |
| Camera | Raspberry Pi HQ Camera Module (IMX477, 12.3 MP) |
