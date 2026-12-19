# DN-MFDIG-16 — Scan job, dataset and node supervision contract

**Status:** Proposed contract. §2 records operator decisions. Allen approved the Q5 focus plan on 2026-12-06 (§16). Implementation and qualification remain pending. §17 records the revision after TL-MFDIG-03 R2. §18 proposes the HW1.5 operator-loaded workflow for offline implementation.

**Author:** Claude (architect role), from the 2026-12-05 architecture audit, TL-MFDIG-04 R1 and R2, and TL-MFDIG-03 R2.

## 1. Purpose and scope

This note defines what passes between the processing server and a capture node for one fiche scan:

- the job the server issues;
- how the node runs it;
- what the node stages, and in what layout;
- how the dataset moves to the server and is acknowledged;
- how the node supervises the light, the light-bed blower and controller power, including the proposed HW1.5 cooldown after relay opening.

AGENTS.md requires agents to preserve "the job and dataset contracts". Until this note, neither was written down. The capture-node command socket (`capture-node/agent/server/README.md`) stays the bench and service interface. It is not the production interface for a scan (operator, 2026-12-05).

Out of scope: tile registration, document segmentation and OCR on the server. They consume the dataset defined here and get their own note.

## 2. Operator decisions, 2026-12-05

| # | Decision |
|---|---|
| D1 | Capture nodes do minimal or no encoding. All encoding happens on the processing server. Today the server is Allen's workstation; later it is the headless Optiplex, in Docker. Luma or raw is acceptable for the tile payload. |
| D2 | The node has full control of the light and the light-bed blower. The blower follows a speed curve driven by the TH0 thermistor. The light goes off when the connection to the server is lost. On runaway heat the node cuts the motion controller's power: for example, blower at 255 and TH0 at 55 °C while still climbing. |
| D3 | The scan job runs on the node. The socket was built only to control the node until the processing server exists. |
| D4 | The server pulls datasets with rsync over SSH. The node deletes a dataset only after the server acknowledges it. |
| D5 | Bulk captures stay out of git. |
| D6 | HW1 stays on Marlin. |
| D7 | The architect drafts this note. |

## 3. Terms and frames

| Term | Meaning |
|---|---|
| Job | One fiche scan, issued by the server and run once by one node. A rescan is a new job that names the earlier one in `retry_of`. Datasets are never merged. |
| Dataset | Everything one job produces, staged on the node as one directory. `dataset_id` is `<node_id>-<job_id>`. |
| Tile | One exposure at one commanded position. |
| Complete | Every planned tile was captured and recorded, and `SHA256SUMS` was written. Only complete datasets are offered for transfer. |
| Machine frame | Millimetres in the controller's homed coordinates, as `MotionController` reports them. X, Y and Z are machine axes. |
| Sensor frame | Pixels of the full 4056 × 3040 IMX477 array. Image +x is machine +X and image up is machine +Y on HW1 (TL-MFDIG-04 R1). |
| Time | UTC ISO 8601 for people, plus `CLOCK_BOOTTIME` nanoseconds where ordering against motion matters (as `focus.step` reports today). |

## 4. Who does what

| Concern | Server | Node |
|---|---|---|
| Fiche identity and metadata | Owns it. The operator enters it in the server UI. | Copies it into the dataset unchanged. |
| Tile plan | Computes an explicit tile list in machine mm from the fiche region, the node's calibration and the overlap. On HW2 the overview image selects tiles (DN-MFDIG-05 §3.3). | Validates every position against its soft limits, then runs the list in order. |
| Focus | Chooses the focus mode (§6.4). | Measures and applies it. |
| Light, blower, controller power | Requests a light level for the job. | Owns switching, blower control and the cutoffs (§9). |
| Motion safety | None. | Completion barrier, position check, settle, fault latching, as qualified in TL-MFDIG-04. |
| Encoding, registration, segmentation, OCR | All of it (D1). | None. |
| Storage | Keeps datasets immutable as received; writes derived products elsewhere. | Stages, offers complete datasets, deletes after acknowledgement. |

The node never plans a scan and never decides that a fiche is finished. The server never sends G-code and never moves an axis directly (AGENTS.md).

## 5. Channel between server and node

**Proposal:** keep the node's existing framed-JSON TCP protocol as its only control channel. Add a `job.*` and `dataset.*` command group (§10). The processing server becomes the normal session holder, with `server.auth_token` set. The bench CLI stays a service tool on the same channel.

Reasons:

- Sessions, the single-controller lock, events and the disconnect watchdog already exist and passed bench qualification.
- The watchdog's disconnect signal is exactly the "connection lost to the server" that D2 asks for.
- One channel means one place to authenticate and one lock model.

Alternative: the node polls a server HTTP API for jobs and posts heartbeats (the September 2025 dashboard sketch in DN-MFDIG-05 §7). That costs new client code on the node and a second definition of link loss. It is listed as open question Q1.

Dataset bytes never travel over the socket. The server pulls them with rsync over SSH (D4, §8).

**Server link.** The link is up while the server holds the session and has a request in flight, or has sent one or had its reply within `link_timeout_s` (placeholder 15 s). The server sends `system.ping` every 5 s when idle. The link is lost on TCP disconnect, `session.release` or timeout. A bench client holding the session counts as the server for this rule.

## 6. Job file (`mfdig.job/1`)

The server sends the job as one JSON object in `job.submit`. The node stores it byte-for-byte as `job.json` in the dataset.

### 6.1 Example

