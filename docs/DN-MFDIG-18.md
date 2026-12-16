# DN-MFDIG-18 — HW1.5 light box: LED power, forced-air cooling, diffuser stability and optical geometry

**Status:** Draft, revised 2026-12-16 after the architect's review. The design is for HW1.5. Nothing is built, measured or qualified. §2 records the operator's specifications and his decisions of 2026-12-15 and 2026-12-16. Every other number is an estimate or an assumption.

**Author:** Claude (document control), at Allen's request, from the handoff dated 2026-12-14. Revised by the architect on 2026-12-16 from Allen's answers to the review (§17). §14 gives the disposition of each difference from earlier notes.

**The source could not see this repository.** It was written in a conversation without the record. The architect has replaced its optical estimates with measured values (§12), corrected its description of the HW1 box (§3) and added what HW1.5 changes (§2, §5, §8).

## 1. Purpose and scope

Redesign the illumination module of the digitizer's light box to give even light at full intended LED brightness, with little drift of the fiche focal plane and little blower noise.

This is the HW1.5 light box (Allen, 2026-12-16). The HW1.5 rebuild in the architect brief (`.AGENTS/roles/architect.md`) has a 9733 blower, RGBW strips on aluminium and a wider LED gap. This note is that design. The SKR supplies LED power in this design. The Pi handles blower PWM and tach. [DN-MFDIG-19](DN-MFDIG-19.md) sketches a possible interface for LED data and plate temperature.

**The worst case sets the cooling.** Green and white at full on all 28 pixels is the heat case the cooling is sized for (Allen, 2026-12-15). It is not the planned operating point. DN-MFDIG-15 still chooses the light: the colour, a moving patch or the full array.

The 3 mm white acrylic diffuser is also the surface the fiche rests on. Its top face is open to room air. Thermal expansion of the housing, bowing of the acrylic and air pressure on it can each change the object-to-lens distance at the magnification used.

The scan process warms the box and then autofocuses. So the requirement is repeatable flatness and little change in focal-plane height **after** autofocus. It is not zero expansion from a cold start. A diffuser near room temperature is still wanted. A separate glass support with an air gap is to be avoided if the acrylic-only arrangement can be validated.

This note covers the LED budget (§4), the mechanical layout (§5), heatsink and airflow (§6), hose and pressure (§7), the blower (§8), cavity metering (§9), the acrylic (§10), lining and illumination geometry (§11), focus tolerance (§12) and the prototype test plan (§13).

Out of scope: the LED data path, the sensors' wiring and the LED power switch, which are in [DN-MFDIG-19](DN-MFDIG-19.md); the choice of light ([DN-MFDIG-15](DN-MFDIG-15.md)); changes to the node supervisor; and the processing server. See §14 for how this design meets the supervisor.

## 2. Design direction

The "Basis" column is the source's own label. The source does not date these choices. They are the operator's specifications as of the 2026-12-14 handoff, and this note does not record them as dated decisions.

| Item | Direction | Basis |
|---|---|---|
| LED array | 28 SK6812 RGBW pixels, 4 strips of 7 | User specified |
| LED pitch | 16.5 mm in both axes | User specified |
| LED drive | Green and white full; red and blue off | User specified |
| Carrier | 2 mm 5052 aluminium, downward 90° bends along its length | User selected; H32 temper proposed |
| Flat carrier mounting surface | About 60 mm wide; 120 mm long assumed retained | Width user specified; length from the original layout |
| Heatsink | 100 × 60 × 10 mm, 16 longitudinal fins, adhesive-mounted under the carrier | User's candidate |
| LED face to diffuser underside | About 14 mm | User specified |
| Diffuser | 3 mm white acrylic (PMMA), 108 mm wide, top face exposed to the room | User specified |
| Diffuser support | Perimeter ledge about 2 mm wide; about 0.5 mm lateral clearance | User specified |
| Cavity lining | Shiny aluminium foil duct tape | User selected |
| Hose | 1.5 in ID ribbed polypropylene duct hose, 12–18 in long, U-shaped | Size recommended; length and routing user specified |
| Blower | Speed-controllable 9733 radial blower for the prototype; a 5015 remains possible | Recommendation; no exact model selected |
| Airflow | Heatsink and optical-cavity branches in parallel, exhausted separately | Recommendation |
| Initial total flow | 4 CFM; test 2–5 CFM | Estimate, not measured |
| Initial split | 75 % heatsink, 25 % optical cavity | Adjustable; not a fixed requirement |
| Initial system pressure | About 33 Pa at 4 CFM with the 1.5 in hose and 75/25 split | Preliminary model |
| LED thermal budget | 4 W allowance; nominal package heat about 2.8 W at 5 V | Conditional on the actual LED current |
| Diffuser temperature | Within 2–5 °C of room, preferably; stability first | Provisional target |
| Post-autofocus Z drift | Within the measured focus tolerance, 75 µm; see §12.3 | Provisional target, revised 2026-12-16 |

### 2.1 Operator decisions and answers, 2026-12-15 and 2026-12-16

| # | Decision or answer |
|---|---|
| H1 | The note is for HW1.5. |
| H2 | Green and white at full on all 28 pixels is the heat design case, not the operating point. |
| H3 | The 28-LED layout came from modelling the strips' 120° cones in CAD so that they cover the underside of the diffuser. The aluminium LED plate can be swapped for a larger one if the finer-pitch patch design needs it. The 16.5 mm pitch strip is much cheaper. |
| H4 | The setpoint control of [DN-MFDIG-16](DN-MFDIG-16.md) §9.3 stands, once a test shows that cavity pressure doesn't bulge the diffuser (§13.4, test A). |
| H5 (original, superseded by H11) | The SK6812 strip is driven from the HW1.5 hat ([DN-MFDIG-19](DN-MFDIG-19.md)) and powered from the 5 V, 5 A buck that feeds the Pi. The blower runs on 12 V, with PWM and tach wired to the hat. Neither goes through the SKR board. |
| H6 | The blower moves off the Y plate into a new printed base inside the frame. The hose joins the light box about where the 5015's duct is today. |
| H7 | A glass sheet, about 2 mm thick, stays on top to hold the fiche down. |
| H8 | The Y plate travels about 180 mm. |
| H9 | Temperature: at least one digital sensor on the LED plate, and possibly a second in the airflow just after the blower. |
| H10 | The machine will most likely live in the basement. Allen's sensor there read 15.0–27.9 °C over two years (§2.2). |
| H11 | Allen, 2026-12-16. Use the SKR Mini's NeoPixel port for at least LED power. LED data stays open. Feed the 12 V blower ahead of the relay and wire its PWM and tach to the Pi. |
| H12 | Allen, 2026-12-16. The machine is fully HW1. Checked items are CAD work only. He isolated VBUS in the Pi–SKR cable during the initial build. |

Power: the original printer's 12 V, 7 A supply feeds a master switch, then the 5 V buck and the relay. Only the Pi is on the buck today.

### 2.2 Room temperature

Allen's basement sensor, hourly to 15-minute readings from 2024-11-27 to 2026-12-16, 17,750 readings, converted from °F:

| Statistic | Value |
|---|---|
| Range | 15.0–27.9 °C |
| 5th, 50th, 95th percentile | 17.3, 20.3, 26.5 °C |
| Coldest month (February) | mean 17.5 °C, minimum 15.0 °C |
| Warmest month (July) | mean 26.1 °C, maximum 27.9 °C |
| Daily swing | median 1.5 °C, 95th percentile 2.7 °C, maximum 4.3 °C |
| Rate of change | 99th percentile 0.9 °C per hour, maximum 1.8 °C per hour |

Design for a 28 °C room. That is 6.5 °C warmer than TL-MFDIG-05 R1's 21.5 °C. On HW1's 5015, the fitted thermal model saturates the blower at P128 above about 24 °C room for a 38 °C setpoint, and above about 26 °C for 40 °C. The HW1.5 setpoint must sit above the TH0 that full blower reaches in a 28 °C room at the working light level. Measure that on HW1.5 (§13.4).

