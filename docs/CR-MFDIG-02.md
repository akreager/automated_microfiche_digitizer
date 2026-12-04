# CR-MFDIG-02 — SKR Pico Firmware Compatibility

**Document type:** Compatibility Report
**Project:** MFDIG — Microfiche Digitizer
**Status:** In Progress
**Last updated:** 2026-11-30

## 1. Purpose and scope

Record compatibility of grblHAL on the BTT SKR Pico V1.0 (RP2040/TMC2209) with HW2, USB serial, Pi 3B+ and the intended containerized capture agent.

## 2. Preliminary assessment

An upstream SKR Pico board definition has been identified in the grblHAL RP2040 project. This is source-level evidence only. No compilation, flashing, electrical or mechanical qualification has been reported for this decision. Specific board features and enabled plugins must be verified against a pinned revision.

## 3. Build identification

| Parameter | Value |
|---|---|
| Firmware / target | grblHAL / RP2040, BTT SKR Pico V1.0 |
| Upstream repository | https://github.com/grblHAL/RP2040 |
| Source/core/dependency revisions | TBD |
| Toolchain / board definition / plugins | TBD |
| Build date / UF2 / SHA-256 | TBD |

## 4. Compatibility matrix

| Function | Status |
|---|---|
| Upstream board definition | Identified; build not verified |
| Build and UF2 flashing | Not tested |
| USB enumeration / serial protocol | Not tested |
| Persistent settings | Not tested |
| TMC2209 UART / current / microstepping | Not tested |
| XYZ motion and repeatability | Not tested |
| Homing / endstops / soft and hard limits | Not tested |
| Motor holding | Not tested |
| Status and completion | Not tested |
| Feed hold / abort / safe stop | Not tested |
| Reset / disconnect / power recovery | Not tested |
| Container access and restart | Not tested |
| Full scan and settling | Not tested |
| Backlight output mapping | Not tested; conditional |
| Input shaping | Not evaluated |

## 5. Test environment

Record hardware revision, supply voltage, motor/endstop wiring, controller settings, source revisions, host OS/architecture, Docker version, capture-agent version and test instruments. Record deviations and measured results in the paired test log; summarize dated compatibility findings and workarounds here.

## 6. Conclusion

Selected design direction, not qualified. No observed pass/fail results are available. Release qualification depends on mandatory tests in [TP-MFDIG-01](TP-MFDIG-01.md) and recorded evidence in [TL-MFDIG-01](TL-MFDIG-01.md).

## References

- [DN-MFDIG-11](DN-MFDIG-11.md)
- [grblHAL RP2040](https://github.com/grblHAL/RP2040)
- [BTT SKR Pico](https://github.com/bigtreetech/SKR-Pico)
