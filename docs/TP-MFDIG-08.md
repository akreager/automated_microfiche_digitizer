# TP-MFDIG-08 — HW1.5 light-box power and cooling qualification

**Status:** Draft, 2026-12-16. No HW1.5 hardware tested.

**Paired log:** [TL-MFDIG-08](TL-MFDIG-08.md)

**Design:** [DN-15](DN-MFDIG-15.md) L1, [DN-16](DN-MFDIG-16.md) §9, [DN-18](DN-MFDIG-18.md) §§4.3 and 13, [DN-19](DN-MFDIG-19.md) §6.

## Scope

Verify the 28-pixel prototype's supply capacity, power removal and independent cooling. These checks cover the wiring and supervision common to the light box and proposed hat. They do not qualify the optical stack, thermal control gains, wider airflow matrix or automated jobs.

Before taking HW1 apart, preserve the measurements in DN-18 §13.3. Record the optical and flat-field baselines under [TP-06](TP-MFDIG-06.md) and [TP-03](TP-MFDIG-03.md).

## Preparation and stopping conditions

- Operator present, master switch accessible, stage clear and stationary. Secure the stage against loss of holding torque. No homing, moves, automatic recovery or deliberate overheating. Power down before changing wiring.
- Record the configuration and evidence in TL-08. Check the exact board, jumper, strip, blower and signal interfaces against their specifications. Establish the permissible rail voltages, current and thermal limits for each fitted component, including the shared SKR loads, wiring and protection. Record the limits and sources before applying load. Missing limits block that load test.
- Record measurement uncertainty, sample interval, allowed discharge time, light-off and watchdog deadlines, minimum running RPM, full-speed range and cooldown threshold before testing. Use independent voltage, light and RPM measurements when the Pi cannot log. Resolve transitions faster than the deadlines being tested.
- Stop on unintended light, unexpected power, loss of cooling, missing temperature data under load, a rating violation or an uncommanded restart. Remove power at the master switch if the commanded cutoff fails. Keep the failed evidence. Recheck from the beginning after wiring changes.

## Tests in order

| ID | Procedure | Pass criterion |
|---|---|---|
| LC-01 | With power removed check the [HW1 USB cable](../hardware/README.md#hw1-controller-power-and-usb) as in [CS-03 preparation](TP-MFDIG-04.md). Trace the relay, NeoPixel selector, common ground, separate 5 V outputs and one data source. Verify blower PWM and tach interface levels before connecting the Pi. | VBUS open, data pair and ground continuous. No tie between 5 V supplies. Only SKR and LED power downstream. Pi and blower feeds upstream of relay. |
| LC-02 | With USB and LED data connected, start with the relay open. Check SKR input, SKR 5 V and strip input. Start blower control, measure tach and independent RPM at idle, minimum running duty and full speed. Check released PWM with the light disabled. | All switched rails at 0 V within instrument uncertainty. Pi and blower powered. Tach agrees with independent RPM within measurement uncertainty. Released PWM gives verified full cooling. |
| LC-03 | With light requests disabled, close the relay. Log startup current and rail voltages. Confirm normal dark start. Request the lowest supported light level with valid TH0 and confirmed blower rotation, then normal light-off. | No startup flash. Rails and inrush within documented limits. Light goes dark within the configured light-off deadline while the relay remains closed. |
| LC-04 | Under the same low load, open the relay with Pi, USB and data still connected. Record light, SKR input, SKR 5 V, strip voltage, blower supply, RPM and fresh plate readings through cooldown. Restore relay power explicitly with light disabled. | Light goes dark by the cutoff deadline. All switched rails reach 0 V within uncertainty by the discharge deadline and stay there. No residual feed or relight. Pi remains up. Blower reaches full speed and stays there while above the cooldown threshold. Plate readings continue. Restart stays dark. |
| LC-05 | With LEDs disabled verify loss of PWM control, Pi reboot and loss of watchdog heartbeat separately. Then test normal agent shutdown and heartbeat loss at low light with independent observation. Check the watchdog with the relay initially closed. Record which device actually cut power. | Independent loss-of-control response demonstrated within its configured deadline. No retained light or automatic relight. Full cooling on loss of control. A successful commanded relay drop alone cannot pass this check. |
| LC-06 | Verify over-budget frame rejection offline. With the chosen source, raise load in steps within the recorded limits. Measure LEDs off, permitted operating maximum and the full green plus white design case if within budget. Log both 5 V supplies, strip-end voltage, total 12 V input, SKR loads, component temperatures and Pi throttling during capture. Hold through thermal equilibrium under the documented concurrent load. List any loads excluded by the stationary setup. | Over-budget command rejected before output. Every tested load stays within recorded limits with positive current and thermal margin. No resets or USB loss. Pi reports `vcgencmd get_throttled` = `0x0`. Record any untested load explicitly. |
| LC-07 | Repeat LC-04 at the highest verified load after warming above `cool_off_c` within permitted limits. Keep logging through the transition below threshold. | LC-04 passes under load. No RPM interruption at cutoff. Full cooling continues until a fresh reading falls below threshold. Verify the configured idle or off state afterwards. |

## Disposition

Record pass, fail or blocked for each row with timestamps and raw evidence. A missing driver, watchdog, measurement or limit leaves its check blocked. All seven checks must pass on the same configuration for the tested envelope. A lower verified operating limit does not qualify the full design case. Repeat after changes to the supply, cable, driver or protection. Leave thermal fault injection offline as in [TP-05](TP-MFDIG-05.md).
