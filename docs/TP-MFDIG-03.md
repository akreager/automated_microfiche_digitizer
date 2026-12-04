# TP-MFDIG-03 — Assembled capture and backlight comparison

**Status:** Draft, 2026-11-30  
**Paired log:** [TL-MFDIG-03](TL-MFDIG-03.md)  
**Design rationale:** [DN-MFDIG-15](DN-MFDIG-15.md)

| ID | Procedure | Completion evidence |
|---|---|---|
| BL-01 | On assembled HW1, install the intended Pi 3B+ and capture a stationary fine-text tile through the microscope lens using standalone CSI capture. Include clear base and a dense region. | Open the saved image and confirm full resolution (4056 × 3040) and actual encoding. Retain image, OS, command, exposure, gain and Z. Log failures before changing the setup. |
| BL-02 | Photograph the HW1 light box and holder. Measure illuminated area, LED pitch, optical stack, gaps and field of view at the fiche plane. Verify reachable tile centers. The 148 mm axis is along HW1 Y per [DN-MFDIG-14](DN-MFDIG-14.md). | Record dimensions in mm, brightness setting, orientation, usable XY limits and photos. |
| BL-03 | Capture the center and four corners with clear film base or an empty holder. Use the same reference material throughout. Sample the same central sensor patch at each position. | Save all five tiles and settings. Mark clipping or underexposure and repeat the comparable set if necessary. |
| BL-04 | Test the intact stock white pad, then continuous green at the original inlet, green at opposite inlets, and the preferred green arrangement with a removable diffuser. Hold the fiche plane fixed. Add red and blue if the sample warrants it. | Record geometry, layer spacing, channel drive, measured current and source configuration for each run. Keep stock results even if the retrofit cannot proceed. |
| BL-05 | Map finalists on seven positions along the fiche length and five across its width. Space centers evenly over the common reachable footprint. Lock exposure, gain, focus and image processing for each map. For intensity comparisons between setups use common settings and an unclipped signal. Repeat the center at the end. | Store XY, central-patch median, run median, minimum/median, center drift and a common-scale heat map. Inspect full tiles for dots, bands and gradients. If pitch aligns with the grid, repeat a short traverse at finer spacing. |
| BL-06 | At fixed gain refocus each source and vary exposure to match the same clear-base level. Image the same fine text and dense patch, including both polarities if available. | Record exposure, clear/dense intensities, dense-patch noise and comparable edge crops. Flag clipped or mismatched runs. |
| BL-07 | Capture identical small overlapping mosaics using normal autofocus and fixed overlap. Compare unprocessed overlaps first, then apply the same processing recipe to baseline and finalists. Repeat the leader after a scan-length warm-up. | Record capture time, readability, overlap mismatch and visible seams. If testing flat-field correction, retain reference frames and an independent check per DN-MFDIG-15. |

If screening leaves competing direct-lit designs, expand to three arrays × three diffusers × two LED-to-diffuser distances. Fix the diffuser-to-fiche gap, vary run order within each array block and reinstall one configuration to check repeatability.

## Disposition

Before comparing finalists, record the smallest text feature the operator needs to read and the acceptable capture time. Accept a candidate for the tested sample and footprint when it resolves that feature, stays within the time budget and produces a mosaic free of objectionable seams, banding and clipping in the evaluated regions. Record exceptions and differing results by film polarity. Retain stock white when the retrofit shows no repeatable benefit. If coverage, comparison settings or repeatability are inadequate, record an inconclusive result and the required rerun.
