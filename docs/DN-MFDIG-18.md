# DN-MFDIG-18 — Light box redesign: LED power, forced-air cooling, diffuser stability and optical geometry

**Status:** Draft, 2026-12-14. A preliminary engineering design, consolidated from the operator's light-box handoff (§17). Nothing is built, measured or qualified. §2 marks which inputs the operator specified. Every other number is an estimate or an assumption.

**Author:** Claude (document control), at Allen's request, from the handoff dated 2026-12-14. Not yet reviewed by the architect. §14 lists where this note differs from earlier notes. Document control has not resolved those differences.

## 1. Purpose and scope

Redesign the illumination module of the digitizer's light box to give even light at full intended LED brightness, with little drift of the fiche focal plane and little blower noise.

The handoff does not name a hardware revision. It describes the existing box as the starting point (§3). The HW1.5 rebuild listed in the architect brief (`.AGENTS/roles/architect.md`) has a 9733 blower, RGBW strips on aluminium and a wider LED gap, which match this design. No registered document says so yet.

The 3 mm white acrylic diffuser is also the surface the fiche rests on. Its top face is open to room air. Thermal expansion of the housing, bowing of the acrylic and air pressure on it can each change the object-to-lens distance at the magnification used.

The scan process warms the box and then autofocuses. So the requirement is repeatable flatness and little change in focal-plane height **after** autofocus. It is not zero expansion from a cold start. A diffuser near room temperature is still wanted. A separate glass support with an air gap is to be avoided if the acrylic-only arrangement can be validated.

This note covers the LED budget (§4), the mechanical layout (§5), heatsink and airflow (§6), hose and pressure (§7), the blower (§8), cavity metering (§9), the acrylic (§10), lining and illumination geometry (§11), focus tolerance (§12) and the prototype test plan (§13).

Out of scope: the LED data path and control ([DN-MFDIG-15](DN-MFDIG-15.md) L1), changes to the node supervisor, and the processing server. See §14 for how this design meets the supervisor.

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
| Post-autofocus Z drift | 10 µm or less, preferably, subject to measured optical tolerance | Provisional target |

## 3. Existing hardware and baseline, as reported

- Nine LED strips are mounted directly to the bottom of a printed housing. No dedicated heatsink was reported.
- The gap between the LEDs and the diffuser is about 9 mm.
- A 5015 radial blower needs about 70 % duty cycle to hold 40 °C with the LEDs at half brightness. A 70 % PWM duty cycle does not establish fan RPM, CFM or static pressure.
- The handoff assumed the 40 °C was the diffuser or light-box temperature and asked for the sensor location to be confirmed. The record answers this: TH0 is taped to the LEDs and reads the light bed, not the diffuser or fiche ([DN-MFDIG-16](DN-MFDIG-16.md) §9.2, [TL-MFDIG-04](TL-MFDIG-04.md) R1). [TL-MFDIG-05](TL-MFDIG-05.md) R1 held TH0 at 40 °C with the blower at 170–178 of 255, about 67–70 %.
- The current process warms the box before autofocus. The handoff describes this as warming the acrylic to a steady temperature. [DN-MFDIG-16](DN-MFDIG-16.md) §6.4 ends the warm-up when TH0 holds its setpoint.
- The current diffuser perimeter support and lateral clearance are kept.

If the old and new strips have the same length, LEDs per strip, channel configuration and current per active channel, the ratio of LED-channel drive power is `(4 × 100 %)/(9 × 50 %) = 0.889`. That is about 11 % lower in the new design. The comparison leaves out the drop in quiescent IC current, and it is invalid if the strips differ. The larger gain is expected from the new heat-extraction path.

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
| Acrylic | 3.0 mm |
| LED face to diffuser underside | 14.0 mm |
| LED package | 1.6 mm |
| Flex PCB and adhesive (assumed) | 0.3 mm |
| 5052 carrier | 2.0 mm |
| Sink interface (assumed) | 0.2 mm |
| Heatsink | 10.0 mm |
| **Total, before housing floor and fin-tip clearance** | **31.1 mm** |

Without the diffuser the stack is about 28.1 mm, still over the 27 mm envelope. A hard 27 mm limit cannot hold with a 14 mm optical gap and a 10 mm sink unless the geometry changes or parts are recessed. Confirm the overall height, ledge position, floor thickness and room for the round-to-rectangular inlet transition. The 1.5 in hose is 38.1 mm ID and about 47.6 mm OD.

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

## 8. Blower choice and noise

A variable-speed 9733 centrifugal blower is preferred for the prototype, for flexibility. A high-performance 5015 may be enough, especially if the thermal target can be met at 2–3 CFM. A size code alone does not specify fan performance.

