# DN-MFDIG-15 — HW1 illumination baseline and through-lit backlight candidates

**Status:** Proposed, pending measurement. Revised 2026-12-05: the edge-lit tracing-pad retrofit is dropped (see [Decision](#decision-2026-12-05)). Focused raw tiles and light-bed heat measurements exist from [TL-MFDIG-04](TL-MFDIG-04.md) runs R2 and R3. The light-box geometry and five-point baseline (BL-02 and BL-03 in [TP-MFDIG-03](TP-MFDIG-03.md)) are not yet measured.

## Decision, 2026-12-05

Allen dropped the edge-lit design: a tracing pad's light guide fed with side-emitting RGB strip. Both scanners use a through-lit light box, with LEDs behind a diffuser and the light-bed blower under node supervision ([DN-MFDIG-16](DN-MFDIG-16.md) §9). The HW1 box is sound and needs refinement, not replacement.

The final comparison is between two through-lit sources:

- **A. Addressable SK6812 RGBW strips** in the HW1 box, lighting a small patch behind the camera's field of view.
- **B. A constant-current full panel**, either 5000 K white or a white/green array.

The edge-lit material stays in `reference/backlight/` with a dated note.

## HW1.5 power decision, 2026-12-16

Allen chose the SKR Mini E3 V2.0 NeoPixel power pins for the proposed 28-pixel prototype. The [modified USB cable](../hardware/README.md#hw1-controller-power-and-usb) stays in place. The relay must remove LED power while the Pi and 12 V blower remain powered. The Pi handles blower PWM and tach. [DN-MFDIG-18](DN-MFDIG-18.md) §4.3 covers capacity and [TP-MFDIG-08](TP-MFDIG-08.md) covers verification. The onboard regulator is the first candidate. LED data (L1), the independent thermal cutoff and the final optical choice remain open.

## Design question

Which through-lit source gives the most readable fine text and the most seam-free mosaics within the time budget, at the lowest light-bed power and temperature? The HW1 box with its current LEDs is the reference.

## HW1 box as built

The operator reported excessive brightness and hot spots in [DN-MFDIG-06](DN-MFDIG-06.md). Allen's build photographs and description in DN-18 §3 show nine 12 V strips of nine LEDs each, about 10 mm apart in X and 25 mm in Y. Confirm array, pitch, mixing depth and diffuser on the machine (BL-02).

Measured in [TL-MFDIG-04](TL-MFDIG-04.md):

- **Drive.** The case light is switched by Marlin `M355` and PWM-dimmed with a 998 µs period. Locked exposures are a whole number of periods (7986 µs is 8 periods), which leaves about 0.03 % banding per frame (R2, R3).
- **Level and colour.** At P128 (50 %) the brightest raw value in the R3 tiles is 1607 DN of 4095, so there is exposure headroom. Auto white balance read 3340 K and chose colour gains of 2.543 for red and 2.149 for blue. In raw terms, red reaches about 39 % of green and blue about 47 % (R2).
- **Heat.** At P128 with the blower off, TH0 rose from 23.3 to 48.9 °C in 6.5 min and was still climbing. With the blower at 255 it settled near 37.7 °C (R2).

### Refinements, whichever source wins

- Set the LED-to-diffuser gap to at least one LED pitch (the 1:1 rule in the backlight study), with spacers.
- Line the cavity with white reflective material.
- Add a second diffuser layer. The strongest scatter goes nearest the LEDs.
- Keep the blower under the node supervisor, and add the hardware thermal cutoff proposed in DN-MFDIG-16 §9.5.
- Keep the fiche plane fixed while the stack changes.

## Candidate A: SK6812 RGBW local patch

The finer-pitch candidate uses SK6812 RGBW strip, 5 V, 144 LEDs per metre, 6.9 mm pitch along the strip and 12 mm wide. The array would test a better white, white against green from the same LEDs, a closer pitch and local illumination.

**Geometry.** Strips laid side by side give rows at least 12 mm apart. The 1:1 rule then puts the diffuser at least 12 mm above the LEDs, against about 25 mm for the current 25 mm pitch. A panel covering one 105 × 148 mm fiche holds about 9 strips of 21 LEDs, roughly 190 LEDs.

**Patch size.** The lit patch must cover the 7.4 × 5.3 mm field of view plus about one LED pitch on each side. With strips running along Y (the 148 mm axis), that is about 3 strips by 3–4 LEDs: 9–12 LEDs, 5–6 % of the panel. A deeper mixing gap spreads each LED further and needs a larger patch. Find the size that gives a flat field by measurement (BL-04), not from this estimate. Keep tile centres at least one patch margin inside the lit array, so the patch is never cut off at an edge.

**Calibration.** When the patch follows the camera, the sensor sees the same illumination at every tile. A single camera-frame flat may then serve the whole scan, instead of a flat for each XY position. Test that claim with the BL-05 traverse before relying on it.

**Dimming and banding.** SK6812 parts dim with their own internal PWM, commonly around 1 kHz; check the delivered part's datasheet. Each LED runs its own oscillator, so no single exposure can be a whole number of periods for every LED, and the rule in DN-MFDIG-16 §9.6 does not apply. Run lit LEDs at 255 and set brightness with exposure and patch size. Confirm with the R2 exposure sweep that level 255 shows no banding on the delivered part.

**Spectrum.** SK6812 RGBW is sold with warm, natural or cool white chips, usually of ordinary CRI. The separate R, G and B channels allow green-only capture from the same array. They also allow red and blue to be added to white, to bring the raw channel means closer together. Record the white variant and measure channel ratios from a raw clear-field tile.

**Power and heat.** These are estimates to replace with measurements. At roughly 0.1 W per lit channel, a 12-LED white patch takes about 1–2 W. The same strips lit as a full white panel would take about 20 W, and every channel of every LED at full drive several times that. Even unlit, each LED draws a small idle current. TH0 is taped to the LEDs at one spot, and a moving patch heats different LEDs. Treat its reading as a panel temperature, not the patch's.

**Control.** Three options remain open.

- From the Pi, over SPI through a 3.3 V to 5 V level shifter. This keeps light control on the node, as DN-MFDIG-16 D2 assigns it.
- From the proposed [node hat](DN-MFDIG-19.md) with a timing controller.
- From the SKR NeoPixel header with Marlin `M150`. This needs a firmware rebuild. Strip updates are timing-critical, so send them only between moves.

For all three paths, the LED supply must sit behind the node's relay, so that a DN-MFDIG-16 §9.5 cutoff removes light power. A full refresh of about 190 RGBW LEDs takes about 8 ms at 800 kbit/s. Measure the time from a patch update to stable light, because it adds to every tile.

## Candidate B: constant-current full panel

- 5000 K white with CRI of 90 or more, or a white/green array with each colour on its own constant-current channel.
- DC drive with no PWM, so DN-MFDIG-16's `illumination.pwm_period_us` stays unset and exposure is unconstrained. Dim with current.
- Pitch and mixing gap follow the 1:1 rule. A bespoke aluminium PCB is under consideration (DN-MFDIG-16, answer to Q4).
- The whole panel is lit for the whole scan. Heat is the cost, so the blower curve and the hardware cutoff matter most here.

## Why green

Green is the first narrow-band trial. The IMX477 Bayer array samples green at half its sites, and lens focus can vary with wavelength. The R2 and R3 tiles show lateral colour fringes at text edges (TL-MFDIG-04 R3). Green-only capture avoids them but uses half the sites. Film base, lens and sensor response determine the outcome.

The R3 raw tiles allow a first offline comparison of green-site and all-site luminance before any hardware changes. Then compare sources with independent focus and matched clear-base exposure. Preserve representative positive and negative samples.

## Electrical integration

- **HW1 today:** the case light runs on Marlin `M355` PWM.
- **Every candidate:** the LED supply is switched by the node's relay, with an independent series thermal cutoff still proposed (§9.5 of DN-16).
- **Finer-pitch SK6812 array:** do not assume the HW1.5 header can supply roughly 190 pixels. Use a separate, fused 5 V supply with a common ground to the data source. Size it for the largest pattern the tests need. The node refuses patterns over that budget. Feed power at both ends of each strip if a full-array test is run.
- **Constant-current panel:** use one driver channel per string or colour, sized from the chosen LEDs.

Use continuous illumination for optical screening.

HW2 motion power is a separate 15/20 V USB-PD investigation. Sharing its power budget requires the accessory qualification in [TP-MFDIG-02](TP-MFDIG-02.md). Controller-based illumination also invokes MC-028 in [TP-MFDIG-01](TP-MFDIG-01.md).

## Calibration and selection

A camera-coordinate flat corrects repeatable lens and sensor shading. With a fixed full panel, a stationary reference at one XY location cannot describe spatial variation across the panel as the camera moves over it; use a clear-field traverse to measure that variation. A patch that follows the camera may remove most of it, as described for candidate A.

Where correction is evaluated, acquire matching dark and flat references at the relevant positions, wavelength, focus, gain and exposure. Use linear data, record any image-processing settings and exclude saturated pixels and near-zero denominators. For a position-dependent calibration use a single reference scale across the map:

`corrected = (tile - dark) * reference_scale / (flat_xy - dark)`

Evaluate on an independent clear-field pass and real overlapping tiles. Keep the uncorrected images to distinguish optical improvement from processing effects.

Select between A and B using [TP-MFDIG-03](TP-MFDIG-03.md) and record the evidence in [TL-MFDIG-03](TL-MFDIG-03.md). Weigh supply power, light-bed temperature over a scan-length run and any added per-tile time alongside image quality.

## Effect on other documents

If the SK6812 array is chosen, changes follow in [DN-MFDIG-16](DN-MFDIG-16.md) §9:

- The job's `light` request needs a patch definition: channel values and size.
- The supervisor maps each tile's XY to LED indices.
- The PWM rule in §9.6 is replaced by the level-255 rule above.

## Open questions

| ID | Question |
|---|---|
| L1 | SK6812 data path: Pi SPI, the node hat or the SKR NeoPixel data pin? |
| L2 | White variant and CRI of the delivered strip. |
| L3 | Strip orientation in the box; this note assumes strips along Y. |
| L4 | Does level 255 on the delivered part run without PWM gaps? |
| L5 | Constant-current panel: 5000 K white or white/green, and on what board? |

## Source material

The [engineering handoff](../reference/backlight/engineering-handoff.md) records the operator's build status and the edge-lit proposal that was dropped on 2026-12-05. Its HW1 baseline steps and green rationale still apply.

The [backlight study](../reference/backlight/uniform-led-backlight-study.md) leads with the tracing pad, which no longer applies. Its 1:1 pitch rule, LED-array guidance and "Fix existing setup" advice are the basis of the refinements above. Its costs, predicted uniformity percentages and anticipated correction performance are estimates. Neither source establishes a measured acceptance limit for this scanner.
