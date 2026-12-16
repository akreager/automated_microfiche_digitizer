# DN-MFDIG-14 — Historical HW1 Marlin Baseline, A8 Conversion and Capture-Node Operator Interface Discussion

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded where indicated; HW2 decisions recorded 2026-11-30 (status display abandoned, overview-guided tile selection adopted); other carry-forward candidates still pending  
**Recorded:** 2026-11-30  
**Source:** Claude discussion, 2026-09-30 to 2026-10-01: ingestion of the OctoPrint-era `handoff.md`, review of the operator's Marlin forks, a proposed Anet A8-clone conversion ("µ8"), overview camera, Z reference switch, fiche loading controls, local status display, lens focus motorization and node naming.  
**Repository comparison:** main `9de0169d8e184e92a849f4d360dab51a26ca16e9` (tree `953b070b302832630891a4aa178093de6dc18bd6`).

## 1. Purpose and authority

Record decisions, hardware facts and rationale from the source discussion that are not already in the repository. Like DN-MFDIG-05 to -10, this note exists to prevent re-litigating settled questions, not to set a specification or create a work order.

The discussion predates DN-MFDIG-11, -12 and -13 and the start of the purpose-built HW2 frame. Where it conflicts with them, they take precedence. In particular, the following assumptions in the discussion are superseded:

- Marlin on the motion controller for the next machine (DN-MFDIG-11: grblHAL on the SKR Pico for HW2).
- Marlin G-code as the agent protocol (`G28`, `M114`, `M117`, `M118`, `M355`, `M400`); see the motion README.
- A converted Anet A8-clone frame as the next scanner (superseded by the bespoke HW2 frame).
- A 12 V mainboard rail switched by a Pi GPIO 22 relay as a general node assumption (HW1-specific; see DN-MFDIG-13 for HW2 power).

The source distinguishes operator statements and decisions from assistant proposals. This note keeps that distinction. An assistant proposal is not adopted unless stated otherwise, and no hardware test was performed in the source discussion.

## 2. Ingested handoff summary

The OctoPrint plugin `handoff.md` was reviewed against the repository. Its content (fiche dimensions, GPIO 22 relay, `M355 S1 P16` backlight, tile resolution, overlap choices, orientation vectors, traversal strategies, autofocus parameters, four-corner leveling, prepare sequence, M400 barrier, camera-streamer handoff and the v4 plugin naming) is already preserved in DN-MFDIG-05 and DN-MFDIG-06. Nothing further is recorded from it here.

## 3. HW1 as-built motion firmware (fills a repository gap)

The repository lists HW1 firmware as "TBD". The operator stated that HW1 is a heavily modified **Monoprice Select Mini** with a **BTT SKR Mini E3 V2.0** and has **always run Marlin**, from the operator's fork `github.com/akreager/Marlin`, branch **`MPSM_Microfiche_Scanner`**.

That records the as-built state. It does not select HW1's forward firmware, which DN-MFDIG-11 leaves open. The values below were read from the branch head (`9443de2f47cc8ab019a247bcb533a5463e6b9094`, 2023-12-16) during the discussion and checked again when this note was written. They are configuration values, not calibration measurements.

| Item | Value in branch |
|---|---|
| Marlin version | 2.1.2.1 |
| Board | `BOARD_BTT_SKR_MINI_E3_V2_0`; `CUSTOM_MACHINE_NAME "Microfiche Digitizer"` |
| Serial | USB, 250000 baud |
| Printing features | `EXTRUDERS 0`, hotend and bed thermistors disabled |
| Drivers / current | TMC2209 X/Y/Z; X 500 mA, Y 500 mA, Z 600 mA RMS; 16 microsteps; StealthChop XY and Z |
| Steps/mm | X 93, Y 93, Z 1097.5 |
| Max feed / accel | X/Y 200 mm/s, Z 3 mm/s; X/Y 800 mm/s², Z 20 mm/s² |
| Configured bed / travel | X 126 mm, Y 176 mm, Z max 100 mm; all axes home to min |
| Illumination | `CASE_LIGHT_ENABLE` on pin `PC9`, default off (supports the historical `M355` backlight command) |
| Host features | `EMERGENCY_PARSER`, `AUTO_REPORT_POSITION`, `HOST_ACTION_COMMANDS`, host keepalive 2 s |
| Settings persistence | `EEPROM_SETTINGS` disabled; the compiled configuration is the source of truth |

