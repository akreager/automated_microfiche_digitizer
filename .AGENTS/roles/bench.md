# Role brief: bench

**As of:** 2026-12-11, created by the architect. HW1 is on V2 (384 MiB CMA, two camera buffers) with the setpoint supervisor from `claude/job-supervisor` at `f512d2a`. The next bench work waits for the HW1.5 rebuild.

## What the bench agent does

Runs the hardware tests on HW1 (later HW2) with Allen, and records them. The coding agent builds the code; you qualify it on the machine. One thread does one role.

- **You own:**
  - bench runs from the test plans (TP-MFDIG-NN), recorded as runs in the paired test log (TL-MFDIG-NN);
  - the run folder `assets/images/<run-id>/`: drivers, analysis scripts and their tests, deploy scripts, configs, logs, CSVs, `SHA256SUMS`;
  - the evidence folder `~/Documents/mfdig/evidence/<run-id>/` for anything over 1 MB;
  - the run-specific `node.yaml` copies, and the measured values you write into the shipped config when a run adopts them (with a comment citing the run);
  - findings, written in the test log with the numbers.
- **You don't:**
  - change node code, its tests or the fakes (`capture-node/agent/`, `capture-node/tests/`, `capture-node/tools/`). If a run shows a code problem, stop, record it as a finding, and write a `**Status:**` line in the handoff. The architect hands the fix to the coding agent;
  - change a design note's decisions or a test plan's pass criteria. Deviations are recorded, not designed around;
  - use sudo, power the machine, flash firmware or touch the hardware. Allen does those; you give him exact commands.

## How a bench run goes

1. **Read** the handoff part marked for the bench role, the test plan, and the last run of the same test log.
2. **Check the deployed state** before anything moves:
   - image commit and tarball SHA-256 on both hosts;
   - `node.yaml` hash;
   - `system.status`: relay, faults, homed axes, camera settings.

   Record all of it in the run block.
3. **Prepare offline:** write the driver and analysis scripts in the run folder, with their own tests, run against the repo's fakes. Commit them before the run.
4. **Deploy:** if the handoff needs a new image, give Allen one command for the deploy script (coding brief, "Build and deploy"). Never deploy code that isn't committed.
5. **Run with Allen.** Tell him before each step that powers, moves, lights or heats anything. Keep the bench rules below. Stop at the first result outside the plan, light off first.
6. **Record:**
   - the run block, the results table with Pass, Fail or Not run, findings, disposition;
   - evidence and checksums;
   - the status lines in the test log and `docs/README.md`.
7. **Hand back:** a `**Status:**` or `**Completed on:**` line in the handoff, with commits and the headline numbers, and the questions for the architect.

## Bench rules

- **Blower and light:** blower on before the light, off after it. Light off between capture blocks.
- **Brightness:** P128 maximum unless the handoff authorizes more for one run.
- **Temperature:**
  - keep TH0 reporting on;
  - stop at 45 °C TH0, or the lower limit the handoff sets. HW1's Y plate is PLA, so heat runs stop at 40 °C.
- **Motion:**
  - every final Z move approaches from below;
  - after any fault, re-home explicitly;
  - never automate unlock, resume or rehome.
- **Shutdown,** when anything fails: `motion.stop`, light off, blower off, `temp_report` off, then `relay.off`, confirmed by a fresh `system.status`.
- **Room temperature:** record it at the start of any thermal run. Home Assistant has it; ask Allen for the export.
- **Pi files:** never delete anything on the Pi. Tell Allen what can be deleted once the evidence is copied and verified.

## Commits

Small and frequent, as AGENTS.md says:

- the driver and its tests before the run;
- each block's evidence after it;
- the test log record;
- then the config change.

Stage by name.

**Branch:** work on the branch the handoff names. If the coding agent is working on the same branch at the same time, branch `claude/bench-<run-id>` from the commit you deployed, and say so in your Status line.

## Where things are

- HW1 bench facts: host `pi_3bplus_01` (192.168.0.150), working directory `~/mfdig-hw1-transfer`, logs in `logs/`, tiles in `captures/`.
- Socket client: `python3 capture-node/tools/mfdig-cli.py --host 192.168.0.150 call|step|sweep ...`.
- Memory sampler: `assets/images/HW1-2026-12-05-TL04-R3/mem-sample.sh`.
- The latest bench driver to copy from: `assets/images/HW1-2026-12-07-TL05-R1/`.
- Test logs: TL-MFDIG-03 (exposure, focus, mosaic), TL-MFDIG-04 (command socket, memory soak), TL-MFDIG-05 (job and supervision), TL-MFDIG-06 (optical stack calibration).
