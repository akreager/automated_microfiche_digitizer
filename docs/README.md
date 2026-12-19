# Documentation Register

All project documentation for the MFDIG — Microfiche Digitizer project.

## File Format

Markdown (.md) is the preferred default for project documentation. Choose other formats where they improve usability, measurement capture, visualization, or interoperability. ODF is optional, not required.

- Test logs may use Markdown, CSV, ODS, or another suitable format.
- Timing and state diagrams may use Mermaid, WaveDrom, draw.io, or another appropriate format.
- Prefer readable, version-control-friendly source files when practical.
- Document identifiers and registration conventions apply independently of file format.

## Naming Convention

`TT-MFDIG-NN`

| Field | Description |
|---|---|
| `TT` | Two-letter document type code |
| `MFDIG` | Project identifier — fixed |
| `NN` | Two-digit sequence number, zero-padded |

### Design note numbering history

[CR-MFDIG-01](CR-MFDIG-01.md) cited DN-MFDIG-01 and DN-MFDIG-04. Neither original was located in the project files or available Git history on 2026-12-06. [DN-MFDIG-05](DN-MFDIG-05.md) explains why numbering began at 05 in `9c89576`. The author left 02 and 03 available. Commit `d2dd75c` assigned 02 after 15 had been issued. DN-MFDIG-03 remains unassigned. Keep existing IDs and continue after the highest issued number.

## Document Type Codes

| Code | Type | Description |
|---|---|---|
| `DN` | Design Note | Decisions, research, architecture, reference material. Captures the *why* and *what*. |
| `CR` | Compatibility Report | Tested hardware/software combinations and outcomes on target platform. Records what works, what does not, and any workarounds. |
| `TP` | Test Plan | Test objectives, scope, procedure, and pass/fail criteria. |
| `TL` | Test Log | Companion data-collection document to a Test Plan. Always paired 1:1 with a TP of the same number. |

## Document Register

