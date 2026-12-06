# TL-MFDIG-03 — Assembled capture and backlight test log

**Status:** In progress. HW1 saved two stationary full-resolution stills on 2026-12-03. BL-01 awaits a focused fiche tile.

**Paired plan:** [TP-MFDIG-03](TP-MFDIG-03.md)

## HW1-2026-12-03 — First stationary captures

Allen tested the assembled HW1 with the Raspberry Pi 3B+, a fresh Raspberry Pi OS Lite installation, the CSI-connected HQ camera and the SKR Mini E3 V2.0. On the Pi, both the transferred image archive and launcher passed the supplied checksum check. Docker loaded `mfdig-capture:hw1` and its `gcode` and `capture` commands were available.

| Check | Observation |
|---|---|
| Stationary USB query | `/dev/serial/by-id/usb-LeafLabs_Maple-if00` resolved to `/dev/ttyACM0`. `M115` returned Marlin 2.1.2.1, build `Dec 16 2023 22:16:45`, machine `Microfiche Digitizer`, and a final `ok`. The firmware advertised case-light switching and brightness control. |
| CSI acquisition | libcamera `v0.8.0+rpt20261104` registered the IMX477 on the VC4 pipeline using Unicam `/dev/media0` and ISP `/dev/media1`. It configured 2028 × 1520 first, then selected the 4056 × 3040 still stream with 12-bit Bayer sensor input. The log ends with `Still capture image received` and `first_01.png`. |
| Saved files | Both original PNGs decode as 4056 × 3040, 8-bit RGB. [first.png](../assets/images/HW1-2026-12-03/first.png) is very dark. [first_01.png](../assets/images/HW1-2026-12-03/first_01.png) is brighter and visibly out of focus. Neither shows readable text. |

On 2026-12-04 Allen confirmed using `M355 S1 P10` for the HW1 backlight. This switches the light on at 10 out of 255 (about 3.9% of Marlin's brightness range). The run record does not identify the setting for either individual frame. [Exact Pi command](../capture-node/README.md#set-the-hw1-backlight)

The [capture command](../capture-node/agent/hw1.py) invokes `rpicam-still --nopreview --timeout 2000 --encoding png --width 4056 --height 3040` with a temporary output path. The operator transcript contains the output filename but omits the capture shell invocation, host OS release, exposure, gain, Z position and fiche ID. [Console excerpts](../assets/images/HW1-2026-12-03/bringup.log) · [Original file checksums](../assets/images/HW1-2026-12-03/SHA256SUMS)

**BL-01 is partial.** The stationary capture and file checks passed. Allen reported no way to drive Z for focusing during this run. The next run needs operator-controlled Z and a focused fine-text tile that includes clear base and a dense region. Record the actual OS release, command, exposure, gain and Z with that tile. BL-02 through BL-07 were not run. No axis movement, settling or backlight comparison was tested.

## Reusable run block

Copy this block for each configuration. Keep photos, images and measurement tables together under a stable run ID. Record missing observations explicitly.

| Field | Entry |
|---|---|
| Run ID, date, operator and build | |
| Camera, lens, OS, command, encoding and decoded dimensions | |
| Fiche ID, polarity, orientation and clear reference material | |
| Focus Z, measured FOV, XY limits and overlap | |
| Source and white variant, LED pitch and layout, lit patch and channel values, diffuser stack and gaps | |
| Supply voltage, channel currents, drive mode, warm-up time, TH0 and blower level | |
| Exposure, gain, color/processing settings and sensor patch bounds | |
| Required text feature and time budget | |
| Image, calibration and measurement locations | |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| BL-01 First assembled tile | Not run | |
| BL-02 As-built geometry | Not run | |
| BL-03 HW1 five-point baseline | Not run | |
| BL-04 Through-lit source screening | Not run | |
| BL-05 Uniformity map and drift | Not run | |
| BL-06 Text and dense-region comparison | Not run | |
| BL-07 Mosaic and warm repeat | Not run | |

### Clear-field samples

| Run ID | Sequence | X (mm) | Y (mm) | Tile file | Patch median (code values) | Clipped pixels | Notes |
|---|---:|---:|---:|---|---:|---:|---|
| | | | | | | | |

Map summary: median of patch medians ___, minimum/median ___, center drift (end/start − 1) ___, heat map ___.

### Matched-exposure and mosaic results

| Source/run | Exposure (ms) | Clear/dense medians | Dense patch SD | Text crop | Overlap mismatch before/after processing¹ | Mosaic time (s) | Seams or bands |
|---|---:|---|---:|---|---|---:|---|
| | | | | | | | |

¹ Use the same registered overlap region in both runs. Record the metric, units and processing stage, including flat-field or blending settings.

**Disposition:** Pending. Record selected setup or rerun, supporting files, observed tradeoffs and the warm-repeat result.