Over a 25-minute job the room moves at most about 0.75 °C (99th percentile rate). The housing and the diffuser follow the room. The setpoint holds only the LED plate.

## 3. Existing hardware and baseline, as reported

- **The LEDs** (Allen, 2026-12-15, with build photographs): nine 12 V strips marked `5730-60D`, nine LEDs each, 81 in all. Pitch about 25 mm in Y and about 10 mm in X. The strips are stuck directly to the bottom of a printed housing, with no heatsink. The light is the Marlin case light, switched and PWM-dimmed with `M355` ([DN-MFDIG-15](DN-MFDIG-15.md)). It is not SK6812.
- **The marking** `60D` usually means 60 LEDs per metre, about 16.7 mm apart. Check the Y pitch with a rule, and record it under BL-02.
- **The gap** from the LED faces to the diffuser's inner face is about 9 mm.
- **The blower,** a 5015, is mounted on the Y plate beside the box.
- **A loose glass sheet** lies on the diffuser and holds the fiche down.
- A fiche photographed on the lit box shows bright and dark bands along the strips. This is the uniformity problem DN-MFDIG-15 describes.
- A 5015 radial blower needs about 70 % duty cycle to hold 40 °C with the LEDs at half brightness. A 70 % PWM duty cycle does not establish fan RPM, CFM or static pressure.
- The handoff assumed the 40 °C was the diffuser or light-box temperature and asked for the sensor location to be confirmed. The record answers this: TH0 is taped to the LEDs and reads the light bed, not the diffuser or fiche ([DN-MFDIG-16](DN-MFDIG-16.md) §9.2, [TL-MFDIG-04](TL-MFDIG-04.md) R1). [TL-MFDIG-05](TL-MFDIG-05.md) R1 held TH0 at 40 °C with the blower at 170–178 of 255, about 67–70 %.
- The current process warms the box before autofocus. The handoff describes this as warming the acrylic to a steady temperature. [DN-MFDIG-16](DN-MFDIG-16.md) §6.4 ends the warm-up when TH0 holds its setpoint.
- The current diffuser perimeter support and lateral clearance are kept.

**The old heat load is unmeasured, and probably larger than the new one.** The source compared strip counts, `(4 × 100 %)/(9 × 50 %) = 0.889`. That comparison doesn't hold: the old strips are a different 12 V part with nine LEDs each. Strips of 5730 LEDs at 60 per metre are commonly sold at about 0.1–0.3 W per LED at full drive. That would put the old box at roughly 8–24 W at full and 4–12 W at P128, against 3.5 W for the new worst case (§4). This is a range from typical listings, not a measurement. **Before the teardown, measure the 12 V current into the case light at P128 and at P255.** That anchors the heat the 5015 was rejecting at 70 % duty, and so the margin the new design has.

## 4. LED electrical and thermal budget

### 4.1 Datasheets used

- `SK6812RGBX-XX Datasheet.pdf`: Shenzhen Normand Electronic Co., Ltd., general SK6812RGBX-XX Rev. 07 (2019), with a BW-specific acknowledgment cover page.
- `p2757_SK6812RGBW_REV01.pdf`: Dongguang OPSCO, SK6812RGBW Rev. 01 (2015-07-31).

Normand pages (PDF page numbers):

| Page | Information |
|---|---|
| 1 | BW cover: 13 mA optical bin test; green 3–5 lm, white 5–7 lm; 0.3 W description |
| 2 | General package described as 0.25 W |
| 4 | Integrated constant-current driver and PWM; 5.4 × 5.0 × 1.6 mm package |
| 5 | Product naming specifies a 12 mA current version |
| 6 | Supply 3.7–5.5 V, typical 5.2 V; static IC current typically 1 mA; green 515–530 nm, 2–3 lm; white 5.5–6.5 lm; operating range −40 to +85 °C |
| 7 | Output rise and fall-time test conditions include 9–18 mA. This is not a guaranteed current tolerance |
| 15 | Relative spectral emission, temperature dependence, nominal 120° radiation pattern |
| 22 | Heat guidance recommends an operating pin temperature of 40 °C or less. The translation is awkward, and this is not a maximum junction rating |

OPSCO Rev. 01: p. 4 gives a typical static current of 1 mA, an absolute supply range of 3.5–5.5 V and a 9 mA switching test condition. It does not clearly give the full-brightness channel current. Page 10 shows relative performance curves. Page 14 discusses heat generation without a numerical thermal resistance.

### 4.2 Nominal calculation at 5 V

Assume the purchased strip is the 12 mA-per-channel version, with about 1 mA per pixel for the internal driver. Full brightness is 100 % duty on green and white.

| Component | Current per package | Power per package |
|---|---:|---:|
| Red | 0 mA | 0 mW |
| Green | 12 mA | 60 mW |
| Blue | 0 mA | 0 mW |
| White | 12 mA | 60 mW |
| Controller | 1 mA | 5 mW |
| Total | 25 mA | 125 mW |

- `I_array = 28 × 0.025 = 0.700 A`
- `P_elec = V × I_array = 5 × 0.700 = 3.50 W`

With 15–25 % of the package's electrical input escaping as radiant power, direct package heat is 2.625–2.975 W. At 20 % it is 2.8 W of heat and 0.7 W of light. These efficiencies are assumptions, not measurements. Lumens are not watts of radiant power. Light absorbed in the diffuser or housing adds to the enclosure heat load.

| Case | Array power or heat | Per pixel |
|---|---:|---:|
| Nominal direct heat, 20 % optical efficiency | 2.80 W | 100 mW |
| All nominal electrical input as heat at 5.0 V | 3.50 W | 125 mW |
| All nominal input as heat at 5.5 V | 3.85 W | 137.5 mW |
| Conservative preliminary simulation | 4.00 W | 142.9 mW |

**4 W is a conditional design allowance, not a guaranteed worst case.** At 5 V, 18 mA per channel plus 1 mA for the IC would draw 5.18 W. At 20 mA per channel it would draw 5.74 W. Measure the real strip current at full intended green and white brightness, and revise the heat budget if needed. Add any driver, regulator or fan heat entering the module separately.

The datasheets give no guaranteed channel-current tolerance, no absolute radiant flux, no junction temperature limit and no junction-to-board or junction-to-case thermal resistance.

### 4.3 Separate 5 V supplies (H11)

The master switch feeds both branches from the printer's 12 V, 7 A brick. Opening the GPIO22 relay leaves the Pi buck and blower powered. Keep the [modified USB cable](../hardware/README.md#hw1-controller-power-and-usb) in service. The [BTT V2.0 schematic](https://github.com/bigtreetech/BIGTREETECH-SKR-mini-E3/blob/master/hardware/BTT%20SKR%20MINI%20E3%20V2.0/Hardware/BTT%20SKR%20MINI%20E3%20V2.0SCHpdf.PDF) shows the alternate feed from USB through D2 and the NeoPWR1 selector.

| Branch | Estimated load | What to verify |
|---|---|---|
| Ahead of relay, Pi 5 V, 5 A buck | Pi and camera about 1.2–1.5 A during capture, Pi peak about 2.5 A. Proposed hat and sensors about 0.05 A | Include the proposed panel and other accessories in the measured total. Keep the two 5 V outputs separate. |
| Ahead of relay, 12 V | 9733 blower | Measure startup, full speed and cooldown current. |
| After relay, 12 V | SKR, steppers and conversion to 5 V | Check combined brick load including both upstream branches and conversion losses. |
| After relay, SKR NeoPixel 5 V | 28 pixels at full green and white, nominal 0.70 A or 3.50 W. Earlier all-channel fault estimate about 1.7 A | Add all other loads on the selected rail. Neither estimate establishes a current limit. |

Start with the onboard regulator as a candidate. Check the jumper, regulator, protection, connectors, moving cable, voltage drop and temperature under load. If the margin is inadequate, evaluate a dedicated converter fed **after** the relay and repeat qualification. Keep a common signal ground. Prevent the LED data source from powering a dark strip. Check inrush with the proposed 1000 µF capacitor. Reject patterns above the verified budget before transmission. See [TP-MFDIG-08](TP-MFDIG-08.md).

