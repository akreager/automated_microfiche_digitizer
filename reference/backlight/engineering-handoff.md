# Automated Microfiche Digitizer — Engineering handoff

**Update, 2026-12-05.** The edge-lit tracing-pad retrofit under "HW2 backlight proposal" was dropped. Both scanners use a through-lit light box; see [DN-MFDIG-15](../../docs/DN-MFDIG-15.md). The HW1 baseline steps and the case for green still apply. The rest of this file is kept as written.

**Update, 2026-12-03.** The assembled HW1 Pi 3B+ saved two full-resolution IMX477 stills. Z-axis control and a focused fine-text tile are the next steps. The original handoff follows below. See the [bench log and images](../../docs/TL-MFDIG-03.md).

## Build status

**HW1 has yet to capture a fiche image as an assembled digitizer.** Its existing light box will provide the baseline for evaluating the HW2 backlight.

| Build | Mechanical design | Motion controller | Capture computer | Status |
|---|---|---|---|---|
| HW1 | Modified printer with microscope lens, HQ camera, light box, and fiche holder | BIGTREETECH SKR Mini E3 V2.0 | Raspberry Pi 5 to be replaced by a Pi 3B+ | Capture untested. Work paused during Pi 5 / OctoPrint camera troubleshooting. |
| HW2 | Purpose-built digitizer using RepRap designs and hardware | BIGTREETECH SKR Pico | Raspberry Pi 3B+ | In design. RGB edge lighting and a modified tracing pad are candidates. |

The current architecture uses a thin headless Pi capture agent, an IMX477 HQ camera over CSI, and serial motion control. The Pi stages complete scan batches. The Dell OptiPlex MFF handles normalization, segmentation, stitching, and operator interaction. OctoPrint is out of scope. Motion firmware and power delivery are related workstreams.

## What the camera history establishes

- The compatibility report records early success with **Pi 3B+ + IMX477 over CSI + raspistill**. Earlier notes also mention a 4056 × 3040 PNG from libcamera-still. Both precede verification on assembled HW1.
- The Pi 5 / OctoPrint failure was at camera initialization. mjpg_streamer reported `init_VideoIn failed`. The outcome of the ustreamer / libcamerify workaround was unconfirmed. Verify the standalone capture command on the intended Pi 3B+ OS.
- The hardware README points to CAD and a screenshot. The documentation reviewed had no HW1-specific as-built parts list, measured field of view, or backlight measurements. Record its LED arrangement and diffuser stack directly from the machine.

Repository references include `hardware/README.md`, `docs/CR-MFDIG-01.md`, `capture-node/README.md`, and `processing-server/pipeline/README.md`.

## HW2 backlight proposal

Reuse a tracing pad's light guide and rear reflector, inject side-emitting RGB light at the guide edge, and make the extra diffuser removable. Retain independently selectable stock white illumination if the pad construction permits it.

| Candidate | Assessment |
|---|---|
| [Four-channel PT4115E module](https://www.amazon.com/dp/B0HHH8GBDG) | Set aside for this strip. The PT4115E is a buck constant-current driver for series LED strings. Its headroom requirement and independent high-side current sensing are a poor fit for a shared-positive 24 V strip. |
| [Side-emitting RGB COB strip](https://www.amazon.com/dp/B0FXXJZKKV) | The supplied image shows +24 V, 33.3 mm cut intervals, an 8 mm PCB, and a 3 mm side-emitting profile. Verify common +24 V and separate R, G, and B returns. If confirmed, use regulated 24 V and one low-side MOSFET per color. Measure current draw before sizing the supply. |
| [Tracing pad](https://www.amazon.com/dp/B09VT7814N) | Check access to the actual guide edge and measure the usable illuminated area and edge length before cutting. A larger pad leaves room to position the 148 × 90.3 mm scan area away from border artifacts if it fits the machine. |

The Amazon listings were inaccessible during the review. Strip dimensions come from the supplied image. Pinout, power draw, and donor-pad construction remain unverified.

Start at the original stock LED edge. Align the strip's emitting face with the guide edge, minimize the gap, and shield direct light from the camera. Compare the original edge with two opposite edges before committing to four sides. An extraction pattern designed around the stock inlet may yield bright borders or corners when fed from extra edges.

Try a spaced opal diffuser if the camera resolves extraction dots or LED texture. For broad edge-to-center falloff, first adjust injection geometry or fiche position. Keep the fiche plane fixed when swapping diffusers.

## Why start with green?

Narrow-band green may improve fine-text sharpness if the microscope lens has wavelength-dependent focus. Half the IMX477's RGGB photosites sample green. Actual performance depends on lens correction, film, sensor response, and exposure. Neutral film may show little change in intrinsic contrast. Tinted bases or dye images may favor one band. Inspect the RGB channels from a white-lit image as a quick screen, then refocus under each source for the controlled comparison.

## Bring-up and test plan

### 1. Establish HW1 baseline

1. Fit the Pi 3B+ and take a standalone full-resolution CSI still. Log the OS, camera command, and output format.
2. Photograph the light box and fiche holder. Record accessible LED and diffuser details, spacing, and brightness setting.
3. Capture a stationary fine-text tile with a clear area and a dense area. Save the image, exposure, gain, and focus Z.
4. Capture clear fields at the center and four corners. Lock exposure and gain. Use the same clear film base if available, and evaluate the same central sensor patch at each XY position.
5. Measure the field of view at the fiche plane in millimeters to determine tile spacing and design a denser illumination map.

### 2. Screen HW2 lighting

Run stock white, green on the original edge, green on two opposite edges, and the best green geometry with the extra diffuser. Try red and blue individually if useful. Drive the selected color continuously for the first tests to exclude PWM banding.

- Map promising configurations on a 7 × 5 grid over the viewable area. Lock camera settings within a comparable set and preserve headroom to avoid clipping the brightest candidate.
- Compare median brightness, dimmest reading divided by the median, and visible dots, bands, or corner falloff. Retain full tiles and use a common heat-map scale. Repeat the center reading at the end to detect drift. Add a tightly spaced traverse if the grid could alias the LED pitch.
- For a larger experiment, test three arrays × three diffusers × two LED-to-diffuser spacings, for 18 combinations. Keep the diffuser-to-fiche gap fixed, vary run order within each array block, and repeat one setup after reinstalling it.

### 3. Validate on real fiche

Use the same camera, lens, and sample where practical. Refocus for each source, hold gain fixed, and adjust exposure to match an unclipped clear-film reference. Compare fine-text edges, clear-to-dense contrast, dense-area noise, and required exposure. Use representative positive and negative fiche if both are common.

Capture the same small overlapping mosaic with the baseline and finalists using normal autofocus. Inspect the tiles before flat-field correction, CLAHE, or blending. Compare finished seam steps, readability, and total capture time. Repeat the leading setup after a typical scan-length warm-up to check drift.

## Open decisions

- **HW1** — First assembled capture, confirmed camera software path, measured field of view, and measured light-box baseline.
- **HW2 optics** — Actual guide construction, accessible edges, strip fit, illuminated dimensions, and depth for extra diffusion.
- **HW2 electrical** — Strip pinout and measured current, then sizing and integration of the regulated 24 V supply.
- **Selection** — Use image quality, uniformity, exposure, and scan time to decide whether the RGB retrofit earns a permanent mount.

This handoff records proposed work. Bench validation and incorporation into the repository documentation are pending.
