# Motion Controller Firmware

| Hardware | Controller | Firmware | Status |
|---|---|---|---|
| HW1 | SKR Mini E3 V2.0 | Marlin 2.1.2.1 | Identified over USB. Forward selection open. |
| HW2 | SKR Pico V1.0 | grblHAL | Pending qualification |

The December 3 HW1 `M115` reply matches the version and machine name in the operator's Marlin configuration. See the [controller response](../../docs/TL-MFDIG-03.md), [as-built configuration](../../docs/DN-MFDIG-14.md#3-hw1-as-built-motion-firmware-fills-a-repository-gap) and [operator's Marlin fork](https://github.com/akreager/Marlin/tree/MPSM_Microfiche_Scanner).

Prefer upstream firmware without a custom source fork. Record the upstream release/commit and dependencies, board definition, build options, plugins, toolchain, UF2 artifact and SHA-256 checksum. Maintain machine-specific settings separately from firmware build configuration.

Proposed future layout: `hw2/build/` for reproducible build configuration and manifest; `hw2/settings/` for calibrated controller settings and procedure. Add files when actual evidence exists. Qualified binaries may be distributed through versioned GitHub Releases; check upstream licensing and source-distribution obligations before publishing.

See [DN-MFDIG-11](../../docs/DN-MFDIG-11.md) and [CR-MFDIG-02](../../docs/CR-MFDIG-02.md).