## 5. Mechanical layout

### 5.1 Plan and cross section

- The 4 × 7 LED centres span 49.5 × 99 mm. With 10 mm strips the overall width is 59.5 mm, which just fits the 60 mm flat carrier. Check the real strip width, segment length, connector and wiring clearances.
- The carrier is 120 mm long and the heatsink 100 mm. Run the fin channels and strip rows parallel to the airflow and the long axis. Centre the sink under the array.
- A formed channel replaces the original 80 mm flat carrier on standoffs. Two downward 90° flanges are the mounting structure and the duct side walls.
- The carrier is 2 mm 5052 aluminium, with 5052-H32 proposed for forming. Confirm bend radius, temper, grain direction, springback and shop tooling. Start with an inside radius of R2–R3 mm.
- With a flat width of 60 mm tangent to tangent, the inside width between the vertical walls is `60 + 2R` and the outside width is `60 + 2R + 2t`.
  - R2, t2: 64 mm inside, 68 mm outside.
  - R3, t2: 66 mm inside, 70 mm outside.
  - These are cross-section sizes, not flat-pattern sizes. Use the real bend allowance or K-factor when fabricating.
- The heatsink has only about 2–3 mm of side clearance each side, mostly from the bend geometry. The old 80 mm carrier left about 10 mm each side. Leave the small side gaps at first and measure their effect if needed. Side-area fraction is not flow fraction.
- Keep the fin-tip clearance to the shroud or floor small: 0.5–1 mm to start, if tolerances allow. Prevent gross bypass at the inlet plenum and the outlet. Use the housing floor or a separate shroud to force flow through the fins. Flange length follows the housing and attachment.
- Use a thin, thermally conductive, electrically insulating interface under the flex strips if possible. The strips' factory adhesive and the heatsink's tape have unknown thermal resistance. Keep conductive reflective tape off LED pads and wiring.
- The diffuser sits on the outer housing's 2 mm perimeter ledge, independent of the carrier, with about 0.5 mm lateral clearance. Do not bond all edges rigidly. Clarify whether the clearance is per side or total. Allow in-plane expansion while keeping a repeatable Z datum and no lift or rattle.

Cross section looking along the airflow (conceptual, not to scale):

```text
               Room / fiche / focal plane
       +=====================================+  108 mm white PMMA, 3 mm
       |                                     |
       |       Optical cavity airflow         |  14 mm LED face-to-diffuser
       |         (cool parallel branch)       |
       |     LED    LED    LED    LED         |
       |       =======================       |  2 mm 5052 flat, ~60 mm
       |      |#######################|      |  heatsink base, adhesive
       |      |||||||||||||||||||||||||      |  10 mm sink incl. fins
       |      |  heatsink air channels |      |  downturned carrier flanges
       +------+-----------------------+------+  housing floor / shroud
```

### 5.2 Vertical packaging: unresolved

The original working envelope was 102 × 27 mm in cross section and at least 150 mm long. The diffuser width was later specified as 108 mm. These may be different internal and external dimensions. Confirm in CAD.

| Stack element | Thickness |
|---|---:|
| Glass hold-down (H7), above the fiche | about 2.0 mm |
| Fiche | about 0.2 mm |
| Acrylic | 3.0 mm |
| LED face to diffuser underside | 14.0 mm |
| LED package | 1.6 mm |
| Flex PCB and adhesive (assumed) | 0.3 mm |
| 5052 carrier | 2.0 mm |
| Sink interface (assumed) | 0.2 mm |
| Heatsink | 10.0 mm |
| **Total from the acrylic down, before housing floor and fin-tip clearance** | **31.1 mm** |

The glass and fiche sit above the acrylic and add about 2.2 mm on top. They don't change the box's internal height, but they set the height of the focal plane (§10.5). Without the diffuser the stack is about 28.1 mm, still over the 27 mm envelope. A hard 27 mm limit cannot hold with a 14 mm optical gap and a 10 mm sink unless the geometry changes or parts are recessed. Confirm the overall height, ledge position, floor thickness and room for the round-to-rectangular inlet transition. The 1.5 in hose is 38.1 mm ID and about 47.6 mm OD.

## 6. Heatsink and airflow

### 6.1 Heatsink candidate

An Awxlumv two-pack aluminium heatsink kit, 100 × 60 × 10 mm, 16 fins, with pre-applied thermally conductive adhesive tape (from an Amazon screenshot). No thermal resistance or fin drawing was supplied.

Assumed geometry, to be replaced by measuring the part: 2 mm base, 8 mm fins, 1 mm fin thickness, 15 internal channels, about 2.93 mm gap, about 352 mm² total channel flow area, about 4.3 mm hydraulic diameter, about 0.028 m² exposed area.

At 3–5 CFM **through the fin channels**, the velocity is about 4.0–6.7 m/s and the Reynolds number about 1,100–1,825, mostly laminar and still developing. The earlier analysis assumed a convection coefficient of 25–40 W/m²K. That gives an effective sink-to-inlet-air resistance of about 1.1–1.7 K/W including bulk air warming. At 4 W and 25 °C inlet air, the sink base would sit near 29.4–31.8 °C, before the drops across strip, package and mounting interface. This is an order-of-magnitude estimate. It is not a product rating or a verified temperature prediction.

### 6.2 Bulk air temperature rise

Air density `rho = 1.18 kg/m³`, `cp = 1006 J/(kg·K)`, `1 CFM = 0.000471947 m³/s`.

`DeltaT_air = Q/(rho × cp × Vdot) ≈ 1.79 × Q[W]/CFM`

| Total CFM | Bulk rise for 4 W |
|---:|---:|
| 1 | 7.14 °C |
| 2 | 3.57 °C |
| 3 | 2.38 °C |
| 4 | 1.79 °C |
| 5 | 1.43 °C |

Bulk air rise is not LED or diffuser surface temperature. A 4 W array with 25 °C inlet air needs an effective hottest-LED-to-inlet resistance of 3.75 K/W or less for 40 °C, or 5 K/W or less for 45 °C. Confirm the actual pin temperature. Plate temperature is not pin or junction temperature.

### 6.3 Parallel airflow

Feed both branches from the cool inlet plenum and exhaust them at the opposite end of the box. Do not route the warmed heatsink exhaust through the diffuser cavity. Avoid uncontrolled leakage into the side cavities below the carrier.

```text
9733 blower -> 1.5 in U-hose -> inlet plenum
                               |-- ~75% -> shrouded heatsink -> exhaust
                               +-- ~25% -> adjustable slot -> optical cavity -> exhaust
```

- At 4 CFM, start with 3 CFM in the sink branch and 1 CFM in the cavity. If 10 % of the sink branch bypasses the fins, the real fin flow is about 2.7 CFM. This is an illustration, not a measurement.
- Make the cavity share adjustable from 0 to about 40 %. Test 10–40 % before committing.
- If 0.5 W passes into the cavity air, 1 CFM gives about 0.89 °C of exhaust rise. At 0.4 / 0.8 / 1.2 / 1.6 CFM it is about 2.23 / 1.12 / 0.74 / 0.56 °C. The heat entering the cavity depends on the airflow and surface temperatures, so these are sensitivity cases.
- A 102 × 14 mm passage has about 1,428 mm² of cross section. At 1 CFM the mean velocity is only about 0.33 m/s. This is a gentle sweep, not impingement cooling. The inlet should spread air across the cavity width, not jet it at the acrylic. Pressurizing the cavity without a continuous exhaust does not cool it.

## 7. Hose and system pressure

### 7.1 Hose candidates

From a McMaster screenshot of crush-resistant ribbed polypropylene duct hose. Prices are snapshot values.

| ID | McMaster part | OD | Minimum bend radius | Price per ft (1–49 ft) |
|---|---|---|---|---:|
| 1 in | 5152K31 | 1-5/16 in | 1-1/2 in | $4.84 |
| 1-1/4 in | 5152K41 | 1-9/16 in | 2 in | $4.95 |
| 1-1/2 in | 5152K42 | 1-7/8 in | 2-1/2 in | $5.03 |