```json
{
  "schema": "mfdig.job/1",
  "job_id": "01JEXAMPLE7Q3K8M2N4P6R8T0V",
  "created_utc": "2026-12-05T16:00:00Z",
  "server_id": "workstation-allen",
  "retry_of": null,
  "node_id": "hw1",
  "fiche": {
    "fiche_id": "GM-PC-1987-03-0142",
    "title": "Example parts catalog fiche",
    "polarity": "negative",
    "orientation_deg": 0,
    "notes": ""
  },
  "region_mm": { "x": [11.3, 97.6], "y": [27.2, 163.0] },
  "tiles": [
    { "tile_id": "r000c000", "row": 0, "col": 0, "x": 93.9, "y": 160.2 },
    { "tile_id": "r000c001", "row": 0, "col": 1, "x": 87.3, "y": 160.2 }
  ],
  "order": "as_listed",
  "focus": { "mode": "map",
             "points_xy": [[15.0, 30.0], [54.5, 30.0], [93.9, 30.0],
                           [15.0, 95.1], [54.5, 95.1], [93.9, 95.1],
                           [15.0, 160.2], [54.5, 160.2], [93.9, 160.2]],
             "z_start": 39.25, "window_mm": 1.2, "coarse_step_mm": 0.1, "fine_mm": 0.4, "step_mm": 0.02, "roi": null },
  "light": { "level": 128 },
  "camera": { "payload": "raw", "exposure_us": 15980, "analogue_gain": 1.0, "colour_gains": [2.543, 2.149] },
  "limits": { "max_duration_s": 7200, "max_pause_s": 1800 }
}
```

The fiche ID and tile positions above are illustrative. The region and the focus grid follow the HW1 frame area measured in TL-MFDIG-03 R2 (§7.5), and the camera values are the ones adopted there. HW1 X travel is 126 mm, so the 148 mm fiche axis lies along Y.

### 6.2 Fields

| Field | Rule |
|---|---|
| `schema` | `mfdig.job/1`. The node rejects an unknown major version. |
| `job_id` | Server-assigned, unique, sortable by time (ULID proposed). |
| `node_id` | Must equal the node's `node.id`, or the node rejects the job. |
| `fiche` | Free metadata owned by the server. `polarity` is `positive`, `negative` or `unknown`; `orientation_deg` is 0, 90, 180 or 270, as on the fixture. |
| `region_mm` | The viewable fiche area in the machine frame, for the record and for server-side checks. |
| `tiles` | Explicit positions in the machine frame. `tile_id` is unique within the job. `row` and `col` are optional grid indices for the server's use. |
| `order` | `as_listed` only in v1. The server chooses serpentine or raster order by listing the tiles that way. |
| `focus` | See §6.4. |
| `light.level` | 1–255, through the node's backlight level template. |
| `camera` | `payload` is `raw` or `y8` (§7.3). Exposure, gain and colour gains are required: machine values have no defaults. The node checks that the exposure is a whole number of PWM periods when its config states a period (§9.6). |
| `limits` | Job time budget and the longest pause before the job fails. |

### 6.3 Validation at submit

The node rejects a job, with a structured error, if:

- it is already running a job, or holds a staged dataset with the same `job_id`;
- any tile, focus point or focus window lies outside the soft limits, or a focus sweep would leave the node's calibrated focus window (§7.5);
- the free space in staging is below 1.2 × (tile count × payload bytes);
- a required field is missing or the schema version is unknown;
- the controller is faulted, or the relay is off and cannot be switched on.

Nothing moves before validation passes.

### 6.4 Focus modes

A focus sweep at a point is two-stage: a coarse sweep over `window_mm` centred on `z_start` in `coarse_step_mm` steps, then a fine sweep over `fine_mm` centred on the coarse best in `step_mm` steps. The peak is the parabola vertex of the fine sweep.

| Mode | Behaviour | When |
|---|---|---|
| `fixed` | One Z for every tile, given in `z_start`. | Only if every focus peak lies within the tolerance of their mean. Not on HW1. |
| `plane` | Sweep at each `points_xy`, fit Z = aX + bY + c by least squares, and use the plane for every tile. | Only if the plane residuals stay within the tolerance. Not on HW1. |
| `map` | Sweep at each `points_xy`, which must form a rectangular grid of at least 2 × 2 covering every tile. Interpolate Z for each tile bilinearly within its grid cell. Record every sweep, and for each interior or edge node the difference between its peak and the value interpolated from its neighbours without it. | Approved default plan with a 3 × 3 grid after warm-up. Qualification pending. |
| `per_tile` | Sweep at every tile. | Fallback if `map` fails its own check; it multiplies scan time. |

**Tolerance.** Half the smallest 90 % focus depth, where the 90 % depth is the Z range in which the focus score stays at or above 90 % of its peak. TL-MFDIG-03 R2 measured depths of 150–198 µm at 16 periods and P128, so the tolerance is 75 µm. If a `map` node misses its interpolated value by more than the tolerance, the node runs the job `per_tile` and says so in `dataset.json`. So does a `plane` with a residual over the tolerance. The node reads the tolerance from `job.focus_tolerance_mm` in its config.

**Evidence (TL-MFDIG-03 R2, one fiche).**
- The five peaks at the corner frames and the centre spread 551 µm, so `fixed` fails.
- Plane residuals reach 113 µm in a twist, with diagonally opposite corners on the same side, so `plane` fails.
- A bilinear surface through the four corners predicts the centre within 45 µm cold and 72 µm warm. That is inside the tolerance, but it is one check. A 3 × 3 grid halves the cell size; the planned TP-MFDIG-05 will test it with extra sweeps between nodes.

