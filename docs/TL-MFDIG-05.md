# TL-MFDIG-05 — Scan job and node supervision qualification log

**Status:** Not started.  
**Paired plan:** [TP-MFDIG-05](TP-MFDIG-05.md)

## Phase A — offline

### Run block

| Field | Entry |
|---|---|
| Date, agent, branch and commit | |
| Command and test count | `cd capture-node && python3 -m unittest discover -s tests` |
| Python and package versions | |
| Simulator changes, with commits | |
| Config keys added, with their placeholder values | |

### Results

| Test | Status | Test names, result and evidence |
|---|---|---|
| JO-01 Submit validation | Not run | |
| JO-02 Happy path | Not run | |
| JO-03 Two-stage sweep | Not run | |
| JO-04 Map and leave-one-out | Not run | |
| JO-05 Warm-up | Not run | |
| JO-06 Pause and resume | Not run | |
| JO-07 Server link loss | Not run | |
| JO-08 Setpoint control | Not run | |
| JO-09 Light rules | Not run | |
| JO-10 Stale TH0 | Not run | |
| JO-11 Runaway | Not run | |
| JO-12 Serial loss | Not run | |
| JO-13 Failure table | Not run | |
| JO-14 Restart mid-job | Not run | |
| JO-15 Transfer and ack | Not run | |
| JO-16 Motors through pause | Not run | |
| JO-17 Config and contracts | Not run | |
| JO-18 Lost controller reply | Not run | |
| JO-19 Light-off behind a stuck command | Not run | |
| JO-20 Blower start from off | Not run | |

### Findings

None yet.

## Phase B — HW1 bench

Not started. The procedure is pending a dated revision of TP-MFDIG-05.

## HW1, run R1 (Phase B, early): blower and setpoint

Not started.
