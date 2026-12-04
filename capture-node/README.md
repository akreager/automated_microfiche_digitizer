# Capture Node

Lightweight Python agent software for the Raspberry Pi 3B+ capture nodes. Intended deployment is Docker on a headless Linux host.

## Hardware 1 bring-up

The first image provides a command to send one line of Marlin G-code over USB and a command to take one full-resolution HQ camera still over CSI. Each command runs once and exits.

Both commands worked on the assembled HW1 on December 3, 2026. Marlin answered the identification query, and two 4056 × 3040 PNGs were recovered from the Pi. BL-01 still needs a focused, readable fiche tile. [Bench run and original PNGs](../docs/TL-MFDIG-03.md#hw1-2026-12-03--first-stationary-captures)

### Prepare the Pi

Use Raspberry Pi Imager to write **Raspberry Pi OS Lite (64-bit, Trixie)** to the new card for the 3B+. Set a hostname, user, and SSH access in Imager if you plan to run the test remotely. With the Pi powered down, fit the HQ camera ribbon. Connect the SKR Mini E3 V2.0 over USB. Install Docker Engine on the Pi using the Debian arm64 instructions. [Raspberry Pi OS images](https://www.raspberrypi.com/software/operating-systems/) · [Docker Engine installation](https://docs.docker.com/engine/install/debian/)

Before checking USB serial, run this command on the HW1 Pi host to turn on the motion controller. It drives BCM GPIO22 low to activate the mainboard power relay.

```sh
sudo pinctrl set 22 op dl
```

Check the host devices before running the container. Expect `arm64` and an `imx477` entry. Save a reference still with the stage at rest and the backlight on. If the camera tool is missing, install `rpicam-apps-lite` from Raspberry Pi OS. [Raspberry Pi camera software](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

```sh
dpkg --print-architecture
ls -l /dev/serial/by-id/
rpicam-still --list-cameras
rpicam-still --nopreview --width 4056 --height 3040 --encoding png --output hw1-native.png
```

### Build and transfer the image

To load the image used for the first HW1 captures, download `mfdig-hw1.tar`, `run-hw1.sh` and `SHA256SUMS` into one directory on the Pi. In that directory run `sha256sum -c SHA256SUMS`, then `chmod +x run-hw1.sh` and `sudo docker load -i mfdig-hw1.tar`. [HW1 bring-up prerelease](https://github.com/akreager/automated_microfiche_digitizer/releases/tag/hw1-bringup-2026-12-03)

On the amd64 workstation, create a dedicated Buildx builder once. The official BuildKit container includes QEMU so it can execute the Pi's ARM64 programs during the build. Use `sudo` for both Docker commands if your workstation requires it. [Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/#qemu)

```sh
docker buildx create --name mfdig-arm64 --driver docker-container --bootstrap
```

From the project root, select that builder explicitly each time you build. When the export finishes, copy the archive and launcher to the Pi, substituting your Pi's SSH destination for `user@hw1.local`.

```sh
docker buildx build --builder mfdig-arm64 --platform linux/arm64 -t mfdig-capture:hw1 \
  --output type=docker,dest=mfdig-hw1.tar capture-node
scp mfdig-hw1.tar capture-node/run-hw1.sh user@hw1.local:
```

On the Pi, load the image with `docker load -i ~/mfdig-hw1.tar`. A native build is also possible if the workstation builder lacks ARM64 support. Copy the current `capture-node` directory to the Pi and run `docker build -t mfdig-capture:hw1 ~/capture-node`. The launcher for a native build is `~/capture-node/run-hw1.sh`.

### Check both interfaces

Run these commands from a Pi account that can use Docker. HW1 identified its controller with the LeafLabs USB name below. Check the name on the current host and choose a fresh capture filename for each run. Keep the axes stationary for this first check.

```sh
export MARLIN_DEVICE=/dev/serial/by-id/usb-LeafLabs_Maple-if00
./run-hw1.sh gcode M115
./run-hw1.sh capture first.png
file captures/first.png
```

The serial reply should contain `FIRMWARE_NAME:Marlin`, the configured `MACHINE_TYPE:Microfiche Digitizer`, and a final `ok` after the capability lines. The default baud rate is **250000**. The launcher recognizes a single USB ID containing “Marlin”. For any other name or ambiguous result, set `MARLIN_DEVICE` to the confirmed controller path on the Pi.

Open `captures/first.png` and compare it with `hw1-native.png`. The container capture should show the illuminated target and measure **4056 × 3040** pixels. To use another staging directory, set `CAPTURE_DIR` on the Pi before running the launcher.

### Set the HW1 backlight

With the motion controller powered on, run this command on the Pi from the directory containing `run-hw1.sh` to reproduce the operator's backlight setting.

```sh
sudo env MARLIN_DEVICE=/dev/serial/by-id/usb-LeafLabs_Maple-if00 ./run-hw1.sh gcode 'M355 S1 P10'
```

`S1` switches the light on. Marlin takes brightness on a 0–255 scale, so `P10` requests about 3.9% of the command range. For a nominal 10% setting, use `P26`. [Marlin case light control](https://marlinfw.org/docs/gcode/M355.html)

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
- HW1: BTT SKR Mini E3 V2.0 running Marlin 2.1.2.1. Future firmware selection is open.
- HW2: BTT SKR Pico V1.0, grblHAL pending qualification

## Motion Control

The standalone embedded controller is independent of the capture node OS. The capture agent uses a firmware-specific adapter, confirms command acceptance and subsequent idle state and expected reported position, then applies a qualified settling delay before capture. Controller position is open-loop, not independent physical feedback.

See [motion interface](agent/motion/README.md), [firmware decision](../docs/DN-MFDIG-11.md), and [qualification](../docs/CR-MFDIG-02.md).

## Deployment

The HW1 one-shot image runs on the Pi 3B+ for USB identification and CSI still capture. Automated motion, focus, and complete-batch operation still require qualification. [Deployment architecture](../docs/DN-MFDIG-12.md)