**When to map.** Focus rose about 0.11 mm between the first, cold sweep and the warm ones, partly from warming and partly across a restart and home; R2 could not separate the two. Once warm, focus moved at most 34 µm over 10 minutes, and two re-homes moved it 9 and 12 µm. The node therefore maps in `preparing`, after a warm-up with the light and blower on, ending when TH0 has stayed within `settle_band_c` (placeholder 0.3 °C) of the setpoint for `settle_s` (placeholder 300 s), or after `warmup_max_s` (placeholders; §9.3). The hold time allows for parts that warm more slowly than the light bed. A long pause lets the bed cool, so on resume the warm-up runs again if TH0 has left the band, and a new focus plan follows if it times out (§10). Whether one map can serve a whole session, as the operator suggested for Q5, depends on whether the surface comes from the machine or from each fiche (Q9).

**Cost.** A two-stage sweep is about 34 `focus.step`s of about 1 s each, so a 3 × 3 map takes about 5 minutes. At 3.5 s per tile, the 351 tiles of the HW1 frame area take about 20 minutes. `per_tile`, even with a 7-step sweep, would add about 40 minutes.

Every final Z move approaches from below (`focus.backlash_mm`). Sweeps stay inside the calibrated focus window, which keeps out the dust plane: a faint maximum at Z 40.1 in TL-MFDIG-03 R2, and near Z 40.5 in TL-MFDIG-04 finding 4.

## 7. Dataset

### 7.1 Staging layout on the node

```
<staging>/
  active/<dataset_id>/       being written; never pulled
  ready/<dataset_id>/        complete; the server pulls from here
  incomplete/<dataset_id>/   failed or aborted; kept for diagnosis, never ingested
  acks.jsonl                 one line per acknowledged dataset, kept after deletion
```

`<staging>` is `staging.dir` in the node config, a host bind mount outside the container (DN-MFDIG-12). The move from `active/` to `ready/` is one `rename` after `SHA256SUMS` is written and synced. That rename is the completion signal; there is no marker file.

### 7.2 Dataset contents

| File | Written | Contents |
|---|---|---|
| `job.json` | At submit | The job, byte-for-byte as received. |
| `dataset.json` | At start; rewritten at finish | `mfdig.dataset/1`: state, start and end times, node ID, agent version (git commit and image digest), node-config SHA-256, controller firmware string, camera model and sensor mode, calibration snapshot (§7.5), tile counts, pause log, fault if any. |
| `tiles/<tile_id>.<ext>` | Per tile | The payload (§7.3). Written to a temporary name, synced, then renamed. |
| `tiles.jsonl` | Per tile, after its payload is synced | One `mfdig.tile/1` record per line (§7.4). |
| `focus.jsonl` | During focus | Each sweep: position, Z values, scores, peak and 90 % depth; then the fitted plane or map with its residuals or leave-one-out checks, and the TH0 reading at each sweep. |
| `telemetry.jsonl` | Throughout | TH0 readings, blower level, light level and state, pause and resume events, link changes. |
| `SHA256SUMS` | Last | SHA-256 of every other file, in `sha256sum` format. |

Records are append-only JSON lines so that a crash leaves every earlier record readable.

### 7.3 Tile payload (D1)

**Proposal:** `raw`, the Bayer frame exactly as the locked Picamera2 session delivers it, with no conversion on the node.

On HW1 the session already carries a full-size raw stream. TL-MFDIG-04 R2 (`serve-R2-2.log`) shows its format: `SBGGR12_CSI2P` (12-bit packed), 4056 × 3040, stride 6112 bytes, 18 580 480 bytes per frame. The node writes those bytes as `<tile_id>.raw` and records the format in the tile record.

Reasons:

- It is the least work on the Pi: one buffer copy and one file write.
- The data is linear. DN-MFDIG-15's flat-field correction needs linear data, and the ISP's YUV output is gamma-encoded, sharpened and denoised.
- The server can correct the lateral colour fringes seen in the R2 tile channel by channel, or use only green.

Cost: about 18.6 MB per tile, against about 12.3 MB for `y8`. With the scale measured in TL-MFDIG-03 R2 and 10 % overlap, the HW1 frame area (about 86 × 136 mm) takes 13 × 27 = 351 tiles, about 6.5 GB. The whole 105 × 148 mm fiche takes 16 × 30 = 480 tiles, about 8.9 GB (Q10). Two staged fiches need 13–18 GB, which sets the staging card size.

`y8` (the ISP luma plane, 4056 × 3040 bytes) stays selectable for experiments. It is gamma-encoded and processed, so it is not the archival default.

To verify on HW1: that the raw buffer has the recorded stride and packing, the time to write one frame to the staging card, and memory (CS-13 style).

### 7.4 Tile record (`mfdig.tile/1`)

| Field | Content |
|---|---|
| `tile_id`, `seq` | From the job; capture order. |
| `file`, `bytes`, `sha256` | The payload. |
| `format` | `{kind: "raw", fourcc: "SBGGR12_CSI2P", width, height, stride, bit_depth: 12, bayer: "BGGR"}` or `{kind: "y8", width, height, stride}`. |
| `commanded` | `{x, y, z}` as sent, in machine mm. |
| `confirmed` | `{x, y, z}` from the fresh post-completion position report. |
| `timing` | `t_motion_complete`, `t_settle_end`, `t_exposure_start`, in UTC and boot-time ns. `t_exposure_start` must be later than `t_settle_end`. |
| `exposure` | Delivered `exposure_us`, `analogue_gain`, `digital_gain`, `colour_gains`, sensor black level, `frames_discarded`. |
| `light` | Level and the time it last switched on. |
| `thermal` | Latest TH0 reading with its age, and the blower level. |
| `focus` | Z used, and its source: `fixed`, `plane`, `map` or `sweep` (with peak score). |
| `metadata` | The camera's per-frame metadata dictionary, unmodified. |