The listing gives unfinished ends, a ribbed interior, a left-hand plastic spiral, compression to 60 % of extended length, −40 to 225 °F, not vacuum rated, and 10–11 psi positive pressure at 72 °F. These are listing specifications, not flow-resistance data. Part reference for the selected candidate: <https://www.mcmaster.com/5152K42/> (not rechecked for the handoff).

Use the 1.5 in hose if packaging allows. Keep it fully extended, avoid kinks and use the largest practical U-bend radius, 2.5 in or more. At the minimum centreline radius a 180° arc alone is about 7.85 in long. Check that enough length remains for two straight ends and clamps. The short 12–18 in run is a material improvement over the 1 m hose assumed earlier.

### 7.2 Equations

Assumed baseline, neither value measured: length 15 in = 0.381 m; Darcy friction factor `f = 0.07` for ribbed hose; combined U-bend, fittings and transition coefficient `K = 2.5`. Hose area `A = pi D²/4`. Velocity `v = CFM × 0.000471947/A`.

- `DeltaP_hose = (f L/D + K) × rho v²/2`
- `DeltaP_sink [Pa] = 4.5 × q_sink + 1.6 × q_sink²`, with `q_sink` in CFM
- `q_sink = q_total × (1 − bypass_fraction)`
- `DeltaP_system = DeltaP_hose(q_total) + DeltaP_sink(q_sink)`

This assumes the cavity restriction is set so the two parallel branches see the same plenum-to-outlet pressure drop. Do not add the two branch drops. The sink coefficients are engineering assumptions, not fitted to measured data. They lump channel, entrance, exit and related losses. The real flow split, partial fin bypass, blower outlet adapter, any filter and the transitions may change them.

### 7.3 Hose-only loss, 15 in, same assumed K and f

| Total CFM | 1 in ID | 1.25 in ID | 1.5 in ID |
|---:|---:|---:|---:|
| 2 | 7.3 Pa | 2.8 Pa | 1.3 Pa |
| 3 | 16.4 Pa | 6.3 Pa | 2.9 Pa |
| 4 | 29.1 Pa | 11.2 Pa | 5.2 Pa |
| 5 | 45.4 Pa | 17.5 Pa | 8.1 Pa |
| 6 | 65.4 Pa | 25.2 Pa | 11.6 Pa |

At 4 CFM the 1.5 in hose cuts the modelled hose loss by about 82 % against the 1 in. The sink restriction then dominates. The 1.5 in hose has about 1,140 mm² of cross section, and the mean velocity at 4 CFM is about 1.66 m/s.

### 7.4 System curve: 75/25 split, 1.5 in hose

| Total flow | Sink branch | Optical cavity | Hose loss | Sink branch loss | Total loss |
|---:|---:|---:|---:|---:|---:|
| 2 CFM | 1.50 | 0.50 | 1.3 Pa | 10.4 Pa | 11.7 Pa |
| 3 CFM | 2.25 | 0.75 | 2.9 Pa | 18.2 Pa | 21.1 Pa |
| 4 CFM | 3.00 | 1.00 | 5.2 Pa | 27.9 Pa | 33.1 Pa |
| 5 CFM | 3.75 | 1.25 | 8.1 Pa | 39.4 Pa | 47.5 Pa |
| 6 CFM | 4.50 | 1.50 | 11.6 Pa | 52.7 Pa | 64.3 Pa |

At 4 CFM with an 80/20 split the pressure is about 36 Pa. Use about 50–75 Pa at 4 CFM as an initial fan-selection allowance. This is not a demonstrated requirement. `1 mmH2O = 9.80665 Pa`; `1 inH2O ≈ 249.1 Pa`.

Earlier tables in the source conversation used a 1 m hose and some inconsistent rounded sink-loss values. Use the equations and tables above. Check pressure on hardware, especially if a filter is added.

### 7.5 Blower in the base, hose to the moving plate (H6, H8)

The blower sits still in the base. The light box rides the Y plate through about 180 mm. So the hose flexes on every Y move.

- **Position.** Y is open-loop. A hose that pulls or pushes the plate through its travel adds a varying load. TL-MFDIG-03 R2 already measured lost motion in X of up to 36 µm. The HW1.5 smoke run repeats the TL-MFDIG-03 mosaic check with the hose fitted (§13.4).
- **Loop.** The hose's centreline bend radius stays at 2.5 in or more through the full 180 mm travel. Route it as a rolling loop whose bend travels along the hose, not a loop that is bent and unbent at one place. Check it at both ends of travel before choosing the length. A rolling loop over 180 mm adds about 90 mm of hose to the 12–18 in estimate.
- **Mounting.** Mount the blower on compliant isolators in the base, away from the column. Keep its vibration out of the frame that carries the camera.
- **Inlet air.** The base may also hold the motion controller and the buck. Draw the blower's air from outside the base, or measure the inlet temperature after the blower (H9), so their heat isn't counted as the room's.

## 8. Blower choice and noise

A variable-speed 9733 centrifugal blower is preferred for the prototype, for flexibility. A high-performance 5015 may be enough, especially if the thermal target can be met at 2–3 CFM. A size code alone does not specify fan performance.

- Select by the manufacturer's pressure-flow (P–Q) curve, supply voltage, speed-control method and acoustic data. Maximum static pressure and free-air CFM are opposite ends of the curve. They are not simultaneous ratings.
- Representative 5015 options discussed were Sunon variants, nominally about 2.6–5.4 free-air CFM and 45–242 Pa shutoff pressure across different models. Delta BFB1012-series 97 × 94 × 33 mm blowers were discussed as 9733-size examples. Exact suffixes and rated values were not consistently identified. Do not use these examples as procurement specifications without the manufacturer datasheet.
- One illustrative blower with 222 Pa full-speed shutoff pressure was used for the affinity-law calculations. At 50 % and 60 % RPM its theoretical shutoff is 55.5 Pa and 79.9 Pa. These are not available pressure at 4 CFM.
- Fan affinity approximations at similar flow points: `q ∝ N`, pressure `∝ N²`, aerodynamic power `∝ N³`. For a speed fraction `s`, scale the full-speed curve as `P_s(q) ≈ s² P_full(q/s)` and intersect it with the system curve. PWM duty need not equal RPM fraction.
- Start testing at 50–60 % of rated RPM on a suitable 9733, then reduce speed to find the quietest stable point. Confirm startup, minimum controllable RPM and restart behaviour. Use a tachometer and PWM control where available, compliant isolation mounts and a smooth outlet transition. Keep blower vibration away from the optical frame.
- Measure inlet air **after the blower**. Motor losses can heat the cooling air. At 4 CFM, each watt put into the air upstream raises it by about 0.45 °C. Blower electrical power is not necessarily all heat delivered to that air.
- The source proposed keeping the blower at a fixed speed through autofocus and digitization. **Allen's decision (H4):** the setpoint control of DN-MFDIG-16 §9.3 stands, once test A shows that cavity pressure doesn't move focus. Once settled, the controller changes the level slowly: at most once every 2 s, and only by 8 levels or more (placeholders). Test A measures the focus change over the blower's whole range, so it also bounds the effect of those small changes.
- **Blower wiring (H11).** The 9733 takes 12 V after the master switch and ahead of the relay. The Pi drives PWM and reads tach through a 3.3 V compatible interface. Verify actual RPM with PWM released and through a relay drop. Full cooling on loss of control remains a requirement to test.
- **Choose the 9733 by its datasheet,** with a P–Q curve, PWM control and a tach output. The supervisor's `min_level` and kick are measured on the part bought (`handoff-supervisor.md` Part 2 step 1).

## 9. Metering the optical cavity and limiting pressure

### 9.1 Inlet slot

`q = Cd A sqrt(2 DeltaP/rho)`, with `Cd ≈ 0.62` assumed, `q` in m³/s and `A` in m².

