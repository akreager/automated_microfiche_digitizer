# Motion Controller Firmware

| Hardware | Controller | Firmware | Status |
|---|---|---|---|
| HW1 | SKR Mini E3 V2.0 | Marlin 2.1.2.1 | Identified over USB. Forward selection open. |
| HW2 | SKR Pico V1.0 | grblHAL | Pending qualification |

The December 3 HW1 `M115` reply matches the version and machine name in the operator's Marlin configuration. See the [controller response](../../docs/TL-MFDIG-03.md), [as-built configuration](../../docs/DN-MFDIG-14.md#3-hw1-as-built-motion-firmware-fills-a-repository-gap) and [operator's Marlin fork](https://github.com/akreager/Marlin/tree/MPSM_Microfiche_Scanner).

For motion controllers, prefer upstream firmware without a custom source fork. Record the upstream release/commit and dependencies, board definition, build options, plugins, toolchain, UF2 artifact and SHA-256 checksum. Maintain machine-specific settings separately from firmware build configuration.

Proposed future layout: `hw2/build/` for reproducible build configuration and manifest; `hw2/settings/` for calibrated controller settings and procedure. Add files when actual evidence exists. Qualified binaries may be distributed through versioned GitHub Releases; check upstream licensing and source-distribution obligations before publishing.

See [DN-MFDIG-11](../../docs/DN-MFDIG-11.md) and [CR-MFDIG-02](../../docs/CR-MFDIG-02.md).

## Operator panel firmware

[DN-MFDIG-17 §2](../../docs/DN-MFDIG-17.md) records Allen's selection on 2026-12-16. These are planned firmware targets. No digitizer panel build has been flashed or qualified.

| Target | Firmware source | Before building for the machine |
|---|---|---|
| HW1.5 original Select Mini V2 | Fork [gadorach/mpsm-display](https://github.com/gadorach/mpsm-display) | Identify the display PCB, compare the board profile and verify the factory backup and recovery path before flashing. |
| HW2, one TFT35 per build | Fork [BIGTREETECH TouchScreenFirmware](https://github.com/bigtreetech/BIGTREETECH-TouchScreenFirmware) for both units | Check each PCB and MCU against the build target. [Allen's existing BTT fork](https://github.com/akreager/BTT_TouchScreenFirmware) is a candidate starting point. |

For each machine, record the display revision, upstream base, fork URL and commit, build target and toolchain, image SHA-256, flash date and qualification result when available.