### 7.5 Calibration snapshot

`dataset.json` carries the node calibration in force, each value with its source document and a `measured` or `placeholder` flag. The server's tile planning and registration use these values as priors. The node config has no place for most of them yet: the job-runner work adds a `calibration` section to the config schema, with the same value, source and flag for each entry.

HW1 values on 2026-12-06:

| Value | HW1 | Flag and source |
|---|---|---|
| Steps/mm | X and Y 93, Z 1097.5 | Configured in firmware. Z counts match (TL-MFDIG-04 R2); X and Y not checked against a reference. |
| Image scale | X 554.4 px/mm (1.804 µm/px), Y 542.8 px/mm (1.842 µm/px) | Measured, TL-MFDIG-03 R2 mosaic. Replaces R1's 548 and 570; R1's Y scale was 5 % high. |
| Field of view | 7.32 × 5.60 mm | From the scale |
| Axis directions in the image | Machine X axis −0.71°, Y axis −1.19° | Measured, TL-MFDIG-03 R2. The axes are 0.48° out of square, so the prior is an affine map with two scales, rotation and shear, not a rotation alone. |
| Lost motion | X 0.04–0.09 mm, depending on move history; Y 0.01–0.02 mm | Measured, TL-MFDIG-03 R2 |
| Stage residual | RMS 19.6 µm, largest 48.5 µm, after the affine and lost-motion fit | Measured, TL-MFDIG-03 R2 |
| Registration search window | ±155 px in X, ±29 px in Y about the calibrated prediction | TL-MFDIG-03 R2: twice the sum of the largest residual and the fitted lost motion |
| Z backlash | 0.2 mm | Placeholder |
| Settle time | 200 ms | Placeholder |
| PWM period, line time | 998 µs, 27.6 µs | Measured, TL-MFDIG-04 R2 |
| Exposure | 16 periods: 15 980 µs requested, 15 972 µs delivered, gain 1.0 | Measured, TL-MFDIG-03 R2 |
| Soft limits | X 0–126, Y 0–176, Z 0–100 mm | Firmware travel, placeholder for X and Y |
| Focus window | Z 38.6–39.9 mm | Measured, TL-MFDIG-03 R2. It cannot become `limits.z` while `positions.after_home` is at Z 42.7, so it is a separate value. |
| Fiche frame area (Q7) | Tile centres X 15.0–93.9, Y 30.0–160.2; imaged area about X 11.3–97.6, Y 27.2–163.0 | Operator's rough corner frames, confirmed by eye in TL-MFDIG-03 R2 |

Several values are still placeholders (TL-MFDIG-04 finding 7); a dataset must say so rather than hide it.

## 8. Transfer and acknowledgement (D4)

1. The server lists `ready/` with `dataset.list` (or over SSH).
2. It pulls `ready/<dataset_id>/` with `rsync -a --partial` over SSH, as a read-only account on the node host.
3. It verifies every line of `SHA256SUMS` and parses `job.json`, `dataset.json` and `tiles.jsonl`.
4. It moves the dataset into its immutable store and registers it in the database.
5. It sends `dataset.ack {dataset_id, sums_sha256}`, where `sums_sha256` is the SHA-256 of the `SHA256SUMS` file it verified.
6. The node checks the hash against its own copy, appends a line to `acks.jsonl`, and deletes the dataset. A mismatch is refused and nothing is deleted.

The node never pushes and never deletes an unacknowledged dataset. Datasets in `incomplete/` are never acknowledged; the operator removes them by hand after diagnosis.

**Server storage.** The server keeps two trees under one configurable data root:

- `datasets/<dataset_id>/`, exactly as received and never modified;
- `derived/<dataset_id>/`, everything the pipeline makes from it.

On the workstation today the data root can sit beside the repository, for example `~/Documents/mfdig/captures/` next to `~/Documents/mfdig/repo/` (D5). Bench evidence for test logs does not go in the data root. It lives in `~/Documents/mfdig/evidence/<run-id>/`, as AGENTS.md describes.

## 9. Node supervision of light, blower and controller power (D2)

### 9.1 Scope

The supervisor runs whenever the relay is on, whether or not a job runs and whether or not a client is connected. It is the only code that switches the light and the blower. `io.backlight` and `io.output name=led_fan` become requests to it.

