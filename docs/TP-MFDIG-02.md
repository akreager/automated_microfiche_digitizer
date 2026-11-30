# TP-MFDIG-02 — HW2 USB-PD Power Qualification

**Document type:** Test Plan
**Project:** MFDIG — Microfiche Digitizer
**Status:** Draft
**Recorded:** 2026-11-30
**Paired log:** [TL-MFDIG-02](TL-MFDIG-02.md)

## Objective and preparation

Qualify the proposed supply in [DN-MFDIG-13](DN-MFDIG-13.md). Establish approved voltage, transient, current/power margin and thermal limits before testing. Use a current-limited bench supply for initial board checks, a PD analyzer or equivalent contract verification, multimeter, suitable oscilloscope and temperature instrumentation. Verify safe wiring and independent cutoff; disconnect power before rewiring. Use conservative motion settings and safe travel. Do not deliberately exceed component ratings or short the charger.

## Test matrix

| ID | Test | Acceptance criterion |
|---|---|---|
| PD-001 | Charger, trigger and cable inspection | Exact models, ratings and advertised profiles recorded; compatible contract and protection verified |
| PD-002 | Trigger without controller | Correct polarity and negotiated voltage; startup and unsupported-profile behavior safe |
| PD-003 | Board-only bench supply | Verified 5 V and 3.3 V rails, normal boot and no abnormal heating at candidate voltage |
| PD-004 | Board-only PD supply | Stable contract and rails through repeated cold starts |
| PD-005 | USB connection and power sequencing | No unintended backfeed or unsafe state with independently powered Pi |
| PD-006 | Holding and representative XYZ motion | Peak and sustained demand within approved contract margin; no reset or position loss |
| PD-007 | Rail transients | Measured startup and motion/stop peaks within approved limits and margin |
| PD-008 | Extended representative scan | Stable supply, acceptable temperatures and no faults |
| PD-009 | Controlled supply interruption and recovery | Capture inhibited, position validity re-established, no unintended motion |
| PD-010 | Profile selection | Compare supported candidates; document selected profile and rationale |
| PD-011 | Shared accessory supply (conditional) | If implemented, combined load, regulation, transients and illumination stability qualified |

## Disposition

Complete PD-001–005 before powered motion tests on the PD supply; coordinate PD-006–009 with safe initial motion qualification under TP-MFDIG-01. Complete PD-001–010 before accepting the supply for routine scans; PD-011 is mandatory only if sharing the supply. Record justified N/A decisions for unsupported alternate profiles and conditional tests. Do not claim qualification while required criteria or results remain unresolved. Record final disposition in DN-MFDIG-13 and summarize relevant results in CR-MFDIG-02.
