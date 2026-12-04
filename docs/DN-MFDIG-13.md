# DN-MFDIG-13 — HW2 USB-PD Power Architecture

**Document type:** Design Note
**Project:** MFDIG — Microfiche Digitizer
**Status:** Active Direction / Pending Qualification
**Recorded:** 2026-11-30

## 1. Proposed decision

Evaluate an existing 45 W USB-PD charger with a dedicated fixed-voltage PD sink/trigger for HW2 motion power. Prefer 20 V / 2.25 A as the initial candidate if advertised by the charger; evaluate 15 V / 3 A as an alternative with greater driver voltage headroom. Neither profile has been confirmed on the actual charger. Select the final profile after qualification. HW1 is unchanged.

The SKR Pico receives negotiated DC at its main power terminals, not its USB data connector. Initially power the Pi 3B+ independently using an appropriate regulated 5 V supply. Keep the backlight separately regulated; any later shared-supply arrangement requires a revised power budget and qualification. Do not connect nominal 12 V accessories directly to 15 or 20 V switched outputs.

## 2. Engineering basis

BTT specifies nominal 12/24 V input. Intermediate voltages are an engineering inference, not an explicit manufacturer qualification. The schematic and component data discussed identify a TPS5450 5 V buck regulator (5.5–36 V input), a downstream 3.3 V regulator and TMC2209 drivers (5.5–29 V operating supply). Verify actual board revision, component markings and ratings before energizing; IC ratings alone do not establish complete board ratings.

| Candidate | Available power if advertised | Tradeoff |
|---|---|---|
| 20 V / 2.25 A | 45 W | Lower cable current at equal power; potentially better high-speed torque; less transient headroom |
| 15 V / 3 A | 45 W | More transient headroom; likely adequate for slow precision positioning |
| 12 V | Profile-dependent | Nominal board voltage; optional PD profile, not guaranteed |

A preliminary 12–22 W estimate for three motors and controller is not a measured load or peak bound. Motor current, winding resistance, simultaneous motion, holding, conversion losses and startup determine actual demand. No heater loads are intended. The charger nameplate and negotiated contract must be verified; do not assume every profile supplies 45 W.

## 3. Integration and risks

Use a trigger, cable, connectors and wiring rated for the selected contract, with appropriately sized branch protection and an independent motion power cutoff. Verify polarity and output before connecting the board. Characterize startup, negotiation failure/fallback, overload and disconnect behavior. Prevent unintended USB backfeed and verify grounding with the separately powered Pi. Do not assume the onboard fuse protects smaller external wiring.

USB-PD sources generally cannot sink regenerative motor energy. Measure the DC rail at the board during acceleration, deceleration and stops with suitable oscilloscope instrumentation. Establish allowable transient limits from the lowest applicable component rating with engineering margin; add appropriately engineered clamping or other mitigation if needed. A multimeter alone cannot qualify transient behavior.

## 4. Qualification and disposition

Use [TP-MFDIG-02](TP-MFDIG-02.md) and [TL-MFDIG-02](TL-MFDIG-02.md) before powered motion qualification under [TP-MFDIG-01](TP-MFDIG-01.md). Record the final charger, trigger, cable, profile, measured loads, transient limits and disposition here after testing. No physical tests have been performed and no firmware change is implied.

## References

- [BTT SKR Pico documentation](https://global.bttwiki.com/SKR%20Pico.html)
- [BTT SKR Pico V1.0 schematic](https://github.com/bigtreetech/SKR-Pico/blob/master/Hardware/BTT%20SKR%20Pico%20V1.0-SCH.pdf)
- [TPS5450 datasheet](https://www.ti.com/lit/ds/symlink/tps5450.pdf)
- [TMC2209 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/TMC2209_datasheet_rev1.09.pdf)
