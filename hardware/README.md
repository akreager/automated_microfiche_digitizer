# Hardware

Hardware 1 on [onshape](https://cad.onshape.com/documents/81d622952238ae4e182d7fb3/v/b277a25c4b8e3aba858e7a2a?showReturnToWorkspaceLink=true):

![HW1 CAD Screenshot](/assets/images/Screenshot_20260320_141326.jpg)

Hardware 2 WIP on [onshape](https://cad.onshape.com/documents/30129febe6c678c4e2c93dbc/v/b531586e979f3c24829fead7/e/2854d28cd8c51c11cb35e76a?showReturnToWorkspaceLink=true):

![HW2 CAD Screenshot](/assets/images/Screenshot_20261130_163546.png)

Covers digitizer motion system configuration, camera mount, fiche holder, and backlight.

## Hardware Revisions

| | HW1 | HW2 |
|---|---|---|
| Mechanical design | Modified Monoprice Select Mini | Purpose-built RepRap-derived digitizer |
| Motion controller | BTT SKR Mini E3 V2.0 | BTT SKR Pico V1.0 (RP2040, TMC2209) |
| Capture node | Pi 3B+ | Pi 3B+ |
| Camera | IMX477 | IMX477 |
| Firmware | Marlin as built, forward selection open | grblHAL, pending qualification |
| Motion power | Select Mini 12 V DC brick. Run `sudo pinctrl set 22 op dl` on the Pi to turn on the mainboard via its active-low relay on BCM GPIO22. | 45 W USB-PD candidate, 20 V preferred / 15 V alternative; pending qualification |

## Operator panels

Allen allocated the displays on 2026-12-16. See [DN-MFDIG-17](../docs/DN-MFDIG-17.md) and the [panel firmware record](firmware/README.md#operator-panel-firmware).

| Machine | Display |
|---|---|
| HW1 as built | BTT TFT35 attached to the SKR Mini. Keep the current setup until rebuild. |
| HW1.5 rebuild | Reuse the original Select Mini V2 display and encoder. Identify its PCB revision and verify its connector before wiring. Remove the BTT from Marlin. |
| HW2 pair | Reserve both BTT TFT35s, one per machine, including the panel freed by the HW1.5 rebuild. |

## HW1 controller power and USB

Allen confirmed on 2026-12-16 that the physical machine is still HW1. Checked HW1.5 items refer to the 3D design only.

During the original build Allen disconnected **VBUS (USB +5 V)** in the cable between the Pi and the SKR Mini E3 V2.0. USB data and ground remain connected. The Pi stays powered when the GPIO22 relay opens the SKR's 12 V feed. An ordinary USB cable could feed the SKR from the Pi and defeat this cutoff.

Label and retain this cable. Check any replacement for an open VBUS conductor with both ends unplugged. Repeat [CS-03](../docs/TP-MFDIG-04.md) after changing the cable or controller power wiring.

See [firmware selection](../docs/DN-MFDIG-11.md), [compatibility report](../docs/CR-MFDIG-02.md), and [firmware management](firmware/README.md).

## HW2 power

See [USB-PD power architecture](../docs/DN-MFDIG-13.md) and [power qualification plan](../docs/TP-MFDIG-02.md). The charger contract and final voltage are not confirmed. Initially power the Pi separately and regulate illumination according to its hardware requirements.

## Optical bring-up

On December 3, 2026, the assembled HW1 saved two full-resolution stationary stills. See the [test log and original PNGs](../docs/TL-MFDIG-03.md).

On December 5, [TL-03 R2](../docs/TL-MFDIG-03.md) recorded a BL-01 pass with focused fine text through the node session. [TL-04 R3](../docs/TL-MFDIG-04.md) qualified the command socket for HW1 bench use with CS-11 waived by the operator.

Measure the existing HW1 light box before modifying it. Both scanners use a through-lit light box with a supervised blower; the edge-lit tracing pad was dropped on 2026-12-05. The final comparison is an SK6812 RGBW array lighting a local patch against a constant-current full panel. See the [backlight design note](../docs/DN-MFDIG-15.md) and [bench procedure](../docs/TP-MFDIG-03.md).
