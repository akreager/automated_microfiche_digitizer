# TP-MFDIG-06 — Optical stack calibration

**Status:** Draft, 2026-12-07 (architect).  
**Paired log:** [TL-MFDIG-06](TL-MFDIG-06.md)  
**Design:** [DN-MFDIG-16](DN-MFDIG-16.md) §7.5 (calibration snapshot)

## Objective

Calibrate the optical stack against a reference scale, so that tiles can be corrected and stitched from measured values:

- image scale in µm per pixel, in X and Y;
- lateral chromatic aberration: red and blue magnification relative to green;
- distortion across the field;
- the map from machine X and Y to the image, as an independent check of DN-16 §7.5's mosaic-derived values;
- sharpness across the field, centre against corners, so different lenses, apertures and lights can be compared on equal terms.

The result is a **stack profile**: one JSON record per stack, which the processing server applies and which `dataset.json` names in its calibration snapshot.

## When to run it

Run the whole plan as a new run in TL-MFDIG-06 whenever any part of the stack changes:

- the lens, its zoom setting, or any element added or removed (aperture disc, auxiliary lens);
- the camera, or the lens holder or mount;
- the illumination spectrum: white, green-only, gel, or a different LED;
- the focus height, if it moves by more than the focus window (DN-16 §7.5, Z 38.6–39.9 mm on HW1).

A profile is valid only for the stack recorded in its run block.

## Reference

The TOSUKKI cross micrometer slide (bought 2025-09-09): two crossed 30 mm scales with 0.1 mm divisions and a longer line every 1 mm, on glass. Its accuracy isn't stated. Treat it as the reference, and note that a scale error would show up as a common scale factor in every profile.

## Preparation

1. **Record the stack** in the run block. Fields:
   - lens make and model, zoom setting (mark the barrel and photograph it), aperture or disc;
   - any added element;
   - camera and mount;
   - illumination, with level and any filter;
   - exposure and gain;
   - `node.yaml` hash and image commit.
2. **Clean** the slide and the fiche glass. Use a clean area of the slide; dust gives false edges.
3. **Clearance.** The slide is thicker than a fiche, so its surface sits higher. Before any motion, find the focus Z by hand and check it stays below the Z dust-plane limit of the stack in use (40.3 mm on HW1 with the zoom lens). If it doesn't, stop: the slide needs a lower holder.
4. **Warm up** to the setpoint (DN-16 §9.3) before any capture, as for a scan.
5. **Exposure:** set the exposure so the clear glass sits near the level a clear fiche strip reaches (about 1750 DN at P128 on HW1) and nothing clips. With a gel or other filter, a whole number of PWM periods (DN-16 §9.6).
6. **Focus** on the scale at the image centre with a fine sweep (`focus.step`), and use that Z for every capture in the run unless a test says otherwise.

Captures are raw `still.full` tiles with sidecars, as in a scan.

## Procedure

| ID | Procedure | Pass criterion and evidence |
|---|---|---|
| OC-01 | **Scale through the centre.** Place the horizontal scale through the image centre, the full width of the frame, and capture. Rotate the slide 90° so the vertical scale does the same, and capture. Repeat both after removing and replacing the slide. | Tick positions found to sub-pixel accuracy in each colour channel. Pixel scale in µm/px for X and Y from the green channel: the two placements agree within 0.2 %. Compare with DN-16 §7.5 (X 1.804, Y 1.842 µm/px on HW1). |
| OC-02 | **Diagonals.** Rotate the slide about 45° so a scale runs corner to corner, and capture. Repeat at about −45°. | Ticks reach within 5 % of the frame diagonal of each corner. |
| OC-03 | **Lateral chromatic aberration.** From OC-01 and OC-02: for every tick, the red and blue edge positions relative to green, against radius from the optical centre. Fit each colour's radial shift as a + b·r + c·r³, with the centre fitted too. | The fit's residual is under 0.15 px RMS per colour. Record the shift at the corner radius before correction. After applying the fit, the red and blue misregistration everywhere is under 0.3 px. Repeatability: the replaced-slide captures give coefficients that predict the corner shift within 0.2 px. |
| OC-04 | **Distortion.** From OC-01 and OC-02, in the green channel: the deviation of the ticks from a straight line of equal spacing, against radius. Fit radial distortion with one or two terms. | Record the largest deviation before and after the fit. After the fit, under 0.5 px across the field. |
| OC-05 | **Stage to image.** Put the scale's centre at the image centre. Move X by +1.000, +2.000, −1.000 and −2.000 mm from the same side (approach from −X), capturing each. Repeat for Y. | Image displacement against commanded displacement: scale, rotation and shear of the machine axes in the image, as an affine map. Compare with DN-16 §7.5. Disagreement over 0.5 % in scale or 0.2° in angle is a finding. |
| OC-06 | **Field sharpness.** From the OC-01 and OC-02 captures, the edge width (10–90 %) of the 0.1 mm ticks in green at the centre, at half radius and at the corners. Then refocus at each corner with a fine sweep and record the best Z there. | A table of edge width at three radii, and the Z of best focus at each corner relative to the centre (field curvature). No pass mark: these are the numbers for comparing stacks. |
| OC-07 | **Write the profile.** One JSON file: the stack fields from Preparation, the fitted centre and coefficients (OC-03, OC-04), the pixel scale (OC-01), the stage map (OC-05) and the field sharpness table (OC-06). Units in every key name. | The profile file, its SHA-256 in the run block, and a script that applies it to an OC-01 capture and shows the residual in OC-03 and OC-04's terms. |

## Analysis

The analysis script lives in the run's assets folder and reads the raw tiles with `raw2png.load()`. Work on the raw Bayer data, not demosaiced PNGs:

- find tick edges in each colour plane separately, at the sites of that colour;
- fit the models in pixel coordinates of the full sensor;
- include the script's own tests: synthetic ticks with a known shift and distortion, recovered to within 0.05 px.

## Disposition

The plan passes for a stack when OC-01 to OC-07 meet their criteria. A stack can fail and still be informative: record the numbers, and say in the run's disposition whether the stack is adopted for scanning.

The processing server uses the profile once it exists. Until then, the profile is a record for comparing stacks.
