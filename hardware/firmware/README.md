# Motion Controller Firmware

| Hardware | Controller | Firmware | Status |
|---|---|---|---|
| HW1 | SKR Mini E3 V2.0 | TBD | Pending selection |
| HW2 | SKR Pico V1.0 | grblHAL | Pending qualification |

HW1 as built runs Marlin 2.1.2.1 from the operator fork [`akreager/Marlin`, branch `MPSM_Microfiche_Scanner`](https://github.com/akreager/Marlin/tree/MPSM_Microfiche_Scanner); see [DN-MFDIG-14](../../docs/DN-MFDIG-14.md) §3. This records existing state only; HW1 forward firmware selection remains TBD.

Prefer upstream firmware without a custom source fork. Record the upstream release/commit and dependencies, board definition, build options, plugins, toolchain, UF2 artifact and SHA-256 checksum. Maintain machine-specific settings separately from firmware build configuration.

Proposed future layout: `hw2/build/` for reproducible build configuration and manifest; `hw2/settings/` for calibrated controller settings and procedure. Add files when actual evidence exists. Qualified binaries may be distributed through versioned GitHub Releases; check upstream licensing and source-distribution obligations before publishing.

See [DN-MFDIG-11](../../docs/DN-MFDIG-11.md) and [CR-MFDIG-02](../../docs/CR-MFDIG-02.md).
