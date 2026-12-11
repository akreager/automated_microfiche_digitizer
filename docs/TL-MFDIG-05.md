# TL-MFDIG-05 — Scan job and node supervision qualification log

**Status:** Phase A in progress: the supervisor part (JO-07 to JO-12, JO-19, JO-20) ran offline on 2026-12-07; JO-08 and JO-10 and JO-20 pass, the rest pass except their job outcomes, which wait for the job runner (TP-MFDIG-05 Part C). R1 (Phase B, early) ran on HW1 on 2026-12-08: blower minimum 47, no kick needed; the placeholder gains held 40 °C without oscillation after a 1.12 °C overshoot and a slow settle. Supervisor follow-ups, 2026-12-11: the light-bed model refitted to R1, and JO-08 run at the shipped gains, where (a) fails as on the bench (finding 6).  
**Paired plan:** [TP-MFDIG-05](TP-MFDIG-05.md)

## Phase A — offline

### Run block

| Field | Entry |
|---|---|
| Date, agent, branch and commit | 2026-12-07, Claude (coding role), `claude/job-supervisor`. Code at `3f08043`; `27d1f83` adds documentation only. Supervisor part of Phase A only: the job runner, staging, focus and dataset commands are Part C. |
| Command and test count | `cd capture-node && python3 -m unittest discover -s tests`: 177 tests, OK, 96.7 s on the workstation (116 before Phase A). |
| Python and package versions | Python 3.14.4, PyYAML 6.0.3 |
| Simulator changes, with commits | `ddc5abc`. Fake Marlin: TH0 auto-report on `M155 S<n>` from a model or script, `M105` answering `ok C:<t> /0.00 @:0` (bare `ok` for a dead sensor), and a timeline of every line received, including `M106`, `M107`, `M355` and `M84`. `tests/thermal_box.py`: a first-order light-bed model driven by light and blower levels, fitted to TL-MFDIG-03 R2 (37.7 °C at P128 with blower 255; past 48 °C in 6.5 min with the blower off; 10 s dead time), plus scripted TH0 ramps and dropouts. Tests drive the pure modules with simulated time and the node with timers at 1/10 of HW1's. |
| Config keys added, with their placeholder values | `7e3399c`. `supervisor`: `report_interval_s` 2, `stale_reports` 3, `stale_query_s` 10, `runaway_c` 55, `runaway_rise_c` 0.2, `runaway_window_s` 30 (operator's rule), `ceiling_c` null (operator decision pending), `tick_s` 0.5. `supervisor.blower`: `setpoint_c` 40.0, `kp` 30, `ti_s` 180, `min_level` 64, `kick_level` 255, `kick_ms` 500, `override_c` 3, `cool_off_c` 30, `deadband_levels` 8, `send_interval_s` 2. `job`: `link_timeout_s` 15, `light_idle_s` 60, `light_warmup_ms` 500, `warmup_max_s` 1200, `settle_band_c` 0.3, `settle_s` 300, `max_pause_s` 1800. `illumination.pwm_period_us` 998 (measured, TL-MFDIG-04 R2). `calibration`: the 16 §7.5 entries with source and flag. |

### Results

| Test | Status | Test names, result and evidence |
|---|---|---|
| JO-01 Submit validation | Not run | |
| JO-02 Happy path | Not run | |
| JO-03 Two-stage sweep | Not run | |
| JO-04 Map and leave-one-out | Not run | |
| JO-05 Warm-up | Not run | |
| JO-06 Pause and resume | Not run | |
| JO-07 Server link loss | Partial | `test_supervisor.LinkLossTests`: `test_tcp_drop_mid_move` (light off under 0.1 s after the TCP drop, `M410` from the watchdog, blower off below `cool_off_c`, reconnecting leaves the light off); `test_silent_session_holder` (light off and `M410` at `link_timeout_s` plus at most one tick; the next request restores the link, not the light); `test_a_request_in_flight_is_not_silence`. `test_supervisor_core.LinkAndLightTests`: `test_link_timeout_needs_no_request_in_flight`, `test_disconnect_turns_the_light_off_without_a_stop`. The blower follows the §9.3 light-off rule, not the curve the expected result names. Pending Part C: job `paused`, dataset in `active/`, no resume on reconnect. |
| JO-08 Setpoint control | (a) fails at the shipped gains (finding 6); (b), (c), (d) and the rules pass | 2026-12-11, at the gains `hw1-marlin.yaml` ships (`kp` 30, `ti_s` 180, `min_level` 47), against the model refitted to R1: `test_blower.SetpointControlTests`: `test_a_warm_up_holds_min_level_until_the_setpoint` (the blower holds `min_level` until TH0 reaches the setpoint; the override is not reached; ±0.3 °C from 40 min), `test_a_overshoot_at_most_1_c` (**expected failure**: 1.45 °C from 23 °C), `test_b_holds_for_a_simulated_hour` (±0.3 °C; `M106` at most every 2 s and only past the deadband or at a limit), `test_c_setpoint_step_settles_without_windup`, `test_d_unreachable_setpoint_saturates` (36 °C: 255, `saturated` after `ti_s`, TH0 at the model's full-blower 37.4 °C), `test_never_below_min_level_with_the_light_on`, `test_light_off_runs_full_until_cool_then_stops`, `test_override_at_setpoint_plus_override_c`, `test_client_request_raises_never_lowers`. `FourWireFanTests` (`min_level` 0, no kick). `ModelMatchesBench`: the model against R1. Before 2026-12-11 these ran at a test gain of 135 against the earlier model (finding 1). |
| JO-09 Light rules | Partial | `test_supervisor.SupervisionTests`: `test_jo09_requests_go_through_the_supervisor` (`io.backlight`, `io.output name=backlight` and `name=led_fan` as requests), `test_jo09_light_idle`, `test_jo09_fault_turns_the_light_off`; stale TH0 in JO-10. `test_supervisor_core.LinkAndLightTests.test_light_idle`, `test_fault_turns_the_light_off`. Pending Part C: job end and pause. |
| JO-10 Stale TH0 | Pass | `test_supervisor.StaleSensorTests`: `test_a_reading_after_m105` (light off three intervals after the last report, blower 255 and `M105`; the reply keeps the relay and the light stays off), `test_b_no_reading_drops_the_relay` (drop at three intervals plus `stale_query_s`, `THERMAL_SENSOR` with the last reading and its age, `power` event `thermal_sensor`, last reading in `telemetry.jsonl`, relay stays off). `test_supervisor_core.StaleSensorTests` at HW1's unscaled values, and `test_no_first_reading`. `SupervisionTests.test_jo10_light_needs_a_fresh_reading`. |
| JO-11 Runaway | Partial | `test_supervisor_core.RunawayTests` at HW1's unscaled values: `test_rule`, `test_a_rising_with_the_blower_at_255_drops`, `test_b_flat_at_55_does_not_drop`, `test_c_blower_below_255_does_not_drop`, `test_d_ceiling` (ceiling on and off). `test_supervisor`: `RunawayTests.test_a_runaway_drops_the_relay`, `FlatTests`, `CeilingTests`, `CeilingOffTests`. Relay dropped, `THERMAL_RUNAWAY` latched, `power` event `thermal_runaway` or `thermal_ceiling`. Pending Part C: job failed, dataset in `incomplete/`. |
| JO-12 Serial loss | Partial | `test_supervisor.SerialLossTests.test_serial_loss_drops_the_relay`: relay dropped, `DISCONNECTED` latched, `power` event `serial_lost`. Pending Part C: job failed, dataset in `incomplete/`. |
| JO-13 Failure table | Not run | |
| JO-14 Restart mid-job | Not run | |
| JO-15 Transfer and ack | Not run | |
| JO-16 Motors through pause | Not run | |
| JO-17 Config and contracts | Not run | |
| JO-18 Lost controller reply | Not run | |
| JO-19 Light-off behind a stuck command | Partial | `test_supervisor.StuckCommandTests`, with a move held unanswered and no keepalive: `test_link_loss_behind_a_held_line` and `test_stale_th0_behind_a_held_line`. Each light-off went out without the motion lock; unacknowledged, the relay dropped at `light_off_timeout_s` with `LIGHT_OFF_TIMEOUT` latched and `power` cause `light_off_timeout`. Pending Part C: pause. |
| JO-20 Blower start from off | Pass | `test_blower.KickTests`: `test_first_m106_is_the_kick_then_the_controller`, `test_no_kick_when_already_running_or_disabled`, `test_kick_against_a_hot_box_is_full`. `test_supervisor.SupervisionTests.test_jo20_light_on_kicks_the_blower_first`: on the fake Marlin `M106 P0 S255`, then `M355 S1 P128`, then the controller's level after `kick_ms`. |

### Findings

1. **The placeholder gains overshoot on the box model.** At `kp` 30 and `ti_s` 180 the model reaches 40.0 °C from 23 °C in 276 s, peaks at 42.33 °C (2.33 °C over; JO-08 (a) allows 1.0) and then holds 39.89 to 40.11 °C. The override at 43 °C is not reached. `kp` 60 peaks 1.51 °C over; `kp` 120 peaks 0.96 °C over, holds 40 ± 0.05 °C and sends 53 `M106` an hour instead of 31. The model is fitted to two TL-MFDIG-03 R2 numbers and a guessed dead time, so R1 on HW1 decides. R1 runs the placeholder gains, as the handoff asks; its peak should stay under the 45 °C bench limit.
2. **Server link with long commands.** DN-16 §5 said the link is up while the server "has sent any request within `link_timeout_s`". A `motion.home` or a focus sweep longer than 15 s would then lose the link and stop itself. The build counts a request in flight as activity and times out from the last request or reply. DN-16 §5 is changed, with a dated line in §17.
3. **A light-on needs a fresh TH0.** The node refuses it with `THERMAL_SENSOR` while TH0 is stale, the state in which §9.4 turns the light off. Also `relay.on` waits for the first `M105` reading. DN-16 §9.4 is changed.
4. **Text still describing the blower curve:** TP-MFDIG-05 JO-07's expected result, and DN-16 §15 Q2 and Q6 (answered by the operator, so left as they are). The build follows §9.3's light-off rule.
5. **TP-MFDIG-05 JB-02** lost "Check Marlin's stepper idle timeout on the HW1 build" when it was revised for R1. JO-16 tests the pause rule offline; nothing on the bench checks the timeout now. *Resolved 2026-12-11 (`cac45e2`): JB-02 checks it again, on the build in use. Finding 4's text is reworded in the same commit: JO-07, and DN-16 Q2 and Q6 with the operator's substance kept.*
6. **The model, refitted to R1, agrees with the bench: JO-08 (a) fails at the shipped gains** (2026-12-11, `d4c0336`). The first-order model overstated R1's overshoot twofold. `tests/thermal_box.py` is now two thermal masses (the LEDs and their aluminium, read by TH0; the glass, fiche and frame), fitted by `tests/fit_thermal_box.py` to `r1-hold-1-thermal.csv` with R1's recorded light and blower levels as inputs: RMS 0.21 °C over 41 minutes (the first-order model: 1.12 °C). Under the controller at R1's settings (`kp` 30, `ti_s` 180, `min_level` 64, room 21.5 °C) it overshoots 1.08 °C (R1: 1.12) and meets the JO-05 warm-up rule at 25.4 min (R1: 23.8). Cross-check against TL-MFDIG-03 R2, not fitted: full blower at P128 settles at 37.4 °C from 23 °C (R2: 37.7); blower off, 45.6 °C at 6.5 min rising 1.7 °C a minute (R2: 48.9 °C, 2.3), an extrapolation, since R1 never ran the blower below 64 lit. At the shipped `min_level` 47 the model overshoots 1.45 °C from 23 °C (1.25 °C from 21.5 °C), over JO-08 (a)'s 1.0 °C; `test_a_overshoot_at_most_1_c` is marked an expected failure until the gains change. The same model, from 23 °C, for other gains (5015 blower only; HW1.5's 9733 will differ):

   | `kp` | `ti_s` | Overshoot | Warm-up rule met |
   |---|---|---|---|
   | 15 | 180 | 2.40 °C | 31.1 min |
   | 30 | 180 | 1.45 °C | 24.3 min |
   | 30 | 360 | 1.85 °C | 33.5 min |
   | 60 | 180 | 0.82 °C | 20.0 min |
   | 60 | 360 | 1.06 °C | 28.6 min |
   | 120 | 180 | 0.44 °C | 15.7 min |

   The overshoot comes from the integral starting at `min_level` and the proportional term being too weak to act before TH0 passes the setpoint. Halving `kp` or doubling `ti_s`, the remedies in `handoff-supervisor.md` Part 2 step 5, raise it on this model; raising `kp` lowers it. For the architect.
7. **A 4-wire blower may idle at level 0** (2026-12-11, `c5577b2`). The loader required `min_level` ≥ 1; HW1.5's 9733 idles at PWM 0. `min_level` 0 with `kick_ms` 0 now loads and runs (the fan idles until TH0 nears the setpoint). DN-16 §9.3 notes it. No blower number is hard-coded in `agent/supervisor/`: `min_level`, the kick, `kp`, `ti_s` and `override_c` come from the config.
8. **The fake Marlin's `M84` follows upstream 2.1.2.10** (2026-12-11, `780f6cd`), because the HW1.5 merge was not yet pushed to `akreager/Marlin` (`MPSM_Microfiche_Scanner` is still 2.1.2.1). `M84 S<n>` answers a bare `ok`; `M84 S0` means no timeout; bare `M84` waits for the planner, then disables the steppers. With `DEFAULT_STEPPER_TIMEOUT_SEC 0` the steppers stay energized until a nonzero `M84 S` sets a timeout, which only queued moves and `M84 S` reset. Recheck against the fork once the merge is pushed.

## Phase B — HW1 bench

Not started. The procedure is pending a dated revision of TP-MFDIG-05.

## HW1, run R1 (Phase B, early): blower and setpoint

Procedure: `handoff-setpoint-supervisor.md` Part B (TP-MFDIG-05 JB-02).

### Run block

| Field | Entry |
|---|---|
| Date and people | 2026-12-08 UTC, 02:43 to 03:32 (evening of 2026-12-07 locally). Allen at the bench; Claude (coding role) at the workstation. |
| Node, image and config | HW1. `mfdig-node-TL05R1-0c80995` (code as `3f08043`), deployed by the operator with `deploy-r1.sh`: SHA-256 matched on both hosts, every status check PASS, confirmed over the socket. `node-TL05R1.yaml`: `hw1-marlin.yaml` at that commit with the 16-period camera controls of `node-TL04R4-V2.yaml`, so the supervisor ran the placeholders: setpoint 40.0 °C, `kp` 30, `ti_s` 180, `min_level` 64, kick 255 for 500 ms, `deadband_levels` 8, TH0 every 2 s. Log `serve-TL05R1-1.log` at DEBUG. |
| Driver and evidence | `r1.py` (`blower`, then `hold --room 21.5`). Files in [`assets/images/HW1-2026-12-07-TL05-R1/`](../assets/images/HW1-2026-12-07-TL05-R1/) with `SHA256SUMS`: per-report CSV `r1-hold-1-thermal.csv` (TH0, setpoint, error, level, output, limit, saturated, mode), `r1-hold-1-stills.csv`, the summaries, the console and the serve log. `r1-hold-1.jsonl` (1.04 MB) is in `~/Documents/mfdig/evidence/HW1-2026-12-07-TL05-R1/`, listed in `SHA256SUMS.evidence`. |
| Room | 21.5 °C, taken from TH0 with the box idle; no separate thermometer. |

### Blower minimum and kick (Q3)

By ear, the operator's choice. Light off, steps of 8, 3 s at each level before the question.

| Test | Result |
|---|---|
| From off, stepping up from 16 | Starts at 40; not at 32 |
| From 255, stepping down | Still turning at 39; stopped at 31 |
| From off, 500 ms at 255, then the level | Starts at 40; not at 32. The kick did not lower the start level. |
| `min_level` | 31 + 16 = **47**, set in `hw1-marlin.yaml` |
| Kick | Not needed: from off the blower starts at 40, below 47. `kick_level` 255 and `kick_ms` 500 stay as placeholders, kept as margin, for the architect. |

### Setpoint hold at P128

Setpoint 40.0 °C, placeholder gains, cold start at TH0 21.55 °C. The light came on at 02:50:46 UTC after the kick; 30 minutes from the first reading at or above 39.7 °C.

| Measure | Result |
|---|---|
| Time to 39.7 °C; to 40.0 °C | 364 s; 380 s. The blower held `min_level` (64) through the warm-up. |
| Overshoot | Peak 41.12 °C at 534 s: **1.12 °C**. The override (43 °C) was not reached; never saturated. |
| Settling | Within ±0.5 °C from 18 min after light-on; within ±0.3 °C from 19 min, except one reading of 40.33 °C at 29 min; within ±0.2 °C from 21 min. Reading to reading, TH0 moved 0.01 to 0.04 °C. |
| Band, last 20 minutes | 40.02 to 40.65 °C (SD 0.13). Last 15 minutes: 40.02 to 40.33 °C. |
| Blower | 64 to 178. Last 20 minutes 162 to 178; it held 40 °C at 170 to 178, still creeping up. 15 changes while lit, all upwards, each 8 or 9 levels, at least 16 s apart. |
| `M106` sends while lit | 15 in 36 minutes |
| Light off | Blower 255; TH0 from 40.05 °C to below 30 °C in about 1.75 minutes, then the blower stopped. TH0 rebounded to 31.0 °C within 30 s and was 29.8 °C after 5 minutes; the blower stays off, by design. |
| Stills | 107 centre 512 × 512 stills, one every 20 s (15 972 µs, gain 1.0), which also kept `light_idle_s` from switching the light off. Mean level through the fiche 48.65 with TH0 below 30 °C, 47.25 while held at 40 °C: about 3 % less light, steady at 47.1 to 47.3 once held. At 34.5 minutes the operator removed the fiche from the plate (operator, 2026-12-08); from then the bare backlight saturates the still (254). |
| Node | No fault, no lost reply, no warning in the serve log during the hold. The driver dropped the relay after 5 minutes of cooling. |

**Step 4, oscillation:** none. The level never swung (16 levels in the last 20 minutes, all upwards), and TH0 came down from the overshoot monotonically. The band over the last 20 minutes is 0.63 °C wide, inside ±0.5 °C of its middle but up to 0.65 °C above the setpoint, because the window starts on the overshoot's slow tail. `kp` was not halved: halving it would raise the overshoot and slow the settle. The driver's summary prints `oscillates: true` on the setpoint reading; this record replaces that verdict. For the architect.

**Step 5, saturation:** no.

### Findings

- **R1-1. Slow settle with the placeholder gains.** At `kp` 30 and `ti_s` 180 the integral moves 0.17 levels/s per °C of error, so the last tenths take many minutes. The JO-05 warm-up rule with the placeholders (within `settle_band_c` 0.3 °C for `settle_s` 300 s) would have been met at 23.8 minutes, after `warmup_max_s` (20 minutes): on this run the warm-up would have timed out. Part C's warm-up values or the gains need the architect's review.
- **R1-2. Overshoot 1.12 °C at the placeholder gains**, against JO-08 (a)'s 1.0 °C. The blower holding `min_level` until TH0 neared the setpoint is as JO-08 (a) expects.
- **R1-3. The box model is pessimistic.** At the same gains it predicted 2.3 °C overshoot and 39.7 °C at 268 s; the bench gave 1.12 °C and 364 s. With R1's `min_level` of 47 the model needs `kp` 135 for JO-08 (a), so the offline test gain is now 135. Refit the model from `r1-hold-1-thermal.csv` before it is used to choose gains.
- **R1-4. The LED output falls about 3 % from 21.5 °C to 40 °C** at P128 and is steady once TH0 is held.
- **R1-5. After the light goes off, TH0 rebounds about 1 °C** above `cool_off_c` once the blower stops. The blower restarts only at `setpoint_c + override_c`, as §9.3 says.
- **R1-6.** Marlin's stepper idle timeout was not checked: R1 does not move, and JB-02 no longer asks for it (Phase A finding 5).