| Cavity share at 4 CFM | Flow | Branch pressure | Idealized inlet opening |
|---:|---:|---:|---:|
| 20 % | 0.8 CFM | about 30.8 Pa | about 84 mm² |
| 25 % | 1 CFM | about 27.9 Pa | about 111 mm² (about 115 mm² with 2 Pa cavity pressure) |

These assume negligible exhaust and cavity losses. Narrow slots may have a different discharge coefficient.

- Use adjustable, distributed inlet slots, not a single jet.
- The earlier proposal was 4 slots of 20 mm × 1 mm, 80 mm² in all. That suits a start near 20 %. The 25 % target needs about 110–120 mm².
- Provide adjustment from about 0 to 200 mm² if up to about 40 % cavity flow is to be tested.
- Round the slot edges. Avoid visible light leakage and direct glare to the camera.

### 9.2 Exhaust and cavity pressure

- Exhaust the cavity separately, through distributed openings with little restriction.
- The target cavity static pressure is about 1–3 Pa above ambient. There is no need to hold a large pressure.
- An exhaust area of 300–500 mm² was proposed. At 1 CFM and `Cd` 0.62, the idealized exhaust pressure is about 3.8 Pa at 300 mm² and about 1.4 Pa at 500 mm². Prefer about 400–500 mm² or more, especially for higher cavity flow.
- Light baffles or filters can change the effective area a lot.
- Perimeter clearance may leak some air, but it should not be the only designed exhaust path.
- Do not equate the inlet plenum pressure (about 28 Pa) with the cavity static pressure, if the metering inlet and free exhaust work as intended.

### 9.3 Pressure on the acrylic

A free-resting 3 mm PMMA sheet weighs about 35 Pa per unit area (density about 1190 kg/m³). Local pressure can affect bowing well below that. At high enough pressure it can lift a lightly retained sheet.

A simply supported beam-strip approximation across a 108 mm span is `delta ≈ 5 p L⁴/(32 E t³)`, with `E` about 3.3 GPa and `t` = 3 mm:

| Differential pressure | Midspan deflection |
|---:|---:|
| 1 Pa | 0.24 µm |
| 5 Pa | 1.2 µm |
| 10 Pa | 2.4 µm |
| 30 Pa | 7.2 µm |
| 50 Pa | 11.9 µm |

A four-edge-supported rectangular plate may deflect less. Imperfect supports, fiche loading, gravity sag and the local pressure distribution all matter. Confirm by experiment with fan-on and fan-off optical Z tests, or with a displacement measurement.

## 10. Acrylic diffuser: temperature, expansion and flatness

### 10.1 Assumed properties

Typical values, not certified grade data. The white diffuser's grade, optical absorption and emissivity are not known.

| Property | PMMA | 5052 aluminium |
|---|---|---|
| Thermal conductivity | 0.19 W/m·K | about 138 W/m·K |
| CTE | 70 µm/m·K | about 23.8 µm/m·K |
| Density | 1190 kg/m³ | |
| Specific heat | about 1470 J/kg·K | |
| Modulus | about 3.3 GPa | |

6061 conducts about 167 W/m·K but forms less well. At this power and coverage the alloy is unlikely to dominate.

For an illustrative 108 × 150 × 3 mm diffuser: area 0.0162 m², mass about 57.8 g, heat capacity about 85 J/K, and through-thickness resistance `R = t/(k A) ≈ 0.975 K/W`. The real diffuser length and unsupported dimensions are not confirmed. The 2 mm ledge would cut the unsupported 108 mm width to about 104 mm if present on both sides. The 108 mm span used here is a conservative illustration.

Assuming a room-side convection and radiation coefficient of 8–12 W/m²K, the room-side resistance is about 5.1–7.7 K/W over the full area. This ignores spatial heating and the fiche's effect on the room-facing boundary.

### 10.2 Uniform expansion

`DeltaL = CTE × L × DeltaT`

| Mean acrylic temperature rise | 3 mm thickness growth | 108 mm width growth | 150 mm length growth |
|---:|---:|---:|---:|
| 1 °C | 0.21 µm | 7.56 µm | 10.5 µm |
| 3 °C | 0.63 µm | 22.7 µm | 31.5 µm |
| 5 °C | 1.05 µm | 37.8 µm | 52.5 µm |
| 10 °C | 2.10 µm | 75.6 µm | 105 µm |
| 15 °C | 3.15 µm | 113.4 µm | 157.5 µm |

Thickness growth is small. The larger effects are changes in support height, thermally induced curvature, in-plane restraint, creep and existing flatness. Acrylic against aluminium over 150 mm at a common 10 °C rise differs by about 69 µm. The 0.5 mm lateral clearance is ample for that, subject to tolerances, moisture expansion and the retention scheme.

### 10.3 Through-thickness gradient and bow

For ideal free curvature under a linear, uniform gradient:

- `curvature = alpha × DeltaT_faces / t`
- `midspan bow ≈ alpha × L² × DeltaT_faces/(8t)`

| Face-to-face temperature difference | Bow over 108 mm | Bow over 150 mm |
|---:|---:|---:|
| 0.05 °C | 1.7 µm | 3.3 µm |
| 0.10 °C | 3.4 µm | 6.6 µm |
| 0.15 °C | 5.1 µm | 9.8 µm |
| 0.25 °C | 8.5 µm | 16.4 µm |
| 0.50 °C | 17.0 µm | 32.8 µm |
| 1.00 °C | 34.0 µm | 65.6 µm |

For uniform conduction through the full illustrative area, `DeltaT_faces ≈ 0.975 × Q_through [W]`. A 0.15 W through-thickness flow gives about 0.146 °C between faces and about 5 µm of ideal bow over 108 mm. At 0.5 W the values are about 0.49 °C and about 17 µm.

**Limits of this model.** Free-curvature estimates are not a four-edge-supported plate solution. They ignore constraints, anisotropy, gravity sag, fiche contact, non-uniform optical absorption within the material and edge conduction. Heat absorbed in the volume of the diffuser is not the same as heat conducted through its full thickness. Treat the numbers as sensitivities, not proof of a given deformation. Direct displacement and autofocus measurements decide.

### 10.4 Housing height and drift after autofocus

A 30 mm aluminium support with a 10 °C uniform rise grows about 7.1 µm. For a printed housing with an illustrative CTE of 65 µm/m·K, the same rise gives about 19.5 µm. The printed material, orientation, wall temperatures and constraint geometry are unknown.

Keep the diffuser ledge on the relatively cool housing, independent of the warm carrier. If the carrier conducts appreciable heat into the housing at its mounts, consider thermal isolation there. A separate glass sheet would not remove housing growth if it shared the same expanding support.

For changes **after autofocus**, with the 108 mm span, 3 mm acrylic and 30 mm support height:

- Acrylic thickness drift [µm] ≈ `0.21 × change in mean acrylic temperature [K]`.
- Free thermal bow change [µm] ≈ `34.0 × change in face-to-face gradient [K]`.
- Housing height change [µm] ≈ `CTE_housing [µm/m·K] × support height [mm] × change in housing temperature [K] / 1000`.

Example: 0.5 °C mean acrylic change, 0.05 °C gradient change, 0.5 °C housing change and 65 µm/m·K housing CTE give 0.105 + 1.70 + 0.975 ≈ 2.78 µm. This is a sum of magnitudes. It is not a guaranteed upper bound on system drift.

### 10.5 The glass hold-down (H7)

The fiche lies between the acrylic and a loose glass sheet about 2 mm thick. The fiche's underside rests on the acrylic, so the acrylic's top face still sets the focal plane.

- **The glass covers the acrylic's top face.** It slows heat loss from that face, so the acrylic runs a little warmer and its face-to-face gradient is smaller. §10.1's room-side coefficient doesn't apply as written. Take every diffuser measurement with the glass and a fiche in place.
- **The glass adds heat capacity:** for a 108 × 150 × 2 mm soda-lime sheet, about 81 g and about 68 J/K, close to the acrylic's 85 J/K. It lengthens the warm-up's slow tail. DN-MFDIG-16's 300 s hold in band allows for parts that warm more slowly than the LED plate. Check that it is long enough with the glass on.
- **The glass's weight,** about 50 Pa over its area, presses the fiche flat. That is more than the cavity pressure the design aims for (1–3 Pa, §9.2).

