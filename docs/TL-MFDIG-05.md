# TL-MFDIG-05 — Scan job and node supervision qualification log

**Status:** Phase A in progress: the supervisor part (JO-07 to JO-12, JO-19, JO-20) ran offline on 2026-12-07; JO-08 and JO-10 and JO-20 pass, the rest pass except their job outcomes, which wait for the job runner (TP-MFDIG-05 Part C). R1 (Phase B, early) next.  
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
| JO-08 Setpoint control | Pass at test gains; (a) fails at the placeholder gains (finding 1) | `test_blower.SetpointControlTests` against the box model at `kp` 120, the other values HW1's: `test_a_warm_up_holds_min_level_then_overshoots_at_most_1_c` (overshoot 0.96 °C), `test_b_holds_for_a_simulated_hour` (±0.05 °C; `M106` at most every 2 s and only past the deadband or at a limit), `test_c_setpoint_step_settles_without_windup`, `test_d_unreachable_setpoint_saturates` (36 °C: 255, `saturated` after `ti_s`, box at 37.7 °C), `test_never_below_min_level_with_the_light_on`, `test_light_off_runs_full_until_cool_then_stops`, `test_override_at_setpoint_plus_override_c`, `test_client_request_raises_never_lowers`. `test_a_at_hw1_placeholder_gains` records `kp` 30: overshoot 2.33 °C. |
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
5. **TP-MFDIG-05 JB-02** lost "Check Marlin's stepper idle timeout on the HW1 build" when it was revised for R1. JO-16 tests the pause rule offline; nothing on the bench checks the timeout now.

## Phase B — HW1 bench

Not started. The procedure is pending a dated revision of TP-MFDIG-05.

## HW1, run R1 (Phase B, early): blower and setpoint

Not started.
