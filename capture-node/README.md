# Capture Node

Lightweight Python agent software for the Raspberry Pi 3B+ capture nodes. Intended deployment is Docker on a headless Linux host.

## Design Philosophy

The capture node is intentionally thin. It does not run a web server or any user-facing interface. All serving, processing, and operator interaction is handled by the processing server.

The agent is responsible for:
- Receiving job instructions from the processing server
- Sending motion commands over USB serial to the dedicated motion controller
- Verifying motion completion and coordinating autofocus, illumination and mechanical settling
- Capturing tiles via `raspistill` / `rpicam-still`
- Staging a complete fiche capture locally before transfer
- Transferring the complete batch to the processing server on success
- Sending periodic heartbeat and status to the server

A fiche dataset is only transferred when the full capture completes without error. Partial captures remain in local staging and are never sent to the server.

## Hardware

- Raspberry Pi 3B+
- Raspberry Pi HQ Camera Module (IMX477) via CSI
- USB serial connection to machine motion controller
- HW1: BTT SKR Mini E3 V2.0, firmware TBD
- HW2: BTT SKR Pico V1.0, grblHAL pending qualification

## Motion Control

The standalone embedded controller is independent of the capture node OS. The capture agent uses a firmware-specific adapter, confirms command acceptance and subsequent idle state and expected reported position, then applies a qualified settling delay before capture. Controller position is open-loop, not independent physical feedback.

See [motion interface](agent/motion/README.md), [firmware decision](../docs/DN-MFDIG-11.md), and [qualification](../docs/CR-MFDIG-02.md).

## Deployment

Docker is the intended packaging strategy. Camera access and host OS compatibility remain to be qualified. See [DN-MFDIG-12](../docs/DN-MFDIG-12.md).
