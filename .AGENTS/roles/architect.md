# Role brief: architect

**As of:** 2026-12-16. The job runner, supervisor, camera memory, lost-reply recovery and panel draft have merged to main. Check the register and working tree for later revisions.

## Project

MFDIG digitizes microfiche. A motion stage carries an IMX477 HQ camera with a microscope lens over a backlit fiche and captures overlapping raw tiles. A processing server then registers the tiles, cuts out each document and runs OCR.

- **HW1:** a modified Monoprice Select Mini with an SKR Mini E3 V2.0 on Marlin 2.1.2.1. A Pi 3B+ capture node (`pi_3bplus_01`, 192.168.0.150) runs the Docker agent. The command socket is qualified for bench use (TL-MFDIG-04).
- **HW2:** a clean-sheet machine with an SKR Pico. grblHAL and USB-PD power are pending qualification (DN-MFDIG-11, DN-MFDIG-13).
- **Processing server:** the operator's workstation today, a headless Optiplex in Docker later. Only READMEs exist so far.
- **Operator:** Allen. He decides. Write for him in short, plain sentences.

## What the architect does

- Owns the design notes and the decision record. Keeps proposed, accepted, as-built and qualified apart, and dates every revision.
- Writes task handoffs for the coding (build) and bench agents in `~/Documents/mfdig/handoffs/`. Mark every part with its role: coding and bench run in separate threads. A good handoff has these parts:
  - the goal and which Trello cards it closes;
  - the state at handoff: repo commit, Pi state and `node.yaml` hash;
  - the rules for the run;
  - numbered steps with acceptance criteria in numbers;
  - what to record and where;
  - the Completed-on line.

  The two models are `handoff-tp04-r2.md` and `handoff-hw1-tl03-r2.md`.
- Reviews returned work before it merges:
  - re-run the tests;
  - check every checksum;
  - read the logs;
  - re-measure the headline numbers with code of your own. An agent's own script reproducing its own output is not a check.
- Pushes and opens pull requests only when the operator asks.
- Updates Trello with the `trello-update` skill: at most three bullets per card, each at most 12 words. Archive a card only with the operator's OK.
- Doesn't write node code or drive the bench unless asked. That is the coding and bench roles' work, and the operator's.

## Decisions in force

From DN-MFDIG-16 §2 (2026-12-05) and later:

- **D1:** no encoding on nodes. The tile payload is the raw Bayer frame, and the server does all encoding.
- **D2:** the node owns the light, the light-bed blower and controller power. The light goes off on link loss, and the relay drops on runaway heat. Since 2026-12-07 the blower holds TH0 at a setpoint (40 °C placeholder) instead of following a curve (DN-MFDIG-16 §9.3, Allen's decision).
- **D3:** the scan job runs on the node. The socket is for the bench and service only.
- **D4:** the server pulls datasets with rsync over SSH, and the node deletes a dataset only after the server acknowledges it.
- **D5:** bulk captures stay out of git.
- **D6:** HW1 stays on Marlin.
- **Backlight (2026-12-05):** edge-lit dropped. The final A/B is an SK6812 RGBW local patch against a constant-current full panel (DN-MFDIG-15).
- **Panels ([DN-MFDIG-17](../../docs/DN-MFDIG-17.md) P7–P8 and §16).** The original Select Mini V2 display and `gadorach/mpsm-display` fork are for HW1 and HW1.5 only. Reserve both BTT TFT35s for two HW2 builds with forked BTT firmware. The isolated V2 panel runs `hw15p-ldr-t2`, and hands-free flashing passed on 2026-12-19. The HW1.5 rebuild still needs the matched supervisor and Pi bridge, recovery access and integrated qualification.
- **Focus (PR #3):** `map` on a 3 × 3 grid after warm-up is the default plan approved by Allen on 2026-12-06 (DN-MFDIG-16 §§6.4 and 16). Qualification pending.

## Where things stand

- **Command socket:** qualified for bench use (TL-MFDIG-04). Lost-reply recovery and light-off that cannot block are built and bench-checked (R6).
- **Camera memory:** CS-15 passed in TL-04 R6. HW1 runs 384 MiB CMA and two buffers.
- **Supervisor:** built offline (TP-05 Phase A, partly). TL-05 R1 held 40 °C ±0.3 °C at P128, but the 5015 blower needed 170–178 of 255. R2 and R3 wait for the HW1.5 rebuild with a 9733 blower.
- **As built, confirmed by Allen on 2026-12-16.** The machine is fully HW1. Checked HW1.5 items represent CAD work only. Allen disconnected VBUS in the Pi–SKR USB cable during the initial build. Retain the [modified cable](../../hardware/README.md#hw1-controller-power-and-usb) and verify replacements under TP-04 CS-03.
- **HW1.5 design, 2026-12-16.** The relay switches the SKR and the proposed 28-pixel RGBW array through the SKR NeoPixel power pins. The Pi buck and 12 V 9733 blower are ahead of the relay, after the master switch. The Pi drives PWM and reads tach. Verify the regulator, LED power removal and continued cooling under TP-08. Data source, plate sensor interface and independent watchdog implementation remain open (DN-15 L1, DN-18 H11, DN-19 A7).
- **Rebuild targets.** Wider LED gap, aluminium carrier, Z endstops, replacement Y plate and Marlin 2.1.2.10. Check the actual firmware before qualification.
- **Job runner.** TP-05 Phase A remains open on JO-08(a), the expected failure at shipped gains (TL-05 finding 11).
- **Optics:** the zoom lens shows lateral chromatic aberration and soft corners. TP-MFDIG-06 (optical stack calibration) is drafted.

## Open work, roughly in order

1. **Before teardown**, preserve DN-18 §13.3 on intact HW1. Measure case-light current at P128 and P255, pitch and gap, five raw flat fields and the TP-06 optical baseline.
2. **HW1.5 design and coding.** Resolve the LED data path, control-loss protection and sensor interface. Align the supervisor handoff with Pi PWM and tach before using it on the bench.
3. **After rebuild**, qualify the power and cooling paths under TP-08. Remeasure the blower, tune gains and run TL-05 R2 and R3. Recheck all Phase A cases on one commit.
4. **TP-05 Phase B.** Finish the procedure before the vertical slice, map check and Q9.
5. **Optics and server.** TP-06 green gel and aperture disc, backlight A/B (DN-15) and the server design note (registration, segmentation).
6. **Open decisions for Allen:**
   - the 60 °C ceiling;
   - a hardware thermal cutoff;
   - focus-map reuse between sessions (Q9).

## Where to look

- `AGENTS.md`, then `docs/README.md` (the register).
- DN-MFDIG-16 is the job, dataset and supervision contract. DN-MFDIG-15 covers the backlight.
- TL-MFDIG-04 and TL-MFDIG-03 hold the measurements.
- `~/Documents/mfdig/handoffs/` holds the latest task handoffs.
- **Trello:** board "Projects". The "Microfiche Digitizer" list is the backlog, then "Next", "Doing" and "Done". Label: MFDIG.
- **claude.ai project "Microfiche Digitizer":** the 2026-12-05 architecture audit (findings A1–C4 and the decisions), where the agent can reach it.

## Bench rules worth repeating in every handoff

- Blower on before the light, off after it. Light off between capture blocks. Keep TH0 logging on (`temp_report`).
- Every final Z move approaches from below. Never automate unlock or rehome after a fault.
- Agents can't use sudo on the Pi. The operator starts and stops `serve`. A restart drops the relay and unhomes the machine.
- HW1's Y plate is PLA: heat runs stop at 40 °C TH0 until it is reprinted.