- Select by the manufacturer's pressure-flow (P–Q) curve, supply voltage, speed-control method and acoustic data. Maximum static pressure and free-air CFM are opposite ends of the curve. They are not simultaneous ratings.
- Representative 5015 options discussed were Sunon variants, nominally about 2.6–5.4 free-air CFM and 45–242 Pa shutoff pressure across different models. Delta BFB1012-series 97 × 94 × 33 mm blowers were discussed as 9733-size examples. Exact suffixes and rated values were not consistently identified. Do not use these examples as procurement specifications without the manufacturer datasheet.
- One illustrative blower with 222 Pa full-speed shutoff pressure was used for the affinity-law calculations. At 50 % and 60 % RPM its theoretical shutoff is 55.5 Pa and 79.9 Pa. These are not available pressure at 4 CFM.
- Fan affinity approximations at similar flow points: `q ∝ N`, pressure `∝ N²`, aerodynamic power `∝ N³`. For a speed fraction `s`, scale the full-speed curve as `P_s(q) ≈ s² P_full(q/s)` and intersect it with the system curve. PWM duty need not equal RPM fraction.
- Start testing at 50–60 % of rated RPM on a suitable 9733, then reduce speed to find the quietest stable point. Confirm startup, minimum controllable RPM and restart behaviour. Use a tachometer and PWM control where available, compliant isolation mounts and a smooth outlet transition. Keep blower vibration away from the optical frame.
- Measure inlet air **after the blower**. Motor losses can heat the cooling air. At 4 CFM, each watt put into the air upstream raises it by about 0.45 °C. Blower electrical power is not necessarily all heat delivered to that air.
- Keep the blower at a stable speed through autofocus and digitization, to avoid changes in pressure, vibration and temperature gradients. Prefer slow supervisory changes between runs over aggressive fan control during imaging.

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

### 10.5 Provisional thermal objectives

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

### 12.1 Inputs

Project-note estimates supplied with the handoff. None was measured in the source conversation.

- Sony IMX477: 4056 × 3040 pixels, 1.55 µm pitch, active area about 6.29 × 4.71 mm.
- Fiche field of view about 7.4 × 5.3 mm. These do not match the sensor aspect ratio exactly, so they may be rounded or cropped.
- Magnification X ≈ 6.29/7.4 = 0.85×, Y ≈ 4.71/5.3 = 0.89×. Use about 0.87× and measure with a calibrated target.
- Object sampling about 1.8 µm per pixel (about 550 px/mm, about 14,000 dpi, object-side Nyquist about 274 lp/mm).
- A fixed-aperture, inexpensive CS-mount microscope lens. The effective f-number and NA are not known. An object-side NA of 0.03–0.06 was suggested in the supplied notes. It is not a measured or verified specification.
- An earlier audit reportedly estimated up to about 0.75 mm of tilt. Four-corner focus-plane calibration is relevant. Field curvature and tilt may add to edge softness. No adjustable aperture is assumed.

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

Post-autofocus Z drift:

| Drift | Class |
|---|---|
| 5 µm or less | Excellent |
| 10 µm or less | Preferred |
| 10–20 µm | Possibly acceptable |
| 20–50 µm | Needs optical validation |

This is a proposed engineering budget, not measured acceptance limits. Use measured sharpness against Z at representative fiche positions to set the allowable drift and spatial focus error. Pixel oversampling is likely at the assumed NA. Verify the lens before claiming sampling is never the limit.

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

A stable diffuser at 35 °C may do better than a cooler one that is still changing. Near-ambient operation is still preferred, to reduce long-term creep, gradients, housing growth and warm-up time. The provisional target is 10 µm or less of post-calibration drift, validated with the actual sharpness metric. Set the threshold for rejecting or repeating a scan from measurement.

### 13.6 Registration of the tests

No test plan covers §13. A TP/TL pair would be needed before bench runs. This note does not reserve a number. [DN-MFDIG-17](DN-MFDIG-17.md) also expects TP/TL-07 for its bench checks, so assign the number when the plan is created.

## 14. Differences from earlier notes

Document control lists these for the architect. None is resolved here. Where a row quotes an earlier note, that note is unchanged and still stands until the architect decides.

