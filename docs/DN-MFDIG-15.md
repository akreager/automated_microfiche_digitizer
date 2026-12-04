# DN-MFDIG-15 — HW1 illumination baseline and HW2 backlight options

**Status:** Awaiting backlight measurements. Assembled HW1 saved its first stationary stills on 2026-12-03. The first was very dark and the second brighter and out of focus. Allen reported using `M355 S1 P10` for the backlight. Per-frame light settings, exposure and gain are unknown. Operator-controlled Z is the next step toward a focused baseline. [Run log and images](TL-MFDIG-03.md#hw1-2026-12-03--first-stationary-captures)

## Design question

Does a modified RGB tracing pad improve fine-text readability or reduce tile seams enough to justify the exposure time, power supply and mechanical changes? Establish HW1 as the reference. Capture the donor pad in stock white mode before opening it so the cost of the retrofit can be judged against a working alternative.

## Evidence and candidates

| Configuration | Evidence and decision |
|---|---|
| HW1 light box | The operator reported excessive brightness and hot spots in [DN-MFDIG-06](DN-MFDIG-06.md). The research brief describes 81 LEDs on 25 mm pitch behind milky acrylic. Confirm array, pitch, mixing depth, diffuser and brightness setting on the machine. No measured uniformity or stitched result is on record. |
| HW2 stock pad | Measure usable illumination across the 148 × 90.3 mm viewable area, including border losses. Check the mounting envelope and support for the fiche. Preserve the reflector, guide orientation and original white lighting where practical. |
| Side-emitting RGB retrofit | Check whether the guide inlet is accessible before cutting. The proposed strip is marked 24 V, with 33.3 mm cut intervals, 8 mm PCB width and a 3 mm side profile. Verify the delivered part and edge length. Align emission to the original inlet, shield direct light, then compare opposite-edge injection. Extra illuminated edges can exaggerate border brightness. |
| Diffusers and direct lighting | Test a removable, spaced opal layer if extraction dots show through. For broad falloff, first change guide coupling or fiche position. A deeper HW1 mixing cavity or a direct-lit white COB panel are fallback experiments. For a direct-lit array, use a gap near one emitter pitch as an initial trial and measure texture and exposure cost. |

Green is the first narrow-band trial because the IMX477 Bayer array samples green at half its sites and lens focus can vary with wavelength. Film base, lens and sensor response determine the outcome. Screen the white-lit image channels, then compare sources with independent focus and matched clear-base exposure. Preserve representative positive and negative samples.

## Electrical integration

Verify the strip markings and topology before choosing a driver. For the proposed common-positive, voltage-rated 24 V strip, the candidate is a separate regulated 24 V supply with independently switched low-side returns. Size the supply and switches from measured channel and combined current over the installed length. The proposed four-channel PT4115E constant-current module is intended for LED strings and is set aside for this strip. Use continuous illumination during optical screening. Qualify any later PWM mode at production exposure settings.

HW2 motion power is a separate 15/20 V USB-PD investigation. Sharing its power budget requires the accessory qualification in [TP-MFDIG-02](TP-MFDIG-02.md). Controller-based illumination also invokes MC-028 in [TP-MFDIG-01](TP-MFDIG-01.md).

## Calibration and selection

A camera-coordinate flat can correct repeatable lens and sensor shading. A stationary reference at one XY location cannot describe spatial variation across the entire pad as the camera moves relative to it. Use a clear-field traverse to measure that variation. Where correction is evaluated, acquire matching dark and flat references at the relevant positions, wavelength, focus, gain and exposure. Use linear data, record any image-processing settings and exclude saturated pixels and near-zero denominators. For a position-dependent calibration use a single reference scale across the map:

`corrected = (tile - dark) * reference_scale / (flat_xy - dark)`

Evaluate on an independent clear-field pass and real overlapping tiles. Keep the uncorrected images to distinguish optical improvement from processing effects. Select a design using [TP-MFDIG-03](TP-MFDIG-03.md) and record the evidence in [TL-MFDIG-03](TL-MFDIG-03.md).

## Source material

The [engineering handoff](../reference/backlight/engineering-handoff.md) records the operator's build status and proposed experiment. The [backlight study](../reference/backlight/uniform-led-backlight-study.md) includes component leads, optical references and alternative designs. Its costs, predicted uniformity percentages and anticipated correction performance are estimates. Neither source establishes a measured acceptance limit for this scanner.