### 10.6 Provisional thermal objectives

These are goals, not gates. HW1's measured drift is already inside the focus tolerance (§12.3).

- Diffuser mean rise of 2–5 °C or less above room.
- Face-to-face gradient of 0.1–0.15 °C or less, if practical.
- Stable gradients and housing temperatures after autofocus.

The warm-up means a repeatable steady-state curvature may be compensated by the spatial focus calibration. A single autofocus measurement cannot correct arbitrary curvature across a fiche.

## 11. Cavity lining and illumination geometry

### 11.1 Foil lining

The operator intends to line the cavity with shiny aluminium duct tape. Possible gains: lower long-wave emissivity on covered surfaces, less visible-light absorption by the housing walls, and possibly less LED drive for a given exposure. Representative emissivities discussed: high-emissivity non-metal about 0.9, aluminium sheet about 0.12, bright aluminium foil about 0.05. The real tape finish, oxidation and geometry matter.

Illustrative radiation: `Qrad ≈ epsilon_eff × sigma × A × (T_hot⁴ − T_cool⁴)`, with temperatures in kelvin. For 60 × 120 mm at 35 °C facing 28 °C with a view factor of 1, the blackbody difference is about 0.32 W. With effective emissivity of about 0.9 / 0.12 / 0.05 it is about 0.29 / 0.039 / 0.016 W. This is a surface-to-surface example, not the total heat into the diffuser.

- Foil does not stop the diffuser absorbing visible light. The LEDs and flex PCB stay exposed.
- Apply foil to the cavity side and end walls, and to exposed areas between strips where it is electrically safe.
- Keep foil off solder pads, contacts and conductors. Avoid wrinkles, loose foil, adhesive failure, and intrusion into the airflow or mounting datums.
- Foil may raise light recycling, and so diffuser absorption, if the LED drive stays fixed.
- A specular lining may produce non-uniform reflection patterns.
- Check exposure and flat-field uniformity before and after lining. Reduce LED brightness if that is acceptable.

### 11.2 Illumination geometry

The nominal LED viewing angle is 120° (half intensity at ±60°). At gap `h`, the geometric projection of the half-intensity cone has diameter `2h tan(60°)`:

- Existing 9 mm gap: about 31.2 mm.
- Proposed 14 mm gap: about 48.5 mm.
- At 16.5 mm pitch, `h/pitch` rises from 0.55 to 0.85. This compares at equal pitch.

These are projected angular-intensity footprints. They are not half-irradiance diameters on the diffuser plane. Distance and cosine factors cut off-axis irradiance further. The wider gap helps overlap. A finite 4-row array, edge falloff, scattering in the white acrylic and foil reflections decide the real uniformity. Check with flat-field images at the intended camera settings. The 4-row array spans only about 49.5 mm centre to centre across a 108 mm diffuser, so check the edge brightness with particular care.

## 12. Imaging stack and focus tolerance

### 12.1 Inputs: measured on HW1

The source worked from estimates. The record has measurements, which replace them:

| Quantity | Value | Source |
|---|---|---|
| Image scale | X 554.4 px/mm (1.804 µm/px), Y 542.8 px/mm (1.842 µm/px) | [TL-MFDIG-03](TL-MFDIG-03.md) R2 mosaic; [DN-MFDIG-16](DN-MFDIG-16.md) §6 |
| Field of view | 7.32 × 5.60 mm | From the scale |
| Magnification | about 0.86× in X and 0.84× in Y, from 1.55 µm pixels | From the scale |
| Tilt of the focal surface | X +354 µm, Y +51 µm over 81.6 × 131.8 mm | TL-MFDIG-03 R2. The source's "up to 0.75 mm" came from an earlier audit, before this measurement |
| 90 % focus depth | 150–198 µm, at 16 periods and P128 | TL-MFDIG-03 R2 |
| Focus tolerance | 75 µm, half the smallest 90 % depth | DN-MFDIG-16 §6.4; `job.focus_tolerance_mm` |
| Drift once warm | at most 34 µm in 10 minutes; re-homes moved focus 9 and 12 µm | DN-MFDIG-16 §6.4 |
| Cold to warm | about 0.11 mm, partly warming and partly a restart and home | DN-MFDIG-16 §6.4 |
| Scan area | the HW1 frame area, about 86 × 136 mm, 13 × 27 = 351 tiles; the whole fiche is 105 × 148 mm | DN-MFDIG-16 §7 |

The lens is a fixed-aperture CS-mount zoom microscope lens. Its NA is not measured. It shows lateral chromatic aberration and soft corners. [TP-MFDIG-06](TP-MFDIG-06.md) calibrates the optical stack and has not been run.

### 12.2 Formulas, with a correction to the supplied notes

- For a marked f-number `N`, with a symmetric lens and unit pupil magnification, `N_eff ≈ N(1 + M)`. Macro lenses may need a pupil-magnification correction.
- For **object-side** NA, the paraxial image-side working f-number is `N_eff ≈ M/(2 NA_object)`. The supplied notes had `1/(2 NA_object M)`. The handoff corrects it, and the table below uses the corrected form.
- At 550 nm, the ideal incoherent object-side diffraction cutoff is `2 NA_object/lambda`.
- Real lens MTF, illumination coherence, sensor sampling and Bayer processing also affect resolution.

| Assumed object-side NA | 0.03 | 0.045 | 0.06 |
|---|---:|---:|---:|
| Effective image-side f-number at 0.87× | f/14.5 | f/9.7 | f/7.3 |
| Ideal incoherent cutoff | 109 lp/mm | 164 lp/mm | 218 lp/mm |
| Diffraction DOF scale, lambda/NA² | 611 µm | 272 µm | 153 µm |
| Object Z error for a one-pixel blur diameter | ±30 µm | ±20 µm | ±15 µm |
| Object Z error for a two-pixel blur diameter | ±60 µm | ±40 µm | ±30 µm |

The geometric criterion is blur diameter ≈ `2 NA_object × abs(deltaZ)` at small angles, with 1.8 µm object sampling. Diffraction DOF conventions differ (full or half range, blur or MTF criterion). The table reproduces the earlier illustrative scale and is not a measured usable focus range. The earlier f/4 marked and fixed-aperture DOF numbers used different assumptions. Do not adopt any of them as a final tolerance.

### 12.3 Provisional drift budget

**The measured depth is much wider than the table above predicts.** The table's guessed NA gives a one-pixel blur at ±15–30 µm. HW1 measured a 90 % focus depth of 150–198 µm. So either the lens's effective NA is lower than guessed, or the lens, not defocus, limits sharpness. Either way, set the budget from the measurement, not from §12.2.

Post-autofocus Z drift, against the measured 75 µm tolerance:

| Drift | Class |
|---|---|
| 20 µm or less | Preferred: under a third of the tolerance, leaving room for tilt and map residuals |
| 20–40 µm | Acceptable. HW1 today: at most 34 µm in 10 minutes once warm |
| 40–75 µm | Inside the tolerance, but little margin for map residuals |
| Over 75 µm | Fails: the focus map no longer holds |

These are proposed, not acceptance limits. TP-MFDIG-06 and the HW1.5 tests (§13.4) measure the depth again with the new light. Revise the budget if the depth changes.

Since HW1 already drifts inside the tolerance once warm, **focus drift is not the requirement that sizes the cooling.** The cooling is sized by headroom: holding the setpoint in a 28 °C room (§2.2) at the working light level, with the blower below about 60 % of full scale. Low noise and even light come next.

## 13. Prototype build and tests

### 13.1 Build configuration

