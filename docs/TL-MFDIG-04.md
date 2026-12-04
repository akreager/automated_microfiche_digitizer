# TL-MFDIG-04 — Capture-node command socket bench log

**Status:** Not started. Offline checks only, listed below.

**Paired plan:** [TP-MFDIG-04](TP-MFDIG-04.md)

## Offline checks, 2026-12-04 (not hardware)

On an amd64 workstation with Python 3.13, `python3 -m unittest discover -s capture-node/tests` ran 74 tests. All 68 new socket, controller, dialect, config, YUV and focus-sweep tests passed against both simulators. The 4 serial tests in `test_hw1.py` failed because this workstation rejects 250000 baud on a pty. They also failed on the unchanged tree. A temporary copy of those tests at 115200 baud passed. A separate process run of `fake_marlin.py`, `serve` and `mfdig-cli.py sweep` found the fake camera's peak, saved `still.full`, and turned the relay off on SIGTERM.

The arm64 image was not built in this session, so CS-01 is still open.

## Run block

| Field | Entry |
|---|---|
| Run ID, date, operator and image tag/digest | |
| Host OS release, kernel, Docker version | |
| `python3-picamera2` and `libcamera` versions | |
| `node.yaml` (attach), with the source of each machine value | |
| Fiche ID and focus window used | |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| CS-01 Image build | Not run | |
| CS-02 One-shot regression | Not run | |
| CS-03 Relay sequencing | Not run | |
| CS-04 Preconditions | Not run | |
| CS-05 Home, jog, limits | Not run | |
| CS-06 Backlight | Not run | |
| CS-07 Picamera2 in container | Not run | |
| CS-08 focus.step timing | Not run | |
| CS-09 ROI latency | Not run | |
| CS-10 Watchdog and stop | Not run | |
| CS-11 Fault inhibit | Not run | |
| CS-12 Focus sweep and tile | Not run | |
| CS-13 Memory | Not run | |

### focus.step timing

| Z (mm) | t_motion_complete | t_settle_end | t_exposure_start | Margin (ms) | Frames discarded | Score |
|---:|---:|---:|---:|---:|---:|---:|
| | | | | | | |

### still.roi latency

| Backend | ROI | Samples | Median capture_ms | Min | Max |
|---|---|---:|---:|---:|---:|
| | | | | | |

**Disposition:** Pending.