| # | Topic | Earlier note | This note, from the handoff |
|---|---|---|---|
| 1 | LED gap against pitch | [DN-MFDIG-15](DN-MFDIG-15.md): set the gap to at least one LED pitch (the 1:1 rule) | 14 mm gap at 16.5 mm pitch, `h/pitch` 0.85. The 1:1 rule would give 16.5 mm, 2.5 mm more |
| 2 | Cavity lining | DN-15: line the cavity with white reflective material | Shiny aluminium foil duct tape, user selected (§11.1) |
| 3 | Diffuser layers | DN-15: add a second diffuser layer, strongest scatter nearest the LEDs | One 3 mm white acrylic sheet that also carries the fiche |
| 4 | LED array and lit area | DN-15 candidate A: 144 LEDs/m strip, 6.9 mm pitch, 12 mm wide, about 9 strips. A patch of 9–12 LEDs follows the camera. If chosen, the supervisor maps tile XY to LED indices | 28 pixels, 4 strips of 7, 16.5 mm pitch, strips about 10 mm wide, all lit, green and white full. A moving patch is not mentioned. The strip SKU is not confirmed |
| 5 | LED power estimate | DN-15: about 0.1 W per lit channel; a 12-LED white patch about 1–2 W | 60 mW per channel at 12 mA; 3.5 W electrical for 28 pixels; 4 W allowance. Both are estimates (§4) |
| 6 | Blower control | [DN-MFDIG-16](DN-MFDIG-16.md) §9.3: TH0 held at a setpoint (placeholder 40 °C) by PI control. A new level is sent at most once every 2 s, and only for a change of 8 levels or more (placeholder) | Keep the blower at a stable speed through autofocus and digitization. Adjust slowly between runs (§8). The target is the diffuser at 2–5 °C above room (§10.5), not TH0 |
| 7 | TH0 in the new box | DN-16 §9.2: TH0 is taped to the LEDs. §9.3: the setpoint must be above the TH0 that full blower reaches | Where the sensor goes in the new box is not stated. Sensors named in §13.2 (LED pads, sink, ledge, diffuser) are for the prototype tests |
| 8 | Warm-up exit | DN-16 §6.4: TH0 within `settle_band_c` (placeholder 0.3 °C) of the setpoint for `settle_s` (placeholder 300 s), or `warmup_max_s` | Diffuser and housing temperature slopes under 0.05 °C/min over 3–5 min, checked against best-Z drift (§13.5). The record has no diffuser or housing sensor |
| 9 | Focus drift | DN-16 §6.4: once warm, focus moved at most 34 µm over 10 minutes on HW1 | Post-autofocus drift of 10 µm or less preferred. 20–50 µm needs optical validation (§12.3) |
| 10 | Existing box | DN-15: 81 LEDs at 25 mm pitch behind milky acrylic, to be confirmed by BL-02 | Nine strips, about 9 mm gap. BL-02 is not yet measured, so neither is confirmed |

Not covered by the handoff, and still open in the record: the LED data path (DN-15 L1); the LED supply behind the node relay and the DN-16 §9.5 cutoffs; and the white variant and CRI of the delivered strip (DN-15 L2).

If this design is adopted, DN-15 and DN-16 §9 would change. Which parts of DN-15 it supersedes is for the architect to decide.

## 15. Open questions

1. **Vertical envelope.** The original 27 mm height against a stack of at least 31.1 mm before floor and clearance. Is 102 mm the internal width and 108 mm the diffuser's overall width? What are the final length and support height? These dimensions appear only in the handoff, not elsewhere in the record.
2. **LED strip.** Exact SKU, actual width and current. Whether old and new strips are equivalent. The meaning of the full-brightness command. Measured supply power. Revisit the 4 W allowance if needed.
3. **Heatsink.** Measure the base and fin dimensions. Measure or characterize the adhesive's thermal resistance. Confirm the fit at the chosen bend radius, the clearance and the fin orientation.
4. **Blower.** Choose a 9733 SKU with a reliable P–Q curve and stable reduced-RPM control. Identify the existing 5015 SKU for a fair comparison. No purchase specification exists yet.
5. **Housing.** Printed material, dimensional stability, support geometry, thermal isolation from the carrier, the definition of the 0.5 mm lateral clearance and the retention method.
6. **Diffuser.** Actual size, grade, optical transmission, reflectance, absorption and flatness. Transmission alone does not give absorption. Measure flat field and exposure with the foil liner. Check the edge illumination.
7. **Operating conditions.** Expected ambient range, scan duration, warm-up duration, noise limit, and whether fan exhaust can recirculate into the intake. Air cooling cannot bring a surface below the inlet air temperature.
8. **Flow.** Validate flow resistance, metering split, cavity pressure, fan heat and vibration with measured curves before optimizing fan speed or downsizing.
9. **Optics.** Calibrate magnification and practical depth of field from autofocus sweeps. Find the permissible post-autofocus drift and the residual spatial curvature. Decide on glass only after these tests. [TP-MFDIG-06](TP-MFDIG-06.md) calibrates the optical stack and has not been run ([TL-MFDIG-06](TL-MFDIG-06.md)).

Answered by the record since the handoff: the sensor behind the 40 °C baseline is TH0, taped to the LEDs (§3).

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
