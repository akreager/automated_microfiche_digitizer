# DN-MFDIG-02 — Hardware 1 capture-node Docker image

**Status** — HW1 build target selected. On-device acceptance is pending.

## Hardware and baseline

Hardware 1 is the existing modified printer with a BIGTREETECH SKR Mini E3 V2.0. The owner plans to replace its Pi 5 with a Raspberry Pi 3B+. The HQ camera (IMX477) connects directly to the Pi over CSI, and the controller connects over USB. The SKR Pico belongs to Hardware 2.

The earlier 3B+ camera result predates testing on the assembled HW1. Its first saved tile is still an open milestone. [Camera compatibility report](CR-MFDIG-01.md#43-raspberry-pi-3b--raspistill-csi-path) · [Capture-node bring-up](../capture-node/README.md)

## First image

Build a headless image with two commands that can be tested independently. A single operator at the Pi or over SSH should be able to send one G-code command and read its reply, then take one still at the current stage position. Stitching and the operator dashboard belong on the Dell processing server.

| Interface | Proposed implementation | Evidence needed |
|---|---|---|
| Motion controller | Use Python and pyserial. The supplied Marlin configuration for the SKR Mini E3 V2.0 selects native USB (`SERIAL_PORT -1`) at `250000` baud. UART 2 is a separate enabled interface. | Send `M115` and compare the returned identity with the configured machine name, `Microfiche Digitizer`. The supplied source enables extended capabilities, so read through all capability lines to the final `ok`. |
| CSI camera | Package the Raspberry Pi camera tools and libcamera components for the target release. Use headless `rpicam-still` on Bookworm or newer. The Pi supplies the kernel drivers. | On the Pi, identify the IMX477 and take a native still. Use the detected camera and media devices and their permissions to configure the container. |
| Local storage | Bind a writable Pi directory to the container for camera output. Use the same image across nodes by supplying host paths at runtime. | Read the saved tile from the Pi after the container exits. |

Target the new SD card with Raspberry Pi OS Lite (64-bit, Trixie) on the 3B+ and a `linux/arm64` container. The Pi needs Docker Engine for the on-device test. The source settings above come from the owner's Marlin checkout at `9443de2f47`. The firmware actually flashed on the board will identify itself during the hardware test. [Bring-up instructions](../capture-node/README.md) · [Raspberry Pi OS images](https://www.raspberrypi.com/software/operating-systems/) · [Camera software](https://www.raspberrypi.com/documentation/accessories/camera-software.html)

## First hardware test

1. On HW1, record the Pi model, OS and architecture, the controller's serial device, and the detected camera. Save a native still as a reference before testing device access from Docker.
2. With the stage stationary, send a firmware identification query from the container. For Marlin, send `M115` and record the firmware identity and acknowledgement. A successful serial open alone is insufficient. [Marlin firmware information](https://marlinfw.org/docs/gcode/M115.html)
3. Capture one 4056 × 3040 PNG over CSI from inside the container. After it exits, open the file from the Pi's staging directory and verify its format, dimensions, and visible image against the native reference.

This milestone exercises both hardware interfaces with the stage at rest. A later movement test will need the machine's homing setup, available travel, and clearance around the camera.