**HW1.5 design, 2026-12-16.** Allen placed the SKR and LED supply downstream of the relay. The Pi and 9733 blower remain powered upstream while the master switch is on. Extend supervision through cooldown after the relay opens. The [HW1 cable](../hardware/README.md#hw1-controller-power-and-usb) keeps USB VBUS disconnected. The changes below are pending implementation and [qualification](TP-MFDIG-08.md).

### 9.2 Temperature input

- Source on HW1: the TH0 thermistor taped to the LEDs, read by Marlin as the chamber sensor and auto-reported with `M155 S<n>` as `C:<temp> /0.00 @:0` (TL-MFDIG-04 R2). It reads the light bed, not the fiche.
- Interval: `M155 S2` (placeholder). R2 ran `S30` with no effect on motion.
- Parsing stays in the Marlin dialect, which gains a temperature line kind. A line arriving during a command must not be taken as that command's reply.
- On HW1.5 a proposed digital plate sensor on the Pi side supplies TH0 even with the relay open. Monitor freshness independently of Marlin and test the report interval on the chosen interface ([DN-MFDIG-19](DN-MFDIG-19.md)).
- HW2 has no equivalent yet under grblHAL (Q4).

### 9.3 Blower control: TH0 setpoint

While the light is on, the node holds TH0 at `setpoint_c` (placeholder 40.0 °C) by setting the blower. More blower cools, so the control is inverted: the level rises when TH0 is above the setpoint.

- **Controller:** proportional plus integral on the TH0 error, evaluated at each report (`M155 S2` on HW1). Gains `kp` (placeholder 30 levels per °C) and `ti_s` (placeholder 180 s). The integral stops accumulating while the output is at a limit (anti-windup), and starts from `min_level` when the light comes on.
- **Limits while the light is on:** never below `min_level` (the minimum running level, plus a `kick_level` for `kick_ms` when starting from off; Q3) and never above 255. The blower is never off while the light is on. A fan that idles at PWM 0, such as a 4-wire fan, may set `min_level` 0 and `kick_ms` 0: level 0 then means idle, not stopped (2026-12-11).
- **High override:** at or above `setpoint_c + override_c` (placeholder 3 °C) the level is 255 regardless of the controller. The §9.5 cutoffs are unchanged.
- **Light off:** the controller stops. The blower runs at 255 until TH0 is below `cool_off_c` (placeholder 30 °C), then returns to off or the verified idle level (Q2).
- **HW1 sends:** `M106 P0 S<level>` only when the level changes by at least `deadband_levels` (placeholder 8) or reaches a limit, and at most once every 2 s.
- **HW1.5 proposal.** The Pi sets PWM and reads tach directly through a suitable interface. Measure minimum speed, start behaviour and RPM per duty setting on the actual 9733. Require proven rotation before enabling light. Loss of rotation must inhibit light and latch a fault.
- **The setpoint must be reachable:** above the TH0 that full blower reaches at the working light level (37.7 °C at P128 in TL-MFDIG-03 R2), or the blower saturates at 255 and the box drifts as before. The node reports `saturated` in its `thermal` event when the output has been at 255 for more than `ti_s`.
- **Telemetry:** each `thermal` event carries TH0, setpoint, error, level, and whether the output is at a limit.

Allen chose setpoint control on 2026-12-07 instead of the curve proposed here earlier (§16). TL-MFDIG-05 R1 records HW1 results. Remeasure the blower and tune for HW1.5.

### 9.4 Light rules

The light is on only while a job is preparing or capturing, or while a bench client has asked for it. The node turns it off:

- when the server link is lost (D2);
- at the end of a job, on pause, and on any fault;
- after `light_idle_s` with no capture (placeholder 60 s), except while a job is preparing or capturing: its warm-up runs longer;
- when the latest TH0 reading is older than three report intervals. Until a reading arrives, a request to switch the light on is refused with `THERMAL_SENSOR`.

Light-off cannot wait. A light-off the node decides on, or a client asks for, does not take the motion lock and must be acknowledged within `light_off_timeout_s`. Otherwise the node drops the relay, which removes the light's power, and latches `LIGHT_OFF_TIMEOUT`. In TL-MFDIG-04 R5 a light-off waited 64 s behind an unanswered `M400` (finding 13).

After a light-on, the first exposure waits `light_warmup_ms` (placeholder; LED output after switch-on is unmeasured).

On HW1.5 the SKR NeoPixel connector supplies LED power. The data source stays open (DN-15 L1). Require a dark start, a bounded light-off independent of motion and no power through data when the relay opens. The relay is the fallback if the normal light-off command fails.

### 9.5 Cutoffs

| Condition | Action |
|---|---|
| Server link lost | Light off at once. Motion stops (existing watchdog). The blower follows the §9.3 light-off rule: 255 until TH0 is below `cool_off_c`, then off. A running job pauses. |
| No TH0 reading for three intervals | Light off, blower 255, query the sensor source (`M105` on HW1). If no reading arrives within 10 s more, drop the relay. Latch `THERMAL_SENSOR`. |
| Serial link lost with the relay on | Drop the relay even if LED data comes from the Pi side. Latch `DISCONNECTED`. |
| Runaway (operator rule): blower commanded 255, TH0 ≥ 55 °C, and TH0 at least 0.2 °C above its value 30 s earlier | Drop the relay to remove power from light and motors. Only HW1 also loses blower power. Latch `THERMAL_RUNAWAY`. The job fails. |
| TH0 ≥ 60 °C regardless of trend (proposal) | Same as runaway. |

**HW1.** Opening the relay stops the SKR's TH0 reports and the blower. Keep the last reading in the latched fault and in `telemetry.jsonl`.

**HW1.5 proposal.** Keep reporting the plate temperature and blower RPM after any relay drop while the Pi is running. Command full cooling until a fresh reading is below `cool_off_c`. With missing or stale readings keep requesting full cooling and keep the fault latched. Verify the blower's independent fallback if the Pi stops. A live 12 V feed alone does not prove airflow.

**Both revisions.** Recovery is the operator's. Require an explicit `relay.on`, then homing. The node never restores power by itself.

Two proposals beyond the operator's rule, for the operator to accept or reject:

- the absolute 60 °C ceiling above, so that a slow climb that stalls briefly cannot slip past the slope test;
- a hardware thermal cutoff in series with the LED supply. Every rule here depends on the Pi, the serial link and the SKR firmware; a thermostat or thermal fuse on the light bed does not.

### 9.6 Exposure and PWM

On HW1 the case light is PWM-dimmed with a 998 µs period and the sensor floors exposures to 27.6 µs lines (TL-MFDIG-04 R2). The node config gains an optional `illumination.pwm_period_us`. When it is set, the node rejects a job whose delivered exposure is not within one line time of a whole number of periods. For HW2, DN-MFDIG-15 already prefers continuous illumination; with DC drive the field is left unset.

TL-MFDIG-03 R2 adopted 16 periods at P128: 15 980 µs requested, 15 972 µs delivered. Against 8 periods the signal doubled, no site clipped (highest raw value 2819 DN of 4095 in 23 tiles) and the banding residual was 0.085 %.

## 10. Commands and events added to the node protocol

| Command | Params | Notes |
|---|---|---|
| `job.submit` | `job` | Validates (§6.3) and starts. Returns `dataset_id`. Needs the session. `job` is the job file's text as a string, kept byte-for-byte as `job.json`, or the object, kept as compact JSON. A refusal is `JOB_REJECTED` with `details.reason`. |
| `job.status` | none | State, tile progress, elapsed time, last fault, pause reason. Read-only. |
| `job.pause` | none | Light off at once, then the job stops after the step in flight and holds position. |
| `job.resume` | none | Only from `paused`. Re-confirms position (completion barrier and position check), light on, `light_warmup_ms`, then continues with the next uncaptured tile. If TH0 is then outside `settle_band_c` of the setpoint, the warm-up rule (§6.4) runs again before the next tile; if it times out, the focus plan is made again. A job paused while preparing repeats the warm-up and the focus plan. |
| `job.abort` | `reason` | Stops, light off; the dataset moves to `incomplete/`. |
| `dataset.list` | none | Datasets in `ready/` and `incomplete/`, with sizes and states. |
| `dataset.ack` | `dataset_id`, `sums_sha256` | §8 step 6. |

| Event | Data |
|---|---|
| `job` | State changes and per-tile progress. |
| `thermal` | TH0, blower level, light state, at each report. |
| `power` | Relay drops with their cause. |
| `link` | Server link up or lost (§5), with the reason for a loss. |

While a job is preparing, capturing or paused, commands that would move, capture or switch the light are refused with `JOB_ACTIVE`. Other new error codes: `JOB_STATE`, `FOCUS_FAILED`, `STAGING_ERROR`, `DATASET_UNKNOWN`, `DATASET_NOT_READY`, `ACK_MISMATCH`, and in a failed job's fault `ABORTED`, `TIME_BUDGET`, `PAUSE_TIMEOUT` and `INTERRUPTED`.

## 11. Job states

```mermaid
stateDiagram-v2
    [*] --> preparing: job.submit, valid
    [*] --> rejected: job.submit, invalid
    preparing --> capturing: homed, light on, focus plan made
    preparing --> paused: link lost, job.pause
    capturing --> paused: link lost, job.pause
    paused --> preparing: job.resume, if paused while preparing
    paused --> capturing: job.resume
    preparing --> failed: fault, job.abort
    capturing --> failed: fault, cutoff, job.abort, time budget
    paused --> failed: max pause, job.abort, fault
    capturing --> staged: last tile recorded, SHA256SUMS written, moved to ready/
    staged --> acknowledged: dataset.ack verified
    acknowledged --> [*]: dataset deleted
    failed --> [*]: dataset kept in incomplete/
```

A pause is not a fault: position stays trusted, so resuming needs no rehome. It needs an explicit `job.resume`. In v1 the server sends it only on operator action, never on reconnect by itself.

Motors must stay energized through a pause. Marlin's idle stepper timeout can drop holding current; DN-MFDIG-14 already lists idle Z disable as a concern. Check the HW1 build's timeout. Either disable it for the job (Marlin `M84 S0`, through the dialect) or fail any pause that outlasts it. The node disables it at the job's start and restores `controller.stepper_timeout_s` from its config at the end.

On agent start, any dataset left in `active/` moves to `incomplete/` with state `interrupted`. The relay starts off, as today.

## 12. Failure handling

| Event | Light | Motion | Relay | Job | Dataset |
|---|---|---|---|---|---|
| Server link lost | Off | Stop after the move in flight | On | Paused | Stays in `active/` |
| Controller alarm, reset, timeout or position mismatch | Off if the link allows | Latched fault | On | Failed | `incomplete/` |
| Controller reply lost (no ok and no keepalive for reply_silence_s) | On unless light-off times out | Idempotent line: resent behind a sync marker, then continues. Otherwise latched fault (LOST_REPLY) | On | Continues if recovered; otherwise failed | Unchanged if recovered; otherwise incomplete/ |
| Serial link lost with relay on | Unpowered | None | Off | Failed | `incomplete/` |
| Temperature sensor stale | Off, then unpowered | Stop | Off if no reading | Failed | `incomplete/` |
| Thermal runaway or ceiling | Unpowered | None | Off | Failed | `incomplete/` |
| Camera error, settle violation | Off | Stop | On | Failed | `incomplete/` |
| Staging write error or disk full | Off | Stop | On | Failed | `incomplete/` |
| Operator abort | Off | Stop | On | Failed | `incomplete/` |
| Agent or Pi restart mid-job | Unpowered | None | Off | Failed (`interrupted`) | `incomplete/` |

No row resumes, unlocks or rehomes by itself (AGENTS.md).

## 13. Versioning

- Schema names: `mfdig.job/1`, `mfdig.dataset/1`, `mfdig.tile/1`.
- Within a major version, fields may be added and readers ignore unknown fields. A breaking change takes a new major.
- The node rejects unknown job majors; the server refuses datasets of unknown majors.
- A change to any of these updates the node, the server and this note together (AGENTS.md).

## 14. Effect on current work

- `handoff-still-full-locked.md`: `still.full` should write the §7.3 payload and a JSON sidecar, not a PNG (D1). Viewing images are made on the workstation. The one-shot `capture` stays as the CS-02 bring-up regression. *Retired 2026-12-11 with `agent/hw1.py` and its `gcode` subcommand: it encoded PNGs on the node, against D1, and wrote G-code past the controller. `serve`, with `still.full` and `tools/raw2png.py`, replaced it.*
- `io.backlight` and `led_fan` become supervisor requests (§9.1). Clients stop switching the blower themselves.
- `MotionController` gains temperature parsing in the Marlin dialect and a relay drop on serial loss while energized.
- The planned pair TP-MFDIG-05 and TL-MFDIG-05 will test the job and supervisor: offline first, with the simulators extended to emit scripted TH0 ramps and to inject each §12 failure; then a 3 × 3 vertical slice on HW1. On HW1 it also qualifies `map` focus with sweeps between grid nodes, and answers Q9 with two fiches and one reseat.
- The server's registration starts from the §7.5 affine prior and search window, not from R1's scales.

## 15. Open questions

| ID | Question | Proposal |
|---|---|---|
| Q1 | Channel: the socket's `job.*` group, or the node polling a server HTTP API? | Socket (§5). |
| Q2 | On server-link loss, the operator wrote "turn it off": this note reads that as the light. Should the blower also stop at once? | Light off at once; the blower follows the §9.3 light-off rule, 255 until TH0 is below `cool_off_c`, then off (§9.5). |
| Q3 | Thresholds: report interval, blower curve points, minimum running level, light-on floor, link timeout, light idle and warm-up times, max pause. | Placeholders here; measure on HW1. Blower minimum, kick and setpoint gains in TL-MFDIG-05 R1. |
| Q4 | HW2 temperature source under grblHAL. | Decide with the HW2 backlight and controller I/O map. |
| Q5 | Default focus mode. | Allen approved `map` on 2026-12-06 (§16) for use on a 3 × 3 grid, after warm-up (§6.4). TL-MFDIG-03 R2 ruled out `fixed` and `plane`. |
| Q6 | Thermal hold: pause and resume automatically below a lower threshold instead of only cutting off at 55 °C? | Not in v1. While the light is on the blower holds TH0 at `setpoint_c` (§9.3, placeholder 40.0 °C), with 255 at `setpoint_c + override_c`; the 55 °C runaway rule stays. |
| Q7 | How the server learns the fiche's machine-frame region: fixture stops on HW1, overview camera on HW2. | Fixture measurement on HW1, recorded in the node calibration. Rough frame area recorded 2026-12-06 (§7.5). |
| Q8 | Server-side retention and backup of `datasets/`. | Decide with the processing-server design. |
| Q9 | Does the focus surface come from the machine (glass, holder, gantry) or from each fiche? | Map two fiches and one reseat in the planned TP-MFDIG-05. If the surface repeats within 75 µm after one offset, map once per warm session and check one point per fiche; otherwise map every fiche. |
| Q10 | Does a scan cover the frame area only, or the whole fiche with its eye-readable header? | Frame area plus the header strip, once its position on HW1 is measured. |

## 16. Answers from the operator

Allen Kreager — 2026-12-05

| ID | Answer |
|---|---|
| Q1 | Agree with proposal |
| Q2 | Agree with proposal |
| Q3 | Agree with proposal |
| Q4 | Agree with proposal. Considering a bespoke aluminum PCB LED array. |
| Q5 | initially `plane`. I have a hunch the motion system is rigid enough that a full `plane` focus won't be necessary. Maybe part of the initial homing sequence a fiche could be loaded and `plane` focus could be achieved once for all the fiche processed during that session. This is only a suggestion, not a requirement. |
| Q6 | Agree with proposal |
| Q7 | Agree with proposal. Considering adding a USB webcam to HW1 to test the overview camera prior to HW2 build. |
| Q8 | Agree with proposal |

Allen Kreager — 2026-12-06, Q5

> Note that I am approving the `map` focus plan.

Session reuse remains open (Q9).

**Q3 / blower control, 2026-12-07:** Allen chose to hold TH0 at a setpoint instead of the blower curve.

## 17. Changes after TL-MFDIG-03 R2, 2026-12-06

TL-MFDIG-03 R2 ran the exposure trial, the five-point focus and a 3 × 3 raw mosaic on HW1. This revision folds its results in:

- §6.4: `map` focus replaces `plane` as the proposed default, with a tolerance, a leave-one-out check, a warm-up before mapping, and a two-stage sweep. This changes the proposal the operator answered for Q5. Allen subsequently accepted the plan on 2026-12-06 (§16).
- §6.1 and §9.6: the 16-period exposure.
- §6.3: sweeps stay inside the calibrated focus window.
- §7.3: tile counts and staging size from the measured scale.
- §7.5: the HW1 calibration table, and a `calibration` section for the node config.
- §15: Q5 and Q7 updated; Q9 and Q10 added.
- §9.4 and §12, 2026-12-07: light-off cannot wait behind motion; lost-reply recovery with a sync marker (TL-MFDIG-04 finding 13).
- §9.3 and §6.4, 2026-12-07: setpoint blower control replaces the curve and the light-on floor; warm-up ends on a held setpoint (Allen's decision, §16).
- §5, 2026-12-07, from the supervisor build (TP-MFDIG-05 Phase A): a request in flight keeps the link up, and the timeout runs from the last request or reply. Under the earlier wording a `motion.home` or focus sweep longer than `link_timeout_s` would lose the link and stop its own motion. `session.release` also loses the link.
- §9.4, 2026-12-07, from the same build: a light-on is refused with `THERMAL_SENSOR` while TH0 is stale, the state in which the node would turn it off.
- §4 and §9.5, 2026-12-07: the blower curve's last references now point to the §9.3 rules. §15 Q2 and Q6 still describe the curve; their proposals stay as the operator answered them.
- §15 Q2 and Q6, 2026-12-11: reworded for setpoint control. The substance the operator agreed to is unchanged: on link loss the light goes off at once and the blower does not stop at once (Q2); no automatic thermal hold in v1 (Q6).
- §9.3, 2026-12-11, for HW1.5's 4-wire 9733 blower: `min_level` may be 0, with no kick, for a fan that idles at PWM 0. The config loader accepted 1 to 255 before.
- §14, 2026-12-11: the one-shot `capture` bring-up tool is retired; `serve` replaced it (2026-12-11 test audit, finding 1).
- 2026-12-11, from the job-runner build (TP-MFDIG-05 Phase A):
  - §10: `job.submit` takes the job as text, kept byte-for-byte, or as an object, kept as compact JSON. The error codes are listed, and a `link` event added.
  - §10 and §11: `job.pause` turns the light off at once, not after the current tile, so a pause behind a stuck line still darkens the light (JO-19). An exposure it cuts is taken again after `job.resume`. A pause during `preparing` is allowed; resume then repeats the warm-up and the focus plan.
  - §10: `job.resume` waits `light_warmup_ms` after the light-on, not a thermal warm-up.
  - §12: on link loss a running job is not stopped with `M410`. It stops after the move in flight, so position stays trusted and no rehome is needed (§11).
  - §9.4: `light_idle_s` does not apply while a job is preparing or capturing; the warm-up runs up to `warmup_max_s` with no capture.
  - §6.4: the tolerance is the config value `job.focus_tolerance_mm`, and `plane` falls back to `per_tile` like `map`.
  - §11: the stepper idle timeout to restore is the config value `controller.stepper_timeout_s`.
- §6.4 and §10, 2026-12-12, from the architect's review of the job-runner build: `job.resume` from a capturing pause runs the warm-up rule again if TH0 is outside `settle_band_c` of the setpoint, and makes the focus plan again if that warm-up times out, since tiles taken off temperature would miss the plan. This adds to the 2026-12-11 line above, under which resume waited only `light_warmup_ms`. Each warm-up in `dataset.json` records its trigger, `start` or `resume`.
- §9.1–9.5, 2026-12-16. Recorded Allen's HW1.5 power split and Pi blower signals. The post-cutoff monitoring and fault responses are proposed for HW1.5. HW1 behaviour and prior test results stand.

## 18. HW1.5 operator-loaded jobs, proposed 2026-12-19

This is an opt-in node mode for [DN-MFDIG-17 §16](DN-MFDIG-17.md#16-hw15-integration-baseline-2026-12-19). Implement and test it offline first. Existing service and bench configurations keep the §10 `job.submit` behavior. In operator-loaded mode every path to a runner must pass the readiness check before a relay, motion or capture effect. Job files still use `mfdig.job/1`. Readiness belongs in the dispatch envelope, outside the stored job file.

1. **Local Start.** After confirmed bed presentation, the operator places the fiche, clears the motion area and presses Start once. The supervisor checks current position, permissions, faults and the processing link. It records readiness for the current load and publishes a snapshot and changes with node and boot identity, load ID, ready flag, single-use readiness ID, revision and reason. The panel shows Waiting with Cancel only after that state is committed. Show before Start that motion may begin when the server dispatches.
2. **Dispatch.** The processing server associates the load with the fiche record and supplies the validated plan. It echoes the load and readiness IDs. Check the server session, both IDs, the full job and current state. Serialize acceptance and consumption against Cancel, Stop, faults and other readiness changes. If Cancel wins, reject the delayed dispatch. If acceptance wins, report the actual job and show its permitted actions. Report rejected dispatches with a reason. An invalid plan alone leaves a valid readiness available. Reconcile a lost reply through status. Reject stale or repeated IDs without creating a second runner. The full job ID must fit the panel's 48-character field in this mode. Refuse an oversized ID before effects and leave existing job-ID rules for other configurations in force.
3. **Withdrawal.** Invalidate pending readiness on Cancel, Stop, unload, load change, fault, position loss, processing link loss, restart or maintenance entry. For the offline baseline also withdraw on panel or bridge loss. Telemetry refresh and menu navigation have no effect on readiness. Keep pending-dispatch maintenance motion disabled. Publish the withdrawn readiness and its reason. Confirm cancellation and safe presentation before handling the fiche. Require a fresh Start after withdrawal. There is no dispatch timeout while all conditions remain valid, and no replay on reconnect.
4. **Completion and unload.** Publish physical completion after successful fiche-dependent work, light-off confirmation and release of capture motion, with safe presentation permitted. A full progress bar does not authorize handling. Unload requests presentation, and handling waits for confirmed position. The offline fixture uses a separate Bed clear confirmation for removal. Clear the current job projection after confirmed removal and accept a fresh load while earlier datasets finish packaging or transfer. Interrupted work never reaches physical Complete.
5. **Dataset delivery.** Count distinct released datasets awaiting verified `dataset.ack` across retries and restarts. Keep the physical cycle and each dataset's packaging, staging, transfer and acknowledgement separate. Surface delivery or packaging failure with the affected dataset ID. Keep the count until the failure is resolved, and keep the later load independent unless the supervisor reports a shared resource constraint. Apply staging bounds and available capture capacity to new admission. Preserve §7 and §8 publication and acknowledgement rules, including keeping partial data out of the transfer path. Freeze elapsed time on physical completion or interruption. Use unknown ETA when an estimate cannot be supported.

The processing server alone holds the normal controller session and feeds its watchdog. Give the local bridge a separately authenticated, narrow supervisor interface over the command socket for panel snapshots, events and intents. Do not give it the processing token or a general control session. A request carries panel binding and action identity and is checked against the live supervisor state. An acknowledgement clears an alert only. Stop goes through the supervisor's urgent path and must answer even when idle. See DN-MFDIG-17 §16 for the offline Stop and loss policy and the review gates before live integration.