Added 2026-12-04 from the same branch head and a local clone of it, for the light-bed heat check. The head commit is titled "add chamber thermistor and fan". The operator identified the wiring the same day, and a short probe on HW1 checked the sensor and FAN0 ([TL-MFDIG-04](TL-MFDIG-04.md)).

| Item | Value in branch, with the operator's wiring and the probe result |
|---|---|
| Light-bed sensor | `TEMP_SENSOR_CHAMBER 1` (100 kΩ NTC thermistor, Marlin table 1) on `TEMP_CHAMBER_PIN PA0`, the board's TH0 header. The operator states it is a thermistor taped to the lights. M105 reports it as `C:`, and read `C:29.61 /0.00` on 2026-12-05 UTC, so the flashed build includes it. No chamber heater pin is defined, so Marlin only reports the value. `CHAMBER_MAXTEMP 60` stops nothing, and M141 and M191 are absent. |
| Fan 0 | `FAN_PIN PC6`, the FAN0 header, switched by `M106 P0 S0-255` and `M107 P0`. It drives the blower that cools the LED light bed (operator). On HW1 the blower was off at power-up, started on `M106 P0 S255` and stopped on `M107 P0`. `CHAMBER_FAN` with `CHAMBER_FAN_INDEX 0` is set, but Marlin 2.1.2.1 runs that loop only for a heated chamber, so it never drives the fan. |
| Fan 1 | `FAN1_PIN PC7`, the FAN1 header, used as the controller fan (`USE_CONTROLLER_FAN`). It drives the motor-driver cooling fan inside the case (operator). It runs at 64 from power-up, at 128 while any stepper is enabled, and at 64 again once the steppers have been off for 60 s. No G-code sets it, because `CONTROLLER_FAN_EDITABLE` (M710) is off. |
| Other outputs | Case light on `PC9`, the HB (bed heater) MOSFET, default brightness 128 (`CASE_LIGHT_DEFAULT_BRIGHTNESS`, shown as 50 % on the TFT). The HE (hotend heater) MOSFET, `PC8`, is unassigned. |
| Flashed build | M115 reports a compile time of Dec 16 2023 22:16:45, 17 minutes before that commit, at 22:33:35. M115 cannot show whether the build includes the thermistor and fan changes, because `Cap:CHAMBER_TEMPERATURE` reports a heated chamber only. The M105 reply above shows that it does. |

Assistant observations, not verified on hardware:

- The Z steps/mm value is not a standard lead-screw figure. Confirm that it was measured before treating it as calibrated.
- The configured X travel (126 mm) is shorter than the 148 mm fiche width, but Y (176 mm) is longer. On HW1 the long fiche axis can only lie along Y. Configured bed size does not guarantee usable camera travel.
- If HW1 stays on Marlin, `EMERGENCY_PARSER` is what lets feed hold and abort take effect immediately instead of waiting in the queue.

**Disposition:** As-built record only. The DN-MFDIG-11 HW1 "TBD" stands. Per `hardware/notes/README.md`, do not transfer these values to HW2.

## 4. Anet A8-clone conversion ("µ8") — superseded

**Superseded by the purpose-built HW2 frame.** The conversion is recorded to explain the later decisions.

Operator statements:

- Considered repurposing an Anet A8 clone, named "The Deuce" (Marlin branch `The_Deuce_Stable`, Marlin 2.1.2.5, previously on an SKR 1.3 now used in another printer), to get more room for scanning equipment.
- Board options were moving the SKR Mini E3 or using a spare RAMPS with TMC2209s. **RAMPS was rejected** because those drivers were committed to another project, so the SKR Mini E3 would have moved.
- Proposed name "µ8": µ for microfiche, 8 for the A8.

Points from the assistant review that may still bear on the HW2 frame:

| Topic | Observation | Relevance to HW2 |
|---|---|---|
| Rigidity | An acrylic printer frame flexes; at microscope magnification, vibration shows up as blur or tile misregistration. | Frame and gantry stiffness, and the settling delay, are HW2 design inputs (DN-MFDIG-11 §8). |
| Dual Z | Two Z screws on one driver can lose sync and tilt the gantry. The Deuce config already had `Z2_DRIVER_TYPE TMC2209`. | If HW2 uses dual Z, choose between independent drivers and mechanical coupling. |
| Driver count | The SKR Mini E3 V2 has four driver sockets (X, Y, Z, E0). Dual Z used E0, leaving no spare for another axis. | The SKR Pico also has four. Count drivers before adding motorized accessories. |
| Config deltas | Printing features, BLTouch/ABL, idle Z disable and a zero TX buffer would all have needed changing. | Marlin-specific; superseded by grblHAL. Keeping Z energized between captures carries over as "motor holding" in DN-MFDIG-11. |
| Homing direction | The Deuce homed Y to max while HW1 homes Y to min. | Supports the existing rule: orientation and scan origin come from per-machine configuration, not assumptions. |

