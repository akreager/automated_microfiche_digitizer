# TL-MFDIG-03 — Assembled capture and backlight test log

**Status:** Not started  
**Paired plan:** [TP-MFDIG-03](TP-MFDIG-03.md)

Copy the run block for each configuration. Keep photos, images and measurement tables together under a stable run ID. Record missing observations explicitly.

## Run block

| Field | Entry |
|---|---|
| Run ID, date, operator and build | |
| Camera, lens, OS, command, encoding and decoded dimensions | |
| Fiche ID, polarity, orientation and clear reference material | |
| Focus Z, measured FOV, XY limits and overlap | |
| Source, injection edges, LED pitch, diffuser stack and gaps | |
| Supply voltage, channel currents, drive mode and warm-up time | |
| Exposure, gain, color/processing settings and sensor patch bounds | |
| Required text feature and time budget | |
| Image, calibration and measurement locations | |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| BL-01 First assembled tile | Not run | |
| BL-02 As-built geometry | Not run | |
| BL-03 HW1 five-point baseline | Not run | |
| BL-04 Candidate screening | Not run | |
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
