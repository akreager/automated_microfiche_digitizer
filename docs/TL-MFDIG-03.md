# TL-MFDIG-03 — Assembled capture and backlight test log

**Status:** In progress. HW1 saved two stationary full-resolution stills on 2026-12-03. In run R2 on 2026-12-05, BL-01 passed with focused raw fine-text tiles, 16 PWM periods (15980 µs) were adopted as the exposure, five-point focus answered DN-MFDIG-16 Q5 with `per_tile`, and a 3 × 3 raw mosaic recorded the HW1 baseline for BL-07. BL-02 to BL-06, and BL-07's finalist comparison and warm repeat, are pending.

**Record update (2026-12-06)** — Allen approved the subsequent `map` plan in the [Q5 decision](DN-MFDIG-16.md#16-answers-from-the-operator). R2 did not qualify that plan.

**Paired plan:** [TP-MFDIG-03](TP-MFDIG-03.md)

## HW1-2026-12-03 — First stationary captures

Allen tested the assembled HW1 with the Raspberry Pi 3B+, a fresh Raspberry Pi OS Lite installation, the CSI-connected HQ camera and the SKR Mini E3 V2.0. On the Pi, both the transferred image archive and launcher passed the supplied checksum check. Docker loaded `mfdig-capture:hw1` and its `gcode` and `capture` commands were available.

| Check | Observation |
|---|---|
| Stationary USB query | `/dev/serial/by-id/usb-LeafLabs_Maple-if00` resolved to `/dev/ttyACM0`. `M115` returned Marlin 2.1.2.1, build `Dec 16 2023 22:16:45`, machine `Microfiche Digitizer`, and a final `ok`. The firmware advertised case-light switching and brightness control. |
| CSI acquisition | libcamera `v0.8.0+rpt20261104` registered the IMX477 on the VC4 pipeline using Unicam `/dev/media0` and ISP `/dev/media1`. It configured 2028 × 1520 first, then selected the 4056 × 3040 still stream with 12-bit Bayer sensor input. The log ends with `Still capture image received` and `first_01.png`. |
| Saved files | Both original PNGs decode as 4056 × 3040, 8-bit RGB. [first.png](../assets/images/HW1-2026-12-03/first.png) is very dark. [first_01.png](../assets/images/HW1-2026-12-03/first_01.png) is brighter and visibly out of focus. Neither shows readable text. |

On 2026-12-04 Allen confirmed using `M355 S1 P10` for the HW1 backlight. This switches the light on at 10 out of 255 (about 3.9% of Marlin's brightness range). The run record does not identify the setting for either individual frame. [Exact Pi command](../capture-node/README.md#set-the-hw1-backlight)

The [capture command](../capture-node/agent/hw1.py) invokes `rpicam-still --nopreview --timeout 2000 --encoding png --width 4056 --height 3040` with a temporary output path. The operator transcript contains the output filename but omits the capture shell invocation, host OS release, exposure, gain, Z position and fiche ID. [Console excerpts](../assets/images/HW1-2026-12-03/bringup.log) · [Original file checksums](../assets/images/HW1-2026-12-03/SHA256SUMS)

**BL-01 is partial.** The stationary capture and file checks passed. Allen reported no way to drive Z for focusing during this run. The next run needs operator-controlled Z and a focused fine-text tile that includes clear base and a dense region. Record the actual OS release, command, exposure, gain and Z with that tile. BL-02 through BL-07 were not run. No axis movement, settling or backlight comparison was tested.

## HW1-2026-12-05 — run R2: exposure trial, five-point focus and 3 × 3 mosaic

R2 ran on HW1 on the evening of 2026-12-05 local time, from 01:14 to 02:09 UTC on 2026-12-06. It compares 8 and 16 case-light PWM periods of exposure, sweeps focus at the fiche's four corner frames and its centre to answer DN-MFDIG-16 Q5, and takes a 3 × 3 raw mosaic with four revisits of the centre tile and a repeat of the first. The node ran the image from `577d388`, as in TL-MFDIG-04 R3. Allen started and restarted `serve`. Claude drove the socket from the workstation with [tl03r2-run.py](../assets/images/HW1-2026-12-05-TL03-R2/tl03r2-run.py), which logged every call to [calls.jsonl](../assets/images/HW1-2026-12-05-TL03-R2/calls.jsonl), and read the logs over SSH. Every call returned `ok`. Timestamps are UTC.

Run evidence is in [HW1-2026-12-05-TL03-R2](../assets/images/HW1-2026-12-05-TL03-R2/SHA256SUMS). The 23 raw tiles with their sidecars, the sweep ROIs, the overview frames, the full 1:1 exposure crop and the mosaic preview are in `~/Documents/mfdig/evidence/HW1-2026-12-05-TL03-R2/` and listed in [SHA256SUMS.evidence](../assets/images/HW1-2026-12-05-TL03-R2/SHA256SUMS.evidence).

| Log | Blocks | `node.yaml` SHA-256 |
|---|---|---|
| [serve-TL03R2-1.log](../assets/images/HW1-2026-12-05-TL03-R2/serve-TL03R2-1.log) | Allen's set-up session, start, 8-period exposure | `6b9350e4…`: [node-R2-2.yaml](../assets/images/HW1-2026-12-05-TL03-R2/node-R2-2.yaml), 7990 µs |
| [serve-TL03R2-2.log](../assets/images/HW1-2026-12-05-TL03-R2/serve-TL03R2-2.log) | 16-period exposure, overview, focus, mosaic, drift, re-home check, shutdown | `34241d80fc8cb235e416eaa8e13f91e92b17bd814802ebfd639ba418ec9aa884`: [node-TL03R2-16p.yaml](../assets/images/HW1-2026-12-05-TL03-R2/node-TL03R2-16p.yaml), 15980 µs |

`serve-TL03R2-1.log` is the part of the Pi's `serve-R3-1.log` after line 1525, which ends the copy committed with TL-MFDIG-04 R3. `serve` had kept running since R3.

**Fiche.** Between 00:57 and 01:01 UTC, before this run, a client on the Pi itself switched the relay on, the machine was homed from the printer screen, and the relay went off at 01:01:20. The fiche had been changed since R3. The new fiche is a negative GM parts index, "Light Truck Body Group 16.000", fiche 14 of 19, with frames numbered 14-A1 onwards. Text is clear on dense film. At the R2 fine-text position the camera now sees index columns, not the R2 drawing labels, and the gap that was clear base in R2 is dense film. The exposure trial therefore measured the dense gap and a noise curve over flat regions, and the clear base was measured in a strip at the bottom of the c1 tile, at about X 91.1–97.4, Y 157.4–158.9.

**Start.** `relay.on` at 01:14:15.3 took 7.27 s, with no `CONTROLLER_NOT_READY`. `temp_report` on sent `M155 S30`, and the home ended at `after_home` X 93.9, Y 160.2, Z 42.7 at 01:14:44.8. TH0 read 23.04 °C at 01:14:52, before the light first went on. The room temperature was not read.

**Light and TH0.** The light was on seven times at P128, 1025.6 s in all. Each time the blower went on first and off last, and the light was off between blocks ([events.csv](../assets/images/HW1-2026-12-05-TL03-R2/events.csv), [th0.csv](../assets/images/HW1-2026-12-05-TL03-R2/th0.csv), [log-extract.py](../assets/images/HW1-2026-12-05-TL03-R2/log-extract.py)). TH0 ranged from 22.92 to 35.79 °C over the session.

| Block | Light on (UTC) | Duration | TH0 at on, at off |
|---|---|---:|---|
| 8-period exposure | 01:18:57.8–01:19:38.5 | 40.7 s | 23.1, 26.7 °C |
| 16-period exposure | 01:32:25.7–01:32:34.3 | 8.5 s | 23.5, 23.5 °C |
| Overview of the five points | 01:35:39.2–01:36:17.9 | 38.7 s | 23.9, 25.2 °C |
| Five-point focus | 01:47:23.2–01:53:53.2 | 390.0 s | 24.2, 35.1 °C |
| Mosaic | 01:54:52.9–01:56:20.3 | 87.4 s | 32.2, 34.8 °C |
| Drift re-sweeps | 01:57:05.2–02:01:06.1 | 240.8 s | 33.0, 35.7 °C |
| Re-home check | 02:01:49.7–02:05:29.1 | 219.4 s | 35.0, 35.8 °C |

TH0 is the last 30 s report before each switch.

**Homing.** The run homed four times: at the start, after the restart for 16 periods, and twice in the re-home check. Every home printed the finding-5 Z home-phase warning, with trigger phases 936, 824, 200 and 24. The set-up home before the run gave 520.

### Exposure trial: 8 against 16 PWM periods

At X 93.9, Y 150.0, a fine sweep from 38.97 to 39.37 mm in 0.02 mm steps on the 1024 × 1024 ROI at (1238, 88) peaked at Z 39.283 ([sweep](../assets/images/HW1-2026-12-05-TL03-R2/sweeps/exp08-fine.csv)). Neither TL-MFDIG-04 nor `serve-R2-2.log` records R2's ROI. It was reconstructed by finding R2's 1:1 labels crop in R2's tile and centring a 1024 × 1024 ROI on it. Tiles `tl03r2-exp08-a` and `-b` were taken at Z 39.28. Allen then restarted `serve` on `node-TL03R2-16p.yaml`, a copy of `node-R2-2.yaml` with `exposure_us: 15980`. After `relay.on`, `temp_report` and a home at 01:30:25, `focus.step` went back to Z 39.28 with no new sweep, and tiles `tl03r2-exp16-a` and `-b` were taken. [exposure-trial.py](../assets/images/HW1-2026-12-05-TL03-R2/exposure-trial.py) analysed them with `raw2png.load()` and R3's `tile-banding.py` ([output](../assets/images/HW1-2026-12-05-TL03-R2/exposure-trial.txt)).

| | 8 periods | 16 periods |
|---|---|---|
| Exposure requested, delivered | 7990 µs, 7986 µs (8.002 periods) | 15980 µs, 15972 µs (16.004 periods, 4 µs above 16 × 998 µs, within one 27.6 µs line) |
| Gain | Analogue 1.0, digital 1.00045 | Same |
| Highest raw value, tile a: B, Gb, Gr, R | 742, 1410, 1429, 718 DN | 1210, 2534, 2575, 1157 DN |
| Clipped sites, both tiles | 0 | 0 |
| Dense gap patch (1200, 1780, 1600 × 320): mean above black, temporal noise, SNR | 22.33 DN, 2.497 DN, 8.94 | 44.97 DN, 3.190 DN, 14.10 |
| Brightest flat sites: level, SNR | 915 DN, 64.7 | 1838 DN, 90.7 |
| Banding, a ÷ b row profile at 36.145 rows (neighbour median) | 0.050 % (0.055 %) | 0.085 % (0.043 %) |
| Banding over 20–60 rows: median, largest | 0.043 %, 0.110 % at 50.70 rows | 0.058 %, 0.174 % at 25.23 rows |
| Shift of b against a | −0.04 rows, −0.01 columns | −0.22 rows, −0.03 columns |

The noise is the a − b difference divided by √2, on the mean of the Gr and Gb sites. The signal doubled: the whole-tile green mean went from 123.43 to 246.87 DN above black (×2.000), and sites above 200 DN, registered between the two exposures, have a median ratio of 1.979. Across the restart and re-home, the 16-period image moved +4.43 rows and +2.17 columns against the 8-period one. In the [1:1 crop pair](../assets/images/HW1-2026-12-05-TL03-R2/exp08-exp16-crop-1to1-small.png) the index entries, for example "BUMPER, Fuel Door &" and "BULB, Dome Lamp", read equally well at both exposures, with less grain at 16 periods. The full 1200 × 900 crop pair is `exp08-exp16-crop-1to1.png` in the evidence folder, SHA-256 `111dd95265d80c4490b96bc1fcdc596c90150cda35ce3e56feb648310cd9a939`.

**16 periods adopted.** No site clipped. The highest raw value at the trial position was 2575 DN, and the highest in any of the run's 23 tiles was 2819 DN, at the centre point, against a guide of about 3300 DN. The banding residual stayed under 0.1 %, and the text read at least as well. `serve` ran the 16-period configuration for the rest of the run and was left on it.

### Five-point focus (DN-MFDIG-16 Q5)

With the light on, a full-sensor `y8` overview at each of the five points confirmed that each images the fiche. The frames are in `overview/` in the evidence folder. The five points were used at the positions in the handoff. Each sweep used a 1024 × 1024 ROI on fine text, chosen from the overview. At c1 and c2 the ROI is off-centre, so the plane fit uses the ROI centre in machine coordinates, from R1's scales.

Each point had a coarse sweep from 38.0 to 40.3 mm in 0.1 mm steps, then a fine sweep of ±0.2 mm around the coarse best in 0.02 mm steps, and a `still.full` at the fine peak. The light stayed on through the block. The coarse best ignored scores above Z 40.0, to keep clear of the dust plane near Z 40.5 (TL-MFDIG-04 finding 4). Only c3 showed a second maximum, a faint one at Z 40.1, about 1.2 mm above its fiche peak. [focus-plane.py](../assets/images/HW1-2026-12-05-TL03-R2/focus-plane.py) took the parabola vertex through the five samples around the fine best, and the focus depth as the Z range where the score stays at or above 90 % of the peak ([output](../assets/images/HW1-2026-12-05-TL03-R2/focus-plane.txt), [points](../assets/images/HW1-2026-12-05-TL03-R2/focus-points.json), [console](../assets/images/HW1-2026-12-05-TL03-R2/focus-console.txt)).

| Point | Stage X, Y (mm) | ROI (x, y) | ROI centre X, Y (mm) | Coarse best | Fine peak | 90 % depth | Tile Z | Highest raw value |
|---|---|---|---|---:|---:|---:|---:|---:|
| c1, first frame | 93.9, 160.2 | 2900, 100 | 96.43, 161.79 | 39.40 | 39.3598 | 195 µm | 39.36 | 2419 DN |
| c2 | 15.0, 160.2 | 1400, 600 | 14.79, 160.92 | 39.20 | 39.2078 | 198 µm | 39.21 | 2073 DN |
| c3, opposite corner | 15.0, 30.0 | 1516, 1008 | 15.00, 30.00 | 38.90 | 38.9516 | 177 µm | 38.95 | 2165 DN |
| c4 | 93.9, 30.0 | 1516, 1008 | 93.90, 30.00 | 39.50 | 39.5030 | 150 µm | 39.50 | 1990 DN |
| Centre | 54.5, 95.1 | 1516, 1008 | 54.50, 95.10 | 39.20 | 39.2097 | 182 µm | 39.21 | 2819 DN |

The sweeps ran from 01:48 to 01:53 with TH0 rising from 27.7 to 35.1 °C. Tiles are `tl03r2-focus-<point>.raw`; for example c1 is SHA-256 `2297361b6bc9702c140bed8d3f9b3b5049de7306a9e31622eeb0fac243da4afa`.

| Fit | Result |
|---|---|
| Spread of the five peaks | 551 µm (38.9516–39.5030), SD 205 µm, largest deviation from the mean 295 µm |
| Plane Z = aX + bY + c | a +4.339 µm/mm, b +0.388 µm/mm, c 38.9711 mm |
| Plane residuals | c1 −92, c2 +110, c3 −96, c4 +113, centre −35 µm; RMS 94 µm |
| Tilt over the points' span (81.6 × 131.8 mm) | X +354 µm, Y +51 µm |
| Extrapolated to a 105 × 148 mm fiche | X +456 µm, Y +57 µm, 513 µm corner to corner |
| Bilinear through the four corners | Centre predicted 39.2548, measured 39.2097: −45 µm |
| Tolerance, half the smallest 90 % depth | 75 µm |

**Q5 answer: `per_tile`.** The peaks are not within 75 µm of their mean, so `fixed` fails. The plane residuals reach 113 µm in a twist pattern, with diagonally opposite corners on the same side, so `plane` fails too. The bilinear check puts the centre 45 µm below the surface through the corners, so the fiche also bows. A focus map denser than five points, interpolated per tile, might meet the tolerance; this run did not test it.

### 3 × 3 raw mosaic

The mosaic used the grid in the handoff, centred on X 93.9, Y 150.0 with a 6.66 mm X pitch and a 4.80 mm Y pitch, staged from X 84.24, Y 142.20 and captured in serpentine order. With the light on, a fine sweep at m22 from 39.08 to 39.48 mm on the fine-text ROI peaked at 39.3994 ([sweep](../assets/images/HW1-2026-12-05-TL03-R2/sweeps/mosaic-m22-fine.csv)), and every tile used Z 39.40. This is a deviation: Q5 came out `per_tile`, and focus at this position had moved about 0.11 mm since the 8-period sweep, so the five-point plane was not used. Over the mosaic's 20.6 mm X extent the plane changes by about 90 µm. Each tile ran `motion.move`, `focus.step` to Z 39.40 on a 256 × 256 ROI at (1900, 1392), then `still.full`. Then m22 was revisited from −X, +X, −Y and +Y, each staged 3 mm away, and m11 was repeated from the staging point 47.4 s after the first m11, with TH0 up from 33.8 to 34.5 °C ([tiles](../assets/images/HW1-2026-12-05-TL03-R2/mosaic-tiles.json), [console](../assets/images/HW1-2026-12-05-TL03-R2/mosaic-console.txt)). m22 is SHA-256 `8ae7696efea2c719b775a102f042e4b45a4302e613261865813b1bd0bcc406e8`.

[mosaic-register.py](../assets/images/HW1-2026-12-05-TL03-R2/mosaic-register.py) registers the green sites of each pair, with Hann-windowed phase correlation on the overlap the commanded positions predict and a sub-pixel parabola, solves all 14 placements by least squares with m11 fixed, and fits scale, rotation, shear and one lost-motion term per axis ([output](../assets/images/HW1-2026-12-05-TL03-R2/mosaic-register.txt)). All 35 pairs registered; the weakest peak was 0.119, at 8.7 times the next peak, and none was rejected.

| Quantity | Result |
|---|---|
| Pair closure after least squares | RMS 0.55 px, largest 1.41 px |
| Scale | X 554.37 px/mm (1.804 µm/px), Y 542.79 px/mm (1.842 µm/px). R1 gave 548 and 570. |
| Rotation in the image | Machine X axis −0.705°, Y axis −1.185°, mean −0.945°. The axes are 0.48° out of square. |
| Lost motion, fit over all 14 tiles | X +90.5 µm, Y +18.9 µm |
| Lost motion, fit without m22 | X +73.6 µm, Y +18.4 µm |
| Lost motion, m22 revisits (m22-xp − m22-xm, m22-yp − m22-ym) | X +39.5 µm, Y +8.2 µm |
| Residual stage error | RMS 19.6 µm, largest 48.5 µm, at m22. Without m22: RMS 13.0 µm, largest 31.5 µm. |
| m11 repeat | −6.1 µm in X, −4.5 µm in Y (−3.36, −2.44 px) |
| Actual overlap | X 329.5–447.2 px (8.1–11.0 %), Y 433.3–436.0 px (14.3 %) |
| Search window for the stitcher | ±155 px in X and ±29 px in Y about the calibrated prediction: twice the sum of the largest residual (26.9, 4.0 px) and the fitted lost motion (50.2, 10.3 px). With R1's scales and no rotation, the largest pair error was 132.7 px. |

m22 is the outlier. It sits 20 px (36 µm) in X and 13 px (23 µm) in Y from m22-xp, which was approached the same way, from +X. The X lost motion therefore depends on more than the last move's direction. The 10 % overlap planned from R1's scales gave 14.3 % in Y, because Y is 542.8 px/mm, not 570. m22-yp is about 9 % less sharp than the other four m22 visits, and its 256 × 256 focus ROI scored 115 at capture, against 186–206 for the others. It is the only visit whose last move was −Y.

**Seams.** (Mean linear green of A ÷ mean of B) − 1 over each registered overlap, before any flat-field. A is the left tile of a row pair and the lower-Y tile of a column pair.

| Row pairs | Seam | Column pairs | Seam |
|---|---:|---|---:|
| m11 \| m12 | −0.65 % | m11 / m21 | −1.22 % |
| m12 \| m13 | −1.39 % | m21 / m31 | −1.39 % |
| m21 \| m22 | +0.80 % | m12 / m22 | −1.00 % |
| m22 \| m23 | −1.44 % | m22 / m32 | −1.50 % |
| m31 \| m32 | +1.87 % | m13 / m23 | −0.95 % |
| m32 \| m33 | −1.81 % | m23 / m33 | −1.22 % |

The mean magnitude is 1.27 %, and 10 of the 12 are negative. The quarter-scale preview, placed by the measured offsets with a cut at each overlap midline and no blending, shows no seam except a faint step at m22 | m23 ([seam crop](../assets/images/HW1-2026-12-05-TL03-R2/mosaic-seam-m22-m23-quarter.png)). The preview is `mosaic-preview-quarter.png` in the evidence folder, 3.2 MB, SHA-256 `a6ee4c8e8aca220b08d676a48e019059e8f294148ba0519c95111e393ae047b7`.

**Timing.** The nine tiles took 31.6 s, from the move to m11 to the reply to m33's `still.full`: 2.8 s of moves, 9.6 s of `focus.step` and 18.7 s of `still.full`, or 3.5 s per tile. Per tile, the move took 255–336 ms, `focus.step` 908–1309 ms, `capture_ms` 738–997 ms and `write_ms` 1215–1292 ms; `still.full` took 1976–2271 ms in all. The camera session stayed open through the block.

### Drift and re-homing

After the mosaic, every point was swept again, not only the centre, with the bed warm: centre, c4, c3, c2, then c1, each over ±0.3 mm in 0.02 mm steps. The table gives the parabola vertex, and in brackets the change in the 90 % band midpoint.

| Point | First pass (UTC, TH0) | Re-sweep (UTC, TH0) | Change |
|---|---|---|---:|
| c1 | 39.3598, 01:48, 27.7–30.5 °C | 39.3905, 02:00, 35.0–35.7 °C | +30.7 µm (+46.3) |
| c2 | 39.2078, 01:49, 31.3–32.4 °C | 39.2419, 01:59, 35.4–35.6 °C | +34.1 µm (+32.0) |
| c3 | 38.9516, 01:50, 32.4–33.5 °C | 38.9749, 01:58, 34.9–35.6 °C | +23.2 µm (+31.8) |
| c4 | 39.5030, 01:52, 33.9–34.6 °C | 39.5095, 01:57, 34.5–35.2 °C | +6.5 µm (+17.8) |
| Centre | 39.2097, 01:53, 34.6–35.1 °C | 39.2063, 01:57, 33.0–34.9 °C | −3.4 µm (+8.4) |

The points swept coldest moved most. The warm re-sweeps give the same Q5 answer: spread 535 µm, plane residuals up to 115 µm, and the centre 72 µm below the bilinear surface.

Then, at the fine-text tile, a fine sweep, a home, a sweep, a second home and a third sweep checked how much a re-home moves focus. This block was added to the plan.

| Sweep | UTC | TH0 | Home before it (trigger phase) | Peak | 90 % band width |
|---|---|---|---|---:|---:|
| 8-period exposure | 01:19 | 23.1–27.4 °C | 1 (936) | 39.2826 | 143 µm |
| Mosaic, m22 | 01:55 | 32.2–34.5 °C | 2 (824) | 39.3994 | 117 µm |
| Re-home check 0 | 02:02 | 33.5–35.3 °C | 2 (824) | 39.3927 | 153 µm |
| Re-home check 1 | 02:03 | 35.3–35.7 °C | 3 (200) | 39.3834 | 204 µm |
| Re-home check 2 | 02:05 | 34.6–35.8 °C | 4 (24) | 39.3711 | 118 µm |

Focus at this tile rose about 0.11 mm between the cold sweep after home 1 and the warm sweeps after home 2. The two later re-homes moved it by −9 and −12 µm. The 0.11 mm step is partly thermal, but this run cannot separate warm-up from the restart and home between those sweeps. Once warm, focus moved by at most 34 µm over about 10 minutes, within the 75 µm tolerance; the cold-to-warm change of about 0.11 mm is not. Focus should therefore be found after warm-up and after each power-up. Even then, one plane per session would miss by up to 113 µm on this fiche.

### Memory (CS-13 style)

[mem-sample.sh](../assets/images/HW1-2026-12-05-TL04-R3/mem-sample.sh) logged host memory, CmaFree and the agent's VmRSS every 0.3 s ([summary](../assets/images/HW1-2026-12-05-TL03-R2/mem-summary.txt), [mem-summary.py](../assets/images/HW1-2026-12-05-TL03-R2/mem-summary.py)). The SSH command that started the first samplers waited for each to finish, so the samplers for the two exposure blocks and the overview ran in the idle minutes before them, and those blocks have no samples. From the focus block on, the sampler was detached; it covered the focus block from 01:47:39, 16 s after the light went on.

| Light-on block (UTC) | Samples | Host used | Lowest available | CmaFree | Agent RSS |
|---|---:|---:|---:|---|---:|
| Exposure and overview blocks | None | | | | |
| Focus, 01:47:23–01:53:53 | 1108 | 491–510 MiB | 393 MiB | 46.9–60.2 MB | 224 MiB |
| Mosaic, 01:54:52–01:56:20 | 517 | 426–506 MiB | 398 MiB | 96 kB–121 MB | 224 MiB |
| Drift, 01:57:05–02:01:06 | 1496 | 427–502 MiB | 402 MiB | 58.1–127 MB | 224 MiB |
| Re-home check, 02:01:49–02:05:29 | 1042 | 423–502 MiB | 402 MiB | 60.7–133 MB | 224 MiB |

CmaFree never reached 0 kB; its lowest was 96 kB, during the mosaic at 01:55:53. No capture failed and the logs have no allocation error.

**Shutdown.** At 02:09:02.5 the light and blower were switched off again, `temp_report` was switched off and `relay.off` returned. The log shows `relay de-energized`, and GPIO22 read high afterwards. `serve` was left running on the 16-period configuration.

### Proposed configuration values

Recorded from this run, not applied. The shipped config and the Pi's `node.yaml` are unchanged by this record.

| Value | Proposed | Source |
|---|---|---|
| Camera exposure | `exposure_us: 15980` (16 periods, 15972 µs delivered) | Exposure trial |
| Fiche frame area (DN-MFDIG-16 Q7) | Tile centres X 15.0–93.9, Y 30.0–160.2; imaged area about X 11.3–97.6, Y 27.2–163.0 | Five points as used, at the measured scale; corner positions are Allen's rough ones |
| Scale | X 554.4 px/mm, Y 542.8 px/mm | Mosaic fit |
| Rotation | Machine X axis −0.71°, Y axis −1.19° in the image | Mosaic fit |
| Lost motion | X 0.04–0.09 mm, depending on move history; Y 0.01–0.02 mm | m22 revisits and mosaic fit |
| Focus window for `limits.z` | 38.6–39.9 mm: the five peaks, 38.95–39.51, with about 0.35 mm each side, below the dust maximum at 40.1. It excludes the `after_home` Z of 42.7, so `limits.z` cannot be narrowed to it without moving `after_home` or giving focus its own window. | Five-point and drift sweeps |
| Focus mode | `per_tile` | Q5 answer above |

### Deviations from the handoff

- The fiche had been changed, so the exposure trial measured the dense gap and a clear strip at c1 instead of labels and a clear-base gap.
- R2's sweep ROI was reconstructed as (1238, 88, 1024, 1024).
- The five points used the handoff positions without moving; the ROI was chosen per point instead.
- The mosaic used a fixed Z of 39.40 from a sweep at m22, not the five-point result.
- The drift check re-swept all five points, and a re-home check was added.
- The exposure and overview blocks have no memory samples, and the room temperature was not read.

## Reusable run block

Copy this block for each configuration. Keep photos, images and measurement tables together under a stable run ID. Record missing observations explicitly.

| Field | Entry |
|---|---|
| Run ID, date, operator and build | |
| Camera, lens, OS, command, encoding and decoded dimensions | |
| Fiche ID, polarity, orientation and clear reference material | |
| Focus Z, measured FOV, XY limits and overlap | |
| Source and white variant, LED pitch and layout, lit patch and channel values, diffuser stack and gaps | |
| Supply voltage, channel currents, drive mode, warm-up time, TH0 and blower level | |
| Exposure, gain, color/processing settings and sensor patch bounds | |
| Required text feature and time budget | |
| Image, calibration and measurement locations | |

| Test | Status | Result, evidence or reason skipped |
|---|---|---|
| BL-01 First assembled tile | Pass, R2 on 2026-12-05 | Focused fine-text tiles at the full 4056 × 3040: TL-MFDIG-04 R2's [tile](../assets/images/HW1-2026-12-05-TL04-R2/bl01-x93.9-y150.0-z39.17.png), R3's [raw tiles](../assets/images/HW1-2026-12-05-TL04-R3/SHA256SUMS.evidence) and the 23 raw tiles of [run R2](#hw1-2026-12-05--run-r2-exposure-trial-five-point-focus-and-3--3-mosaic) above. Reference tile `~/Documents/mfdig/evidence/HW1-2026-12-05-TL03-R2/tiles/tl03r2-exp16-a.raw`, SHA-256 `d62b6fb81fb0717b172d77e852a1055c8b2b09fe840d3836a0b7826791e6562f`: unencoded `SBGGR12_CSI2P` with a JSON sidecar, no clipped site. OS Debian 13 trixie, kernel `6.18.65+rpt-rpi-v8`, Picamera2 0.3.39 in the node image from `577d388`. Command: socket calls `focus.step z=39.28`, then `still.full path=tl03r2-exp16-a.raw`, at X 93.9, Y 150.0. Exposure 15972 µs delivered for 15980 µs, analogue gain 1.0, digital gain 1.00045, Z 39.28, light P128 with the blower on. The tile has fine text and dense film (45 DN above black); `tl03r2-focus-c1.raw`, SHA-256 `2297361b6bc9702c140bed8d3f9b3b5049de7306a9e31622eeb0fac243da4afa`, adds a clear strip (median 1751 DN). Deviation: TP-MFDIG-03 asks for standalone CSI capture, but these tiles came through the node's locked Picamera2 session (`still.roi` in TL-MFDIG-04 R2, `still.full` since R3). |
| BL-02 As-built geometry | Not run | |
| BL-03 HW1 five-point baseline | Not run | |
| BL-04 Through-lit source screening | Not run | |
| BL-05 Uniformity map and drift | Not run | |
| BL-06 Text and dense-region comparison | Not run | |
| BL-07 Mosaic and warm repeat | Partial | HW1 baseline recorded: current LEDs, unprocessed overlaps. Finalist comparison and warm repeat pending. See the R2 mosaic above. |

### Clear-field samples

| Run ID | Sequence | X (mm) | Y (mm) | Tile file | Patch median (code values) | Clipped pixels | Notes |
|---|---:|---:|---:|---|---:|---:|---|
| | | | | | | | |

Map summary: median of patch medians ___, minimum/median ___, center drift (end/start − 1) ___, heat map ___.

### Matched-exposure and mosaic results

| Source/run | Exposure (ms) | Clear/dense medians | Dense patch SD | Text crop | Overlap mismatch before/after processing¹ | Mosaic time (s) | Seams or bands |
|---|---:|---|---:|---|---|---:|---|
| HW1 current LEDs at P128, blower on, R2 2026-12-05 | 15.97 | Clear 1751 DN (c1 strip), dense 45.0 DN (gap) | 3.08 DN | [1:1 pair](../assets/images/HW1-2026-12-05-TL03-R2/exp08-exp16-crop-1to1-small.png) | Mean green ratio − 1, linear, before flat-field: −1.81 to +1.87 %, mean magnitude 1.27 %. After: not processed. | 31.6 | Faint step at m22 \| m23 in the quarter-scale preview |

¹ Use the same registered overlap region in both runs. Record the metric, units and processing stage, including flat-field or blending settings.

**Disposition:** Pending. Record selected setup or rerun, supporting files, observed tradeoffs and the warm-repeat result.