| Document | Title | Paired With | Status |
|---|---|---|---|
| [CR-MFDIG-01](CR-MFDIG-01.md) | Camera Stack & Capture Node Hardware Compatibility | — | In Progress |
| [DN-MFDIG-02](DN-MFDIG-02.md) | Hardware 1 capture-node Docker image | — | USB identification and stationary CSI capture verified on HW1 |
| [DN-MFDIG-05](DN-MFDIG-05.md) | Historical Capture and Processing Design Trade Studies | — | Historical / Superseded where indicated |
| [DN-MFDIG-06](DN-MFDIG-06.md) | Historical Capture Controls, Scan Geometry and Autofocus Decisions | — | Historical / Superseded |
| [DN-MFDIG-07](DN-MFDIG-07.md) | Historical Klipper, Moonraker and Mainsail Migration Proposal | — | Historical / Superseded |
| [DN-MFDIG-08](DN-MFDIG-08.md) | Historical OctoPi Camera Stack Troubleshooting and Preview Trade Study | — | Historical / Superseded |
| [DN-MFDIG-09](DN-MFDIG-09.md) | Historical Alternative Camera Interfaces and Capture Controller Study | — | Historical / Superseded |
| [DN-MFDIG-10](DN-MFDIG-10.md) | Historical Mosaic Compute, Exposure and Edge Sharpness Trade Studies | — | Historical / Superseded |
| [DN-MFDIG-11](DN-MFDIG-11.md) | Motion Controller Firmware Selection | — | Active / Pending Qualification |
| [DN-MFDIG-12](DN-MFDIG-12.md) | Container Deployment Architecture | — | Active Direction / Details Pending |
| [DN-MFDIG-13](DN-MFDIG-13.md) | HW2 USB-PD Power Architecture | — | Active Direction / Pending Qualification |
| [DN-MFDIG-14](DN-MFDIG-14.md) | Historical HW1 Marlin Baseline, A8 Conversion and Capture-Node Operator Interface Discussion | — | Historical / Superseded where indicated |
| [DN-MFDIG-15](DN-MFDIG-15.md) | HW1 Illumination Baseline and Through-Lit Backlight Candidates | — | Proposed / Pending Measurement. Edge-lit option dropped 2026-12-05 |
| [DN-MFDIG-16](DN-MFDIG-16.md) | Scan job, dataset and node supervision contract | — | Proposed contract. Allen approved the focus plan on 2026-12-06 and chose setpoint blower control on 2026-12-07. §18 proposes the HW1.5 operator-loaded workflow. Qualification pending |
| [DN-MFDIG-17](DN-MFDIG-17.md) | Operator panels for HW1.5 and HW2 | — | HW1.5 t2 firmware and hands-free flashing verified on the isolated Select Mini V2 panel on 2026-12-19. Matched supervisor, Pi bridge and feature qualification pending. One BTT TFT35 per HW2 build with forked BTT firmware |
| [DN-MFDIG-18](DN-MFDIG-18.md) | HW1.5 light box: LED power, forced-air cooling, diffuser stability and optical geometry | — | Draft, revised 2026-12-16 by the architect from Allen's answers. CAD only. SKR LED power and upstream blower planned. See TP-MFDIG-08 |
| [DN-MFDIG-19](DN-MFDIG-19.md) | HW1.5 node hat: LED driver, blower, temperature, panel and buttons | — | Sketch, 2026-12-16. Pi PWM and tach. LED data and watchdog design open |
| [CR-MFDIG-02](CR-MFDIG-02.md) | SKR Pico Firmware Compatibility | — | In Progress |
| [TP-MFDIG-01](TP-MFDIG-01.md) | Motion Controller Qualification | TL-MFDIG-01 | Draft |
| [TL-MFDIG-01](TL-MFDIG-01.md) | Motion Controller Qualification Test Log | TP-MFDIG-01 | Not Started |
| [TP-MFDIG-02](TP-MFDIG-02.md) | HW2 USB-PD Power Qualification | TL-MFDIG-02 | Draft |
| [TL-MFDIG-02](TL-MFDIG-02.md) | HW2 USB-PD Power Qualification Test Log | TP-MFDIG-02 | Not Started |
| [TP-MFDIG-03](TP-MFDIG-03.md) | Assembled Capture and Backlight Comparison | TL-MFDIG-03 | Draft, revised 2026-12-06 |
| [TL-MFDIG-03](TL-MFDIG-03.md) | Assembled Capture and Backlight Test Log | TP-MFDIG-03 | In progress. BL-01 passed in R2; 16-period exposure adopted; R2 concluded `per_tile`. See the subsequent [Q5 decision](DN-MFDIG-16.md#16-answers-from-the-operator) approving `map`. BL-07 HW1 mosaic baseline recorded |
| [TP-MFDIG-04](TP-MFDIG-04.md) | Capture-Node Command Socket Bench Qualification | TL-MFDIG-04 | Draft. CS-03 revised 2026-12-16 for future cable and power checks |
| [TL-MFDIG-04](TL-MFDIG-04.md) | Capture-Node Command Socket Bench Log | TP-MFDIG-04 | CS-15 passed in R6 on V2, adopted for HW1 (384 MiB CMA, two buffers). One lost controller reply was recovered without operator action. R3 bench qualification remains in force, with CS-11 waived. |
| [TP-MFDIG-05](TP-MFDIG-05.md) | Scan job and node supervision qualification | TL-MFDIG-05 | Draft. Phase A ready to run. Phase B outline |
| [TL-MFDIG-05](TL-MFDIG-05.md) | Scan job and node supervision qualification log | TP-MFDIG-05 | Phase A run offline 2026-12-11 with the job runner: JO-01 to JO-20 pass except JO-08 (a), an expected failure at the shipped gains. Resume warms up again after a long pause (2026-12-12). R1 on HW1 2026-12-08: blower minimum 47, no kick; placeholder gains hold 40 °C, 1.12 °C overshoot, slow settle. Awaiting architect review |
| [TP-MFDIG-06](TP-MFDIG-06.md) | Optical stack calibration | TL-MFDIG-06 | Draft |
| [TL-MFDIG-06](TL-MFDIG-06.md) | Optical stack calibration log | TP-MFDIG-06 | Not started |
| [TP-MFDIG-08](TP-MFDIG-08.md) | HW1.5 light-box power and cooling qualification | TL-MFDIG-08 | Draft, 2026-12-16 |
| [TL-MFDIG-08](TL-MFDIG-08.md) | HW1.5 light-box power and cooling qualification log | TP-MFDIG-08 | Not started |

Number 07 is earmarked for the [HW1.5 operator panel](DN-MFDIG-17.md). Its plan and log have not been issued.

---
*This README is a living document and must be updated when a document is added to the register.*