## 5. Carry-forward candidates from the A8 discussion

The operator stated these preferences for the larger-frame scanner. None is recorded in the repository. Each needs an explicit HW2 decision before adoption, and Marlin-specific mechanisms are superseded.

### 5.1 Fixed overview camera

- **Status (2026-11-30): still planned for HW2.**
- **Operator:** add at least one non-magnified camera for quick full-fiche capture, probably a spare ordinary USB webcam. Hard-mount it to the frame (at the back, using the extra Y travel), not to the camera carriage. The operator judged a frame mount "way better" than a carriage mount.
- **Assistant proposals (not adopted):**
  - Lock webcam focus, exposure and white balance (for example with `v4l2-ctl`), and check that a fixed-focus lens is sharp at the mounting distance.
  - Calibrate lens distortion once with a checkerboard, along with a pixel-to-machine-XY mapping.
  - Shoot the overview backlit.
  - Estimated resolution is about 27 px/mm if ~4000 px spans 148 mm. That figure depends on the actual webcam and is only illustrative. It suits grid detection, fiche ID and blank-frame detection, not archival document capture.
- **Relationship to current documents:**
  - The segmentation README already uses "a fiche overview image" for Hough grid detection but doesn't say where the image comes from. A dedicated overview camera is one possible source.
  - CR-MFDIG-01 rejects UVC/MJPG for archival tiles. An overview image is not archival, so that rejection doesn't automatically apply here.
  - The assistant proposed a **two-pass sparse capture**: use the overview to send the microscope only to occupied tiles. At first this conflicted with DN-MFDIG-05's full-fiche tile acquisition. **On 2026-11-30 the operator adopted it for HW2:** the secondary full-fiche camera remains planned and will guide tile selection. The decision and its constraints are recorded in DN-MFDIG-05 §3.3.
- **Open:** sensor or webcam choice, mount position, image format, whether overview images go into the dataset contract (`meta.json`), container device access (DN-MFDIG-12) and calibration procedure.

### 5.2 Carriage Z reference switch

- **Operator decision:** add a Z-min switch on the camera carriage that triggers against the fiche holder, and use it as the **Z homing reference** ("option A"). Option B, a separate crash guard only, was not chosen.
- **Rationale (assistant, accepted by the operator):** Z zero then refers to the fiche/holder plane instead of the frame. Saved focus heights become more repeatable and survive holder changes, and the autofocus window shrinks to a small offset from a known surface.
- **Safety intent:** the switch triggers a few millimetres before the lens could reach the glass, with a compliant mount for overtravel. Software limits stay enabled. An unexpected limit trigger mid-run aborts the job and keeps the dataset incomplete (consistent with the staging contract and motion README fault handling).
- **Superseded detail:** Marlin `ENDSTOPS_ALWAYS_ON_DEFAULT` and `G28` semantics. Under grblHAL, decide whether this is the Z homing switch (`$H`) or a probe input (`G38.x`), and qualify it in TP-MFDIG-01.
- **Open:** switch type and repeatability, trigger height relative to the focal plane, holder and glass design, and how this interacts with the HW2 hold-down.

### 5.3 Fiche load/unload ("present") controls

- **Operator:** add physical buttons that run macros presenting the fiche bed for changing fiche.
- **Assistant proposal (not adopted):** wire the buttons to the capture agent, not to motion firmware, so the agent can ignore presses during a job. Firmware has no view of job state when motion is host-streamed.
  - **Present:** raise Z for lens clearance, move to a load position, turn illumination off.
  - **Loaded:** illumination on, re-reference Z, take the overview image (if adopted), then wait for or start the job.
- **Superseded detail:** encoder menu entries that emitted Marlin `M118 A1 action:…` host actions.
- **Open:**
  - Load position, clearance rules and interlocks.
  - Whether the operator panel lives on the node at all (see §5.4).
  - How the "loaded" event relates to the server job queue. The current docs say jobs come from the processing server.

### 5.4 Local status display — abandoned for HW2

