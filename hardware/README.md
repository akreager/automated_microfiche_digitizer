# Hardware

![Screenshot of digitizer CAD design](/assets/images/Screenshot_20260320_141326.jpg)

3D design for the digitizer is on [OnShape](https://cad.onshape.com/documents/81d622952238ae4e182d7fb3/v/b277a25c4b8e3aba858e7a2a?showReturnToWorkspaceLink=true).

Covers digitizer motion system configuration, camera mount, fiche holder, and backlight.

## Hardware Revisions

| | HW1 | HW2 |
|---|---|---|
| Mechanical design | Modified Monoprice Select Mini | Purpose-built RepRap-derived digitizer |
| Motion controller | BTT SKR Mini E3 V2.0 | BTT SKR Pico V1.0 (RP2040, TMC2209) |
| Capture node | Pi 5 to be replaced by Pi 3B+ | Pi 3B+ |
| Camera | IMX477 | IMX477 |
| Firmware | Marlin as built, forward selection open | grblHAL, pending qualification |
| Motion power | Existing arrangement; unchanged | 45 W USB-PD candidate, 20 V preferred / 15 V alternative; pending qualification |

See [firmware selection](../docs/DN-MFDIG-11.md), [compatibility report](../docs/CR-MFDIG-02.md), and [firmware management](firmware/README.md).

## HW2 power

See [USB-PD power architecture](../docs/DN-MFDIG-13.md) and [power qualification plan](../docs/TP-MFDIG-02.md). The charger contract and final voltage are not confirmed. Initially power the Pi separately and regulate illumination according to its hardware requirements.

## Optical bring-up

HW1 has yet to capture a fiche image as an assembled machine. Measure its existing light box before modifying it. HW2 is in design. Compare the intact white tracing pad with RGB edge lighting before selecting a permanent backlight. See the [backlight design note](../docs/DN-MFDIG-15.md) and [bench procedure](../docs/TP-MFDIG-03.md).