1. Form the 2 mm 5052 carrier to fit the measured 60 mm sink and strip widths. Keep the LED array and fin length aligned. Check the whole vertical stack in CAD before fabrication.
2. Attach strips and sink with thin, known thermal interfaces where possible. Keep carrier mounting separate from the diffuser ledge.
3. Fit the 1.5 in ID hose (12–18 in, U-bend) and a smooth fan outlet adapter or round-to-rectangular plenum. Do not blow directly onto the acrylic.
4. Use a speed-controlled 9733 with measured or manufacturer P–Q data. Start at 50–60 % of rated RPM if supported, not an assumed PWM duty.
5. Fit a distributed, adjustable cavity metering inlet, starting at about 110–120 mm² and about 25 % branch flow, with a low-restriction separate exhaust (about 400–500 mm² or more). Close gross sink bypass. Leave the bend-radius gaps at first.
6. Install the acrylic on the existing perimeter ledge and clearance, independent of the LED carrier. Line the cavity with shiny foil as planned. Keep electrical insulation and the optical datum intact.

### 13.2 Instrumentation

- LED 5 V supply voltage and current at the full specified green and white command, and with the LEDs off. Log actual power. Record brightness and exposure.
- Fan RPM, duty, voltage and current. Record noise at a repeatable distance and mounting if practical.
- Room ambient and post-blower inlet air temperatures. Cavity air and separate exhaust temperatures if accessible.
- Centre and downstream LED solder-pad temperatures; carrier and sink base; housing near the diffuser support; diffuser centre and downstream or edge. Fine contact sensors are preferred for acrylic gradient work. IR readings on shiny foil are unreliable without an emissivity correction. The face-to-face gradient target is demanding for typical sensor accuracy, so calibrate matched sensors or prioritize direct deflection measurement.
- Differential pressure: blower or plenum against ambient, and cavity against ambient. A 0–500 Pa sensor suits system pressure. A separate, more sensitive low-range sensor suits the 1–3 Pa cavity target. Measure delivered CFM or a calibrated exhaust flow. Small-duct velocity readings may need a flow fixture.
- Focal-plane drift: an independent low-force indicator (about 1 µm resolution if available), or autofocus best-Z with repeatable stage positioning. Indicator contact force may deflect the acrylic, so prefer an optical method if it is repeatable. Measure at the centre and at corners or representative scan positions.

### 13.3 Baseline on the existing light box

At a stationary fiche location, start cold and run the existing warm-up at the actual operating LED and fan settings. Repeat identical autofocus sweeps. Log time, temperatures, best-focus Z, peak sharpness and the sharpness-versus-Z curve. Repeat at several positions or corners, to tell uniform drift from changing curvature or tilt. This gives the temperature-to-Z sensitivity, the warm-up duration and the practical focus tolerance.

**Do these on HW1 before the teardown.** They can't be repeated afterwards:

1. The 12 V current into the case light at P128 and P255 (§3).
2. A raw flat field of the clear glass and diffuser at the corners and centre of the frame area, at the TL-MFDIG-03 R2 camera settings. It is the before-picture for uniformity.
3. A rule measurement of the strip pitch in X and Y, and of the LED-to-diffuser gap (BL-02).
4. The TP-MFDIG-06 baseline, which covers the optics.

### 13.4 Test matrix for the new prototype

Use the same fiche, camera settings, sharpness metric, ambient conditions and Z-step protocol for every build. Measure a blank flat field and real fiche detail. Hold each state to equilibrium for steady-state comparisons.

| Test | Fan actual RPM fraction | Cavity flow share | Purpose |
|---|---:|---:|---|
| A | Off and on, LEDs off | Initial setting | Pressure and vibration-only Z change |
| B | 60 % | 0 % | Heatsink-only baseline |
| C | 60 % | 10 % | First cavity benefit |
| D | 60 % | 25 % | Nominal candidate |
| E | 60 % | 40 % | Trade-off against sink cooling |
| F | 50 % | Best share | Noise reduction |
| G | 40 % | Best share | Lower airflow |
| H | 30 %, if stable | Best share | Find the minimum speed; watch temperatures |

Test A decides H4: if switching the blower between off and full moves best focus by less than about 5 µm at the centre, the setpoint control stands without change.

**Checks specific to HW1.5,** before the test matrix:

- **Supply and cooling.** Run the electrical checks in TP-08 first. Measure actual strip current, loaded rails and temperature. Verify that opening the relay removes LED power with USB and data connected while blower rotation continues.
- **Light-off.** Test the chosen watchdog separately from the relay cutoff. Confirm a dark restart and record the measured delay against the configured timeout.
- **Headroom.** With the glass and a fiche in place, light at the design case and blower at full: the TH0 equilibrium, with the room temperature recorded. Extrapolate to a 28 °C room. The setpoint must sit above it (§2.2).
- **Hose.** The TL-MFDIG-03 R2 mosaic repeatability check with the hose fitted, and the plate driven through its full 180 mm (§7.5).
- **Uniformity.** A raw flat field at the corners and centre of the 86 × 136 mm frame area, at the operating light. The corners are about 18 mm beyond the outermost LED rows on both axes, so check them first. Compare with the HW1 flat field from §13.3.

The flow shares are targets, not shutter positions. Measure the branch flows, or infer them with a calibrated restriction. Changing the slot changes total system flow. Do not run at unsafe temperatures or below the blower's stable range. Hold the operating settings constant during image collection.

For each run record: LED power, fan speed, total and branch airflow, plenum and cavity pressure, ambient and post-blower inlet temperatures, all relevant surface temperatures, best Z at representative positions, peak sharpness, flat-field uniformity, time to stabilize and noise. Compare thermal and optical results at equal camera exposure or usable illumination where appropriate.

Suggested data header:

```csv
timestamp,configuration,led_voltage_V,led_current_A,green_cmd,white_cmd,fan_duty_pct,fan_rpm,flow_total_cfm,flow_sink_cfm,flow_cavity_cfm,plenum_Pa,cavity_Pa,ambient_C,inlet_C,led_pad_center_C,led_pad_downstream_C,plate_C,sink_C,housing_ledge_C,diffuser_center_C,diffuser_edge_C,focus_x_mm,focus_y_mm,best_z_um,sharpness_peak,exposure_us,noise_dBA,notes
```

### 13.5 Warm-up and operating sequence

Keep the warm-up before autofocus. The source proposes evaluating a stability-based exit instead of relying only on a fixed duration or an absolute temperature. Suggested start: diffuser and housing temperature slopes under 0.05 °C/min over a 3–5 min window, checked against the best-Z drift over the whole scan. This criterion is provisional. Sensor resolution and slow thermal modes may need a longer window. Warm up at the same LED brightness, blower RPM, fiche loading and geometry used for scanning.

1. Set the final operating LED drive and blower speed.
2. Warm up. Confirm thermal and optical stability.
3. Run autofocus and the four-corner or other spatial focus calibration the digitizer uses.
4. Digitize at constant lighting and blower settings. Watch temperature and focus drift.
5. Recheck between fiche as needed. Adjust the cooling or repeat the calibration if measured stability exceeds the validated threshold.

A stable diffuser at 35 °C may do better than a cooler one that is still changing. Near-ambient operation is still preferred, to reduce long-term creep, gradients, housing growth and warm-up time. The provisional target is the §12.3 budget against the measured 75 µm tolerance, validated with the actual sharpness metric. Set the threshold for rejecting or repeating a scan from measurement.

### 13.6 Registration of the tests

[TP-MFDIG-08](TP-MFDIG-08.md) and [TL-MFDIG-08](TL-MFDIG-08.md) cover HW1.5 power, light-off and cooling. The wider thermal and optical matrix in §13.4 still needs detailed procedures before those runs. TP/TL-07 is earmarked for the [panel](DN-MFDIG-17.md).

## 14. Differences from earlier notes, and their disposition

Document control listed rows 1–10 on 2026-12-14. The architect added rows 11–13 and the dispositions on 2026-12-16, from Allen's answers (§2.1). "Stands" means the earlier note is unchanged. Changes to earlier notes are made in those notes, not here.

