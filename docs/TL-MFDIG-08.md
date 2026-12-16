# TL-MFDIG-08 — HW1.5 light-box power and cooling qualification log

**Status:** Not started. Template issued 2026-12-16.

**Paired plan:** [TP-MFDIG-08](TP-MFDIG-08.md)

## Run template

Copy for each configuration. Number runs from R1. Preserve earlier runs.

| Record | Value or evidence path |
|---|---|
| Run ID, date, operator, ambient temperature | |
| HW1 baseline references, wiring photo, cable ID and continuity | |
| SKR revision, jumper, regulator, relay, protection and other loads | |
| Strip SKU, count, data source, blower model, PWM and tach interface, plate sensor | |
| Image commit, firmware, configuration SHA-256 | |
| Instruments, uncertainty, sample rates, equilibrium criterion | |
| Rail, current, temperature and inrush limits with sources | |
| RPM limits, pulses per revolution, cooldown threshold | |
| Discharge, light-off, cutoff and watchdog deadlines | |
| Evidence folder, raw traces and SHA256SUMS | |

For each transition record time, command, measured relay output, SKR and Pi 5 V, strip voltage and current, observed light, blower supply, PWM, RPM, TH0 and sample age. For load tests add total input current, other rail loads, regulator and connector temperatures, throttling flags and margins.

| Test | Result | Measurements and evidence |
|---|---|---|
| LC-01 Wiring and VBUS | Not run | |
| LC-02 Isolation and blower | Not run | |
| LC-03 Startup and normal light-off | Not run | |
| LC-04 Low-load relay cutoff | Not run | |
| LC-05 Independent loss-of-control response | Not run | |
| LC-06 Supply capacity and pattern limits | Not run | |
| LC-07 Loaded cutoff and cooldown | Not run | |

**Disposition:** Record the verified configuration and maximum load, design cases still untested, failures and repeat checks required.