**Later decision, 2026-12-16.** [DN-MFDIG-17 §2](DN-MFDIG-17.md) supersedes the decision against local HW2 panels. Allen reserved a BTT TFT35 for each of two HW2 builds. The Mini12864 remains abandoned. The original discussion follows.

- **Operator:** wants a node-local display showing states such as idle, scanning and error, driven by either the Pi or the mainboard. Candidate hardware went from a spare RepRap 2004 character LCD to a spare **MKS Mini12864**; the operator corrected an earlier BTT identification. The operator asked to "lock this in" as the interface for the µ8 node.
- **Disposition (operator, 2026-11-30): abandoned for HW2.** The Mini12864 panel will not be used, which is consistent with the capture-node principle of no user-facing interface. The material below is kept only as reference so the evaluation isn't repeated. Earlier analysis: the µ8 node is superseded (§4), so that lock-in doesn't carry over automatically. The README and `capture-node/README.md` currently say the node runs no user-facing interface and all operator interaction is on the processing server. A local panel would have needed an explicit exception to that principle.
- **Assistant reasoning recorded for the decision:** a display hosted on the motion controller goes dark whenever motion power is off and can't show off, transfer or network states. A Pi-hosted panel stays up and can show agent and server state. With grblHAL on the SKR Pico, the Marlin-hosted LCD route is superseded anyway.
- **Pi-hosted Mini12864 reference** (research summary, not bench-tested; the hardware version of the operator's unit is unidentified):

| Item | Finding |
|---|---|
| Versions | MKS Mini12864 **V3**: ST7567 controller, RGB backlight from 3 × WS2811 (NeoPixel protocol); same family as the FYSETC V2.1 and BTT Mini12864. **V1/V2**: ST7565R, fixed white backlight, different EXP1 map (CS EXP1_6, A0 EXP1_7). Identify the unit before wiring. |
| Interface | Write-only 4-wire SPI (CS, A0/DC, SCK, MOSI) plus a required RST. The SD card shares SCK and MOSI. Contrast is effectively 6-bit; MKS ships 63 for V3. |
| V3 EXP1 | 1 beeper, 2 encoder click, 3 LCD CS, 4 LCD A0, 5 LCD RST, 6 NeoPixel DIN, 9 GND, 10 +5 V |
| V3 EXP2 | 1 SD MISO, 2 SCK, 3 and 5 encoder phases, 4 SD CS, 6 MOSI, 7 SD detect, 8 reset/kill, 9 GND |
| Pi wiring candidate (BCM) | CS GPIO8 (CE0), A0 GPIO23, RST GPIO24, SCK GPIO11, MOSI GPIO10, SD CS GPIO7 (tie off), encoder GPIO5/6, click GPIO13, beeper GPIO27, NeoPixel GPIO18 (PWM) through a 74AHCT125 to 5 V. GPIO22 left free for the HW1 relay. |
| Software candidate | `luma.lcd` `st7567`, `gpiozero` for the encoder and buttons, `rpi_ws281x` for the backlight |
| Gotchas | luma's backlight control grabs GPIO18 by default (pass a dummy `backlight=`); PWM NeoPixels require on-board audio disabled; expect a 180° rotation and/or 4-column offset; reset/kill and possibly encoder lines may be pulled up to 5 V (measure before connecting to Pi GPIO); the MKS connector is keyed 180° from BTT/FYSETC; LED and colour order are inconsistent between sources; WS2811s hold their last colour, so set a fault colour on agent exit. |
| Container impact | Needs `/dev/spidev*` and GPIO access; `rpi_ws281x` PWM/DMA normally needs root/privileged `/dev/mem`, which conflicts with DN-MFDIG-12's "expose only required devices". Qualify it, or use a minimal host-side helper. |

  Sources: [MKS-MINI12864-V3](https://github.com/makerbase-mks/MKS-MINI12864-V3), [MKS Klipper LCD configs](https://github.com/makerbase-mks/Klipper-for-MKS-Boards/tree/main/MKS%20Lcd%20Config), [luma.lcd](https://github.com/rm-hull/luma.lcd), [rpi_ws281x wiki](https://github.com/jgarff/rpi_ws281x/wiki), [bjonnh Mini12864 teardown](https://www.bjonnh.net/article/20221126_mini_12864/), [FYSETC Mini12864 wiki](https://wiki.fysetc.com/docs/Mini12864Panel).

- **Note:** abandoning the display does not decide the separate fiche load/unload buttons in §5.3. Those remain an open candidate, and the "present" action could instead be started from the server dashboard.

## 6. Optics: lens rings locked; motorized focus rejected (operator decision)

The operator considered motorizing the microscope lens focus ring, then **rejected it as scope creep** and agreed that the lens rings stay locked.

Rationale recorded:

- The focus ring changes the in-focus distance, not depth of field. Depth of field comes from aperture and magnification.
- Machine Z already provides focus, and the HW1 manual-focus lens was always focused through Z (DN-MFDIG-06).
- Turning the focus ring changes magnification slightly ("focus breathing"), which would vary FOV and tile pitch. Z travel keeps scale effectively constant.
- A ring drive adds slip and backlash and needs its own homing reference.
- On HW1, no driver socket was free once dual Z was in use; a ring motor would have needed a Pi-driven step/dir driver.

Assistant procedure suggestion: set the aperture once (stopped down enough to cover normal fiche curl, short of visible diffraction softening), then mechanically lock the aperture and focus rings. Fiche flatness is better handled by the holder or a hold-down. The only case discussed that would justify motorized optics is digitizing fiche of different reduction ratios, which would need calibrated optical profiles (zoom position, FOV, reference Z). That is not a current requirement.

**Disposition:** Standing operator decision, carried forward to HW2 unless explicitly reopened.

## 7. Node naming

- **Operator proposal:** "µ8" for the A8-based node. Since the A8 conversion is superseded, the name doesn't describe HW2, and the HW2 node name is open.
- **Research guidance (carry forward):**
  - Use ASCII lower-case identifiers for hostnames, node IDs, file paths, topics and code (for example `mu8`).
  - Keep `µ` for display strings and the systemd *pretty* hostname only.
  - `µ` exists as both U+00B5 MICRO SIGN and U+03BC GREEK MU. Python NFKC-normalizes identifiers to U+03BC but not filenames, and mDNS (UTF-8) and DNS (Punycode) can resolve non-ASCII names differently.
  - The capture-node configuration already has an Identity / Node ID category, which is where the ASCII ID belongs.

## 8. Minor items already tracked elsewhere

- **`raspistill`:** the assistant noted that it is absent from current Raspberry Pi OS images and suggested standardizing on `rpicam-still`. CR-MFDIG-01 open item 1 already tracks this; no change here.
- **Motion completion:** the M400 barrier discussion is superseded by the grblHAL completion semantics in the motion README.

## 9. Disposition summary

| Subject | Disposition |
|---|---|
| Handoff summary | Already covered by DN-MFDIG-05/06 |
| HW1 = modified Monoprice Select Mini, SKR Mini E3 V2, Marlin fork `MPSM_Microfiche_Scanner` | **Fact recorded**; HW1 forward firmware remains TBD |
| Anet A8-clone "µ8" conversion | **Superseded** by the HW2 bespoke frame |
| RAMPS + TMC2209 option | **Rejected** (drivers committed elsewhere) |
| Frame rigidity, dual-Z and driver-count observations | Design considerations for HW2 |
| Frame-mounted overview camera | **Planned for HW2** (hardware and mounting details open) |
| Overview-guided tile selection | **Adopted for HW2** (operator, 2026-11-30); see DN-MFDIG-05 §3.3 |
| Carriage Z switch as fiche-plane Z reference | **Operator decision for the A8 machine**; candidate for HW2, grblHAL mechanism open |
| Fiche present/load buttons and macros | **Candidate**; Marlin `M118` mechanism superseded |
| Node-local status display (Mini12864) | **Abandoned for HW2** (operator, 2026-11-30) |
| Motorized lens focus ring | **Rejected** (scope creep); lens rings locked, Z owns focus |
| `µ8` name | **Superseded** with the A8; ASCII-ID / display-µ rule carries forward |

## 10. Related repository material

- [DN-MFDIG-05](DN-MFDIG-05.md) and [DN-MFDIG-06](DN-MFDIG-06.md): earlier capture geometry, autofocus and OctoPrint-era decisions.
- [DN-MFDIG-11](DN-MFDIG-11.md): motion firmware selection and responsibility boundary.
- [DN-MFDIG-12](DN-MFDIG-12.md): container deployment and device access.
- [DN-MFDIG-13](DN-MFDIG-13.md): HW2 power.
- [CR-MFDIG-01](CR-MFDIG-01.md): camera stack and UVC findings.
- [Capture node](../capture-node/README.md), [motion](../capture-node/agent/motion/README.md), [config](../capture-node/config/README.md), [segmentation](../processing-server/pipeline/segmentation/README.md), [firmware management](../hardware/firmware/README.md).