| # | Topic | Earlier note | This note | Disposition, 2026-12-16 |
|---|---|---|---|---|
| 1 | LED gap against pitch | [DN-MFDIG-15](DN-MFDIG-15.md): gap at least one pitch (1:1 rule) | 14 mm gap at 16.5 mm pitch, `h/pitch` 0.85 | Build at 14 mm. The flat field at the frame-area corners decides (§13.4). The plate can be swapped (H3). DN-15's rule stands as guidance. |
| 2 | Cavity lining | DN-15: white reflective material | Shiny aluminium foil tape, Allen's choice | Build with foil. Compare flat fields before and after lining. White stays the fallback. |
| 3 | Diffuser layers | DN-15: a second diffuser layer | One 3 mm white acrylic, with glass on top (H7) | One layer first. A second layer is the fallback if the flat field fails. |
| 4 | LED array and lit area | DN-15: candidate A, a moving SK6812 patch, against candidate B, a constant-current panel | 28 pixels, 4 strips of 7, 16.5 mm pitch | The 28-pixel array is the HW1.5 design and the heat design case (H2, H3). DN-15's choice of the light stays open. A finer-pitch patch would go on a new plate. |
| 5 | LED power | DN-15: about 0.1 W per lit channel | 3.5 W electrical for the design case | Both are estimates. Measure on HW1.5 (§13.4). |
| 6 | Blower control | [DN-MFDIG-16](DN-MFDIG-16.md) §9.3: TH0 setpoint, PI | Source: fixed speed during imaging | DN-16 §9.3 stands, subject to test A (H4). |
| 7 | Temperature input | DN-16 §9.2: the TH0 thermistor, read by Marlin | Not stated by the source | A Pi-side digital sensor on the LED plate is proposed as TH0 (H9). Mount it on the carrier between the two middle strips, at mid-length. An optional second sensor reads inlet air. The hat is one possible interface. |
| 8 | Warm-up exit | DN-16 §6.4: TH0 in band for `settle_s` | Source: diffuser and housing slopes under 0.05 °C/min | DN-16 §6.4 stands. The slope rule is evaluated in the tests with a diffuser sensor. It is not adopted. |
| 9 | Focus drift | DN-16 §6.4: at most 34 µm in 10 min once warm; tolerance 75 µm | Source: 10 µm preferred | Resolved: §12.3 now sets the budget against the measured 75 µm. |
| 10 | Existing box | DN-15: 81 LEDs at 25 mm pitch, from a research brief | Nine strips, about 9 mm gap | Resolved by Allen (§3): nine 12 V strips of nine, about 25 mm in Y and 10 mm in X, gap about 9 mm. DN-15 now records the two pitches. BL-02 measures. |
| 11 | LED supply | DN-15 places the light behind the relay | H11 supersedes H5. SKR NeoPixel power with VBUS open | Verify the selected 5 V source in TP-08. Independent thermal cutoff still open. |
| 12 | LED data path | DN-15 L1: Pi SPI or the SKR NeoPixel header | Not covered by the source | Proposed in DN-19: a hat with a microcontroller, on I²C or SPI. |
| 13 | Panel serial | [DN-MFDIG-17](DN-MFDIG-17.md) §§2, 4.3, revised 2026-12-16 | Original Select Mini V2 panel | DN-19 reserves the Pi UART on the proposed hat. Verify the display revision, supply, pinout and signal levels before finalizing the connector. |

DN-16 §9 distinguishes the proposed wiring from HW1. DN-15 stays the place where the light is chosen.

## 15. Open questions

| # | Question | Status |
|---|---|---|
| 1 | Vertical envelope: the original 27 mm against a stack of at least 31.1 mm before floor and clearance. Is 102 mm the internal width and 108 mm the diffuser's overall width? Final length and support height? | Open. Settle in CAD. |
| 2 | LED strip: exact SKU, width and current; what "full brightness" commands; measured supply power | Open. Measure on arrival. |
| 3 | Heatsink: base and fin dimensions, adhesive thermal resistance, fit at the chosen bend radius | Open. |
| 4 | Blower: a 12 V 9733 with a P–Q curve, PWM input and tach output; the existing 5015's SKU for comparison | Open. |
| 5 | Housing: printed material, support geometry, isolation from the carrier, the meaning of the 0.5 mm clearance, retention. The new printed base for the blower | Open. |
| 6 | Diffuser: size, grade, transmission, absorption, flatness; edge light with the foil | Open. |
| 7 | Operating conditions: room range | Answered: 15–28 °C (§2.2). Noise limit and exhaust recirculation still open. |
| 8 | Flow: resistance, split, cavity pressure, fan heat and vibration | Open. Measure. |
| 9 | Optics: magnification, depth of field, drift | Answered from the record (§12.1). TP-MFDIG-06 measures again. |
| 10 | Hose: length and rolling-loop routing for 180 mm of travel; drag on Y | Open. Check at both ends of travel (§7.5). |
| 11 | Light at the frame-area corners with the 4 × 7 array | Open. First HW1.5 flat-field check (§13.4). |
| 12 | Regulator capacity and independent thermal cutoff | Relay placement settled (H11). Test the onboard source in TP-08. Allen decides on the cutoff. |

Answered since the first draft: the hardware revision (H1), the sensor behind the 40 °C baseline (TH0, taped to the LEDs), the new sensor location (H9), the glass (H7) and the Y travel (H8).

## 16. Evidence status and cautions

This note consolidates a conversation. It is not a CFD or FEA model and not a verified thermal design. No bench measurements have been made.

- User-supplied geometry and baseline observations are kept apart from values the assistant proposed, as far as the source allows.
- The datasheet page references and the hose and heatsink screenshot details rest on supplied materials. The PDFs and screenshots are not embedded here. Keep the original attachments with the project.
- The source conversation cited external references for fan curves, material properties, duct flow, emissivity and microscopy. They were not reopened for the handoff. The property and fan examples stay as preliminary engineering inputs. Verify the manufacturer's data for the exact parts bought.
- The pressure calculations use the short 1.5 in hose and the 75/25 split, not the earlier 1 m hose or mismatched tables.
- Document control recomputed the handoff's arithmetic on 2026-12-14: LED budget, bulk air rise, hose and system pressure, orifice areas, deflection, bow, expansion, radiation, stack height and the optical table. The values agree to the stated rounding. The script was not kept. This checks the arithmetic, not the assumptions behind it.

## 17. Source and revisions

**Source:** the handoff "Microfiche Digitizer — Light Box Thermal / Optical Design Handoff", dated 2026-12-14, supplied by the operator. Kept outside the repository, per AGENTS.md, at `~/Documents/mfdig/handoffs/handoff-lightbox-thermal-optical.md`. SHA-256 `2fdd6fc8d8b6e925c86d866ad354bb5c23b010eedc12ac888d46e815a191dd0f`.

**Related:** [DN-MFDIG-15](DN-MFDIG-15.md) (illumination), [DN-MFDIG-16](DN-MFDIG-16.md) §§6.4 and 9 (warm-up and node supervision), [TL-MFDIG-05](TL-MFDIG-05.md) R1 (blower on HW1), [TP-MFDIG-06](TP-MFDIG-06.md) (optical stack calibration).

**Revisions**

- 2026-12-14: first draft, consolidated from the handoff by document control.
- 2026-12-16: architect's revision from Allen's answers to the review of 2026-12-15 and 2026-12-16. Added: §2.1 decisions H1–H10, §2.2 room temperature, §4.3 the 5 V buck, §7.5 blower in the base and the hose, §10.5 the glass, the pre-teardown and HW1.5 checks in §13. Replaced: §3's description of the HW1 box and its power comparison; §12.1 with measured optics; §12.3's drift budget, now against the measured 75 µm tolerance. §14 now gives a disposition for each difference, and §15 is updated. The room statistics come from Allen's basement sensor export (17,750 readings, 2024-11-27 to 2026-12-16), summarized by the architect; the export is not kept in the repository.
- 2026-12-16. Allen clarified the intact HW1 build and isolated VBUS. H11 supersedes H5 for HW1.5 LED and blower wiring. Updated the supply estimates and checks in §§4.3, 13 and 14.
