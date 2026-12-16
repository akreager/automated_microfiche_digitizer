# DN-MFDIG-02 — Hardware 1 capture-node Docker image

**Status** — On December 3, 2026, the HW1 container received a Marlin identification reply over USB and saved full-resolution PNGs over CSI. BL-01 remains open for focus. [Bench run and original stills](TL-MFDIG-03.md#hw1-2026-12-03--first-stationary-captures)

## Hardware and baseline

The assembled Hardware 1 uses the Raspberry Pi 3B+, BIGTREETECH SKR Mini E3 V2.0 and HQ camera (IMX477). The camera connects directly to the Pi over CSI, and the controller connects over USB. The SKR Pico belongs to Hardware 2. [Camera compatibility report](CR-MFDIG-01.md) · [Capture-node bring-up](../capture-node/README.md)

**As-built clarification, 2026-12-16.** Allen confirmed that he disconnected VBUS in the Pi–SKR cable during the original build. The USB data pair and ground remain connected. The [HW1 wiring record](../hardware/README.md#hw1-controller-power-and-usb) describes the relay and cable replacement check. The December 3 observations below are unchanged.

## First image

The headless image has two independent commands. An operator at the Pi or over SSH can send one G-code command and read its reply, or take one still at the current stage position. Stitching and the operator dashboard belong on the Dell processing server.

| Interface | Implementation | December 3 observation |
|---|---|---|
| Motion controller | Python and pyserial over native USB. The supplied Marlin configuration selects `SERIAL_PORT -1` at `250000` baud. UART 2 is a separate enabled interface. | `M115` identified Marlin 2.1.2.1 and the configured machine name, `Microfiche Digitizer`, then returned `ok`. |
| CSI camera | Headless `rpicam-still` uses libcamera in the container and the Pi's kernel drivers. | The VC4 pipeline detected the IMX477 and received a 4056 × 3040 still. |
| Local storage | The launcher mounts a writable Pi directory at `/captures`. | Both original files opened and decoded as 4056 × 3040 RGB PNGs. |

The build target is Raspberry Pi OS Lite (64-bit, Trixie) with a `linux/arm64` container. The Pi ran the image on a fresh Lite installation. The exact host release and kernel were not recorded. The firmware settings come from the owner's Marlin checkout at `9443de2f47`. [Bring-up instructions](../capture-node/README.md) · [As-built Marlin configuration](DN-MFDIG-14.md)

The transferred archive was tagged `mfdig-capture:hw1`. Its SHA-256 was `2f81db19badb15c20a011e1b40b640c5ed60032c355b7b2755c5644e779d1763`. Both the archive and launcher passed their checksum checks on the Pi. [Terminal evidence](../assets/images/HW1-2026-12-03/bringup.log)

## Next run

Establish operator-controlled Z travel with known direction, limits and lens clearance. Record Z, exposure, gain and the capture command alongside a focused fiche tile containing readable fine text, clear base and a dense region. A native-host reference image for comparison with Docker output is also outstanding. [BL-01 procedure](TP-MFDIG-03.md)

The same image now has a proposed `serve` mode: a TCP command socket for relay, homing, Z jogging, the backlight and settled ROI stills, built to give BL-01 its operator-controlled Z. It has been tested offline only. [Command socket](../capture-node/agent/server/README.md) · [Bench plan](TP-MFDIG-04.md)
