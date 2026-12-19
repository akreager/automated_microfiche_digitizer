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

[DN-MFDIG-17 §2](../../docs/DN-MFDIG-17.md) records Allen's selection on 2026-12-16. The table lists the planned machine targets. The isolated HW1.5 installation is recorded below.

| Target | Firmware source | Before building for the machine |
|---|---|---|
| Original Select Mini V2, HW1 and HW1.5 only (planned for HW1.5) | Fork [gadorach/mpsm-display](https://github.com/gadorach/mpsm-display) | Identify the display PCB, compare the board profile and verify the factory backup and recovery path before flashing. |
| HW2, one TFT35 per build | Fork [BIGTREETECH TouchScreenFirmware](https://github.com/bigtreetech/BIGTREETECH-TouchScreenFirmware) for both units | Check each PCB and MCU against the build target. [Allen's existing BTT fork](https://github.com/akreager/BTT_TouchScreenFirmware) is a candidate starting point. |

For each machine, record the display revision, upstream base, fork URL and commit, build target and toolchain, image SHA-256, flash date and qualification result when available.

### HW1.5 isolated Select Mini V2 installation

**Installed now: operator panel with hands-free flashing (`hw15p-ldr-t2`).** At 17:00 UTC on 2026-12-19, this image replaced the operator panel image described next. It keeps the same panel UI and protocol 2 and adds maintenance entry. An accepted `LDR` frame from the Pi reboots the panel into the ESP8266 ROM serial loader. After flashing, a small RAM program returns it to the application with a hardware-watchdog chip reset. The isolated panel completed an update without access to EN or the encoder.

- **Build:** branch [`claude/hw15-panel-loader-test`](https://github.com/akreager/mfdig-display-mpsmv2/tree/claude/hw15-panel-loader-test) of the display fork at `c35f3e945ecce3838aaad2082c22c2caab195c38`, on top of `09d7b6a`. Target `mfdig_panel`, firmware label `hw15p-ldr-t2`, same toolchain.
- **Image:** 381,152 bytes, SHA-256 `7b4b3668a8a8f8fabd5edad23aae03cbb17976a85a12db870477e1d54d9cf708`. RAM reset program `panel_reset.bin`, SHA-256 `999871aec657dc55a5289df68fdbae84e19faa03c427fc6bcfd88ee3677fa2ba`.
- **Bench result:**
  - The install itself went in through the previous test image's hands-free entry and needed one EN cycle.
  - Afterwards, a full write, verify and return ran with no hands. Each return showed a watchdog reset (`rst cause:4, boot mode:(3,0)`) and a fresh `HELLO`.
  - The Pi tool is `tools/panel_loader.py` at `d38b0ed` on that branch. It defaults to the proven RAM return method. It is separate from the supervisor container. Free the UART before running it, as described in [DN-MFDIG-17 §16](../../docs/DN-MFDIG-17.md#16-hw15-integration-baseline-2026-12-19).
- **Qualification pending:** matched supervisor, bridge and panel feature tests, then integrated HW1.5 tests.
- **Recovery:** if an interrupted write leaves the image unbootable and the panel is no longer in the loader, recovery requires physical access to EN and the encoder. Retain that access in the enclosure. Keep the earlier `09d7b6a` UI, the demo and the private factory backups on the Pi. The earlier UI and demo lack hands-free loader entry.
- **Evidence:** [installation checksum](../../assets/images/HW1.5-MPSMV2-PANEL-LDR-T2-INSTALL-20261219/SHA256SUMS.evidence).

**Earlier: operator panel firmware.** At 15:00 UTC on 2026-12-19, the operator panel image was written to the same isolated panel. It replaced the demo described below.

- **Build:** branch [`claude/hw15-mpsmv2-ui`](https://github.com/akreager/mfdig-display-mpsmv2/tree/claude/hw15-mpsmv2-ui) of the fork [akreager/mfdig-display-mpsmv2](https://github.com/akreager/mfdig-display-mpsmv2) at `09d7b6a095d852948ece9956ba5c05b5c37c6355`, upstream base `9ef8f17` by way of `ca7d434`.
  - Target `mfdig_panel`, firmware label `hw15p-0.1.0`, panel protocol 2.
  - Same toolchain as the demo: PlatformIO Core 6.2.0, Espressif8266 4.2.1, ESP8266 Arduino 3.1.2 and Xtensa GCC 10.3.0.
- **Write and verify:** the 379,008-byte combined image (DIO, 4 MiB, 40 MHz) was written at `0x0`. esptool's write hash check passed, and a separate `verify-flash` against the image (SHA-256 `4b6c25b4a8cd02938739869dcbc7fe6d75e99131909471c148f120ac60b8b012`) also passed.
- **Boot:** after a manual EN cycle the panel showed the boot splash and then its waiting screen. It sent CRC-valid protocol 2 `HELLO` frames.
- **Not yet qualified:** no supervisor or bridge is installed. Qualification with them remains pending.
- **Evidence:** [installation checksum](../../assets/images/HW1.5-MPSMV2-PANEL-INSTALL-20261219-09d7b6a/SHA256SUMS.evidence).
- **Recovery:** the demo image below and the private factory backups are kept on the bench Pi as the recovery path.

**Earlier: standalone demo.** On 2026-12-18 at 00:07 UTC, the isolated OEM panel (M2-3.35-V2, ESP8266EX, 4 MiB Winbond flash) booted the standalone MFDIG demo. The display showed `MFDIG / DEMO` and `LOCAL SIM` at 8 of 100 simulated tiles. Machine qualification remains pending. [Photo checksum](../../assets/images/HW1.5-MPSMV2-BENCH-20261218/SHA256SUMS.evidence).

The image was built from branch [`codex/hw15-mpsmv2-poc`](https://github.com/akreager/mfdig-display-mpsmv2/tree/codex/hw15-mpsmv2-poc) of the same fork at `ca7d434c44f084961e264b1ced07a1e428dda06d` (upstream base `9ef8f17`), target `mfdig_poc`. Toolchain versions were PlatformIO Core 6.2.0, Espressif8266 4.2.1, ESP8266 Arduino 3.1.2 and Xtensa GCC 10.3.0.

The 303,504-byte combined image (DIO, 4 MiB, 40 MHz) was written at `0x0`. A separate flash verification matched the approved image with SHA-256 `8879579cd3e35096998170175339e1108b1e7cf8efbe3eabf63fc404484af06d`.
