# DN-MFDIG-06 — Historical Capture Controls, Scan Geometry and Autofocus Decisions

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded  
**Recorded:** 2026-11-30  
**Source:** September 2025 ChatGPT discussion on the proposed OctoPrint capture plugin, including subsequent handoff summary.  
**Repository comparison:** main tree `cb3fd3ce8a4b01e7e4734a7c37831b12705e470b`.

## 1. Purpose and authority

Record the capture-side design rationale and operator decisions that were not already documented in the repository at the comparison revision. The purpose is to prevent re-litigating historical choices, not to restore the OctoPrint architecture or establish a new specification.

The current thin capture-node agent and centralized processing-server interface supersede the plugin design. Current repository documentation and later approved decisions take precedence over everything in this note. No change to the active architecture, job contract, machine configuration or implementation backlog is implied.

DN-MFDIG-05 already records the spreadsheet replacement, shift to overlapping full-fiche tile acquisition, image-processing alternatives, compute trade studies and ingest decisions. CR-MFDIG-01 already records the later camera-stack evaluation and hardware allocation. Those subjects are not repeated here except where needed to explain missing capture-control rationale.

The source discussion mixed operator requirements, assistant proposals and unverified prototype code. This note distinguishes those categories. A proposed numerical default is not a measured or approved machine setting; an assistant claim that a prototype feature was implemented is not evidence that it worked on hardware.

## 2. Historical decisions and their disposition

| Subject | Historical decision or preference | Disposition under current architecture |
|---|---|---|
| Operator interface | Replace the Excel input sheet with a native interface, initially in OctoPrint. | OctoPrint and Excel runtime dependency superseded; operator intent retained as context. |
| Camera access | Use direct still capture rather than the streaming daemon for archival tiles. | Direct capture is consistent with the existing camera-agent documentation. |
| Camera service handoff | Stop camera-streamer once for a full scan; restart once afterward. | Service handoff itself is superseded; avoid camera ownership contention and per-tile stream restarts. |
| Focus | Adjust camera-to-fiche distance using the machine Z axis; no user-defined ROI. | Z autofocus remains in the camera/motion READMEs; algorithm details were not finalized. |
| Focus leveling | Optional four-corner autofocus and interpolated tile Z. | Four-corner leveling remains described in the camera README; calibration details below are historical. |
| Capture planning | Fixed fiche size, measured FOV, selectable target overlap, orientation and traversal. | Geometry conventions are recorded below for reference; current planner contract takes precedence. |
| Machine preparation | Home, illuminate, move to calibrated start, autofocus. | Sequence proposed for the abandoned plugin; not a verified standalone state machine. |
| Power | GPIO 22 relay, auto-connect/disconnect and idle shutoff. | Historical hardware/control requirement not specified in current capture-node documentation; verify against current hardware before adopting. |
| Preview | Live camera normally; progressive low-resolution overview during capture. | Local OctoPrint presentation superseded; historical operator intent, not a mandate for live server streaming. |

## 3. Illumination and machine power

### 3.1 Backlight

The operator reported using the printer case-light function to activate and set brightness with `M355 S1 P16`. The original DIY light box was described as overpowered and having uneven hot spots. The operator intended to replace it with an off-the-shelf backlight for better illumination uniformity.

The choice of a replacement light, its electrical interface and final brightness/exposure settings were not established in the thread. Assistant suggestions included continuing the case-light command, using another board-controlled output, or using a GPIO-controlled light. None was selected as the replacement hardware. The historical off command was proposed as `M355 S0`.

Retain the optical rationale: excessive brightness and nonuniform illumination were actual observed problems, not just theoretical image-processing concerns. Do not assume the former PWM value is suitable for a replacement backlight.

### 3.2 Mainboard power relay

The operator reported that the mainboard's 12 V supply was switched by a relay connected to Raspberry Pi GPIO 22. The existing OctoPrint power-control plugin could automatically connect or disconnect the printer and shut it off after inactivity. The proposed scanner interface was to incorporate equivalent behavior and show the machine state on the power button.

The requested behavior was:

- Energize mainboard power and establish printer communication automatically where configured.
- Disconnect printer communication before normal power-off.
- Automatically shut off after a configurable period of inactivity.
- Reflect actual machine state in the interface rather than requiring the operator to infer it from the last button press.

Assistant-proposed implementation used `gpiozero.OutputDevice`, assumed active-high logic, a 900 s idle timeout and a 2 s delay before attempting connection. These were not confirmed hardware settings. GPIO numbering convention, relay polarity, power-on electrical behavior, connection retry policy and idle definition were not explicitly established. The old separate plugin must not compete with a second owner of the same output if that architecture is ever reproduced.

Historical prototype deficiencies: initializing an in-memory power flag at startup did not prove actual supply state; initializing GPIO could change relay state; status polling reset the inactivity timer; capture-only gating did not protect preparation, autofocus or external printer motion. Normal power-off and idle shutdown must not be confused with a validated emergency-stop function. These are code-review observations, not reported hardware incidents.

## 4. Start-position calibration and preparation

The operator requested the following configuration controls, in this order at the top of the settings window:

- Start X, Start Y, Start Z as numeric coordinate fields.
- A button to retrieve the current toolhead position using `M114` and overwrite all three fields.
- FOV X and FOV Y as measured physical dimensions.

The `M114` button was intended to avoid manually copying jogged coordinates into configuration. The example parser was based on Marlin-style `X:12.34 Y:56.78 Z:9.10` output; exact firmware response format and supported host communication API were not verified. Under the standalone agent design, the earlier OctoPrint receive-hook approach is not applicable.

The operator's proposed Prepare Machine sequence was:

1. Home all axes (`G28`).
2. Activate the backlight (then `M355 S1 P16`).
3. Move the camera to the configured start XY, using the most recently saved autofocus Z or a configured fallback if no successful autofocus result exists.
4. Run autofocus; optionally perform four-corner focus leveling.

Start XY was expected to be repeatable, not adjusted independently for each document. The configured Start Z was a fallback/reference, distinct from the last successful focus measurement. The thread did not define whether the start XY is the center of the first tile or a geometric fiche corner. This distinction matters because the physical camera footprint extends about the optical center. The old corner calculations must not be assumed valid without clarifying that convention in the active calibration design.

The sequence was specified before detailed collision-clearance rules, validated machine limits, homing behavior and motion acknowledgement handling had been established. It is a record of operator intent, not a safe executable motion recipe.

## 5. Tile planning and orientation

### 5.1 Target overlap and pitch

The reported viewable fiche dimensions are 148 × 90.3 mm (also recorded in DN-MFDIG-05). The operator explicitly requested a target-overlap dropdown with only 5%, 10% and 15%, and explained:

> these will only be target overlaps for the code because the camera FOV will primarily dictate the row and column pitch as the size of every microfiche is exactly the same.

Thus a target overlap was not meant to establish an immutable motion pitch independent of the measured FOV and coverage geometry. The original prototype used FOV × (1 − overlap) directly as pitch and rounded up the tile count. DN-MFDIG-05 records the corresponding count formula. An evenly redistributed pitch over the required coverage span was subsequently suggested in the handoff, not explicitly adopted. The exact edge-placement and achieved-overlap policy remains a matter for the active planner, not a newly imposed decision here.

No measured FOV value is available in this thread. Values of 10 mm and 7.5 mm were example defaults introduced by the assistant, not an optical calibration measurement.

### 5.2 Historical orientation convention

The operator specified four options to express the fiche's orientation relative to the machine. The options were to appear left-to-right as radio buttons, with an illustrative icon beneath each. The exact specified mapping was:

| Option | Icon rotation | Column advance | Row advance | Column unit vector (X,Y) | Row unit vector (X,Y) |
|---|---:|---|---|---|---|
| 1 | 0° | +X | −Y | (1,0) | (0,−1) |
| 2 | 270° | −Y | −X | (0,−1) | (−1,0) |
| 3 | 180° | −X | +Y | (−1,0) | (0,1) |
| 4 | 90° | +Y | +X | (0,1) | (1,0) |

Icon rotation values above are preserved as requested, not inferred from a particular CSS or SVG rotation convention. The operator intended to supply the final SVG or PNG; a simple 2:1 rectangle with a horizontal long side was acceptable as a placeholder. A plain unmarked rectangle cannot distinguish 0° from 180° or 90° from 270°; final illustrative artwork would need an orientation reference if the historical interface were reproduced.

The conceptual coordinate relationship was `P(r,c) = P0 + c * Sc * Uc + r * Sr * Ur`, where Sc/Sr are physical pitches along the fiche column/row directions and Uc/Ur are the selected unit vectors. Tile identifiers are in logical fiche coordinates, independent of travel order.

**Retrospective implementation caveat:** the old code calculated column counts using FOV X and row counts using FOV Y for all four orientations, then rotated the position vectors. If FOV X/Y are measured along machine axes, orientations 2 and 4 must instead use the Y extent for logical columns and the X extent for logical rows. Otherwise a non-square field of view can create gaps or incorrect coverage. This is a geometric review of the prototype, not a finding from a scan test. The current planner should define its own FOV coordinate convention explicitly; the historical icon convention alone does not establish how captured pixels are rotated or mirrored.

### 5.3 Historical traversal choices

The operator specified a second row of four radio buttons with similarly sized icons:

| Option | Strategy | Inner loop | Direction behavior |
|---|---|---|---|
| 1 | Serpentine, columns first | Columns | Alternate column direction on successive rows. |
| 2 | Serpentine, rows first | Rows | Alternate row direction on successive columns. |
| 3 | Raster, columns first | Columns | Same column direction on every row; reposition to next row's start. |
| 4 | Raster, rows first | Rows | Same row direction on every column; reposition to next column's start. |

For an illustrative three-column, two-row grid, zero-based `(row,col)` sequences are:

- Option 1: `(0,0), (0,1), (0,2), (1,2), (1,1), (1,0)`.
- Option 2: `(0,0), (1,0), (1,1), (0,1), (0,2), (1,2)`.
- Option 3: `(0,0), (0,1), (0,2), (1,0), (1,1), (1,2)`.
- Option 4: `(0,0), (1,0), (0,1), (1,1), (0,2), (1,2)`.

These examples are editorial illustrations derived from the requested strategies. They do not constitute tested trajectories. The active motion README specifies serpentine traversal; the historical raster and rows-first choices are recorded so they need not be rediscovered, not to require them in the standalone implementation.

## 6. Autofocus and focus leveling

### 6.1 Why Z-axis focus

The microscope lens was manually focused. The operator wanted software autofocus by moving the printer Z axis while evaluating image sharpness. During the OctoPrint period, the intended image source was the camera-streamer preview, allowing autofocus without switching camera ownership.

The operator expressly considered a configurable ROI unnecessary for the standardized microfiche application. The early assistant suggestion of a center-region selector was therefore superseded by whole-image evaluation in the later prototype. Do not introduce an ROI configuration solely because it appeared in the earlier proposal.

Requested autofocus settings were Z Window, Coarse Step, Fine Step and Settle ms. Suggested initial values were ±1.0 mm, 0.10 mm, 0.02–0.05 mm and 200 ms, respectively. No values were validated experimentally in the thread.

### 6.2 Historical algorithm

The proposed approach was a coarse sweep around the starting Z, followed by a finer sweep near the sharpest coarse position. Score images using grayscale Laplacian variance (Tenengrad/Sobel energy was also mentioned), choose the best Z and move back to it. Retain the successful start-position focus for the next preparation. Constant illumination/exposure, a short settling period, more than one preview frame and a consistent approach direction to mitigate backlash were suggested. The later prototype used one snapshot per position and did not implement all of those suggestions.

The original discussion did not establish a confidence threshold, handling of blank or low-texture frames, focus repeatability, safe Z search envelope or lens depth-of-field tolerance. Preview sharpness may not predict maximum-resolution sharpness; reduced-resolution images can lose fine text detail. These are unresolved historical implementation details, not evidence that focus failed on the machine.

### 6.3 Four-corner focus leveling

The operator proposed an optional routine analogous to 3D-printer automatic bed leveling: autofocus at four corners, then interpolate Z for each capture tile. The assistant proposed least-squares planar fitting of the measurements `(Xi,Yi,Zi)` using `Z = aX + bY + c`. The operator requested interpolation, not a particular mathematical fitting method. Plane fitting was the historical proposed implementation, not a validated choice against a measured fiche surface.

The current camera README already mentions four-corner leveling. The missing details are the motivation (camera-to-fiche distance rather than nozzle-to-bed height), the proposed plane, and the operator's preference to use the stored previous focus for initialization.

The old code treated the configured start XY as a geometric corner and moved a full fiche width/height to the other corners. If start means first-tile center, this can place the camera beyond the intended imageable footprint. Some code revisions also overwrote last-focus Z during corner measurement, so the stored result could refer to the final corner rather than the start. The leveling result could remain stale after settings or fiche placement changed. No corner positions, plane residuals or acceptable height variation were measured in the thread.

Do not inherit arbitrary Z bounds from the prototype (0–1000 mm), or move the toolhead without established machine-specific clearance. Any actual implementation must ensure physical motion has completed before acquiring the focus image.

## 7. Historical camera ownership and operator preview

### 7.1 Observed contention and rejected workaround

The operator reported successful direct capture using `libcamera-still -e png -o test.png`, with approximately 16 MB PNGs at 4056 × 3040. The observed limitation was that only one process could access the camera at a time: camera-streamer had to be disabled before direct capture could run.

The assistant initially proposed stopping and restarting the streamer for every tile. The operator later explicitly rejected this behavior:

> does the plugin keep camera-streamer off for the full capture? this is my preference, rather than turning it off and on after each capture

The selected historical lifecycle was: use streamer for preview/autofocus, stop it once before the entire tiled acquisition, keep it stopped throughout the scan, and restore it once after completion or orderly cancellation/error cleanup. When offered a change to leave the streamer stopped afterward, the operator declined. The original proposal used `rpicam-still` for lossless full-resolution tiles on a planned Pi 5; CR-MFDIG-01 supersedes that hardware allocation and documents the standalone alternatives.

A direct `rpicam-vid` stream, RTSP/FFmpeg relay or v4l2loopback device were mentioned as alternatives to the streaming daemon. They were not selected or tested. The later standalone architecture eliminates this OctoPrint service handoff problem by not running a background camera service. Do not bring back service switching, those alternative streaming shims or a Pi 5 dependency solely to preserve the old plugin behavior.

### 7.2 Historical privilege boundary

When asked whether the plugin could run sudo, the operator preferred the restricted helper-script option over granting broad privileges. The proposed helper was `/usr/local/bin/camera-handoff.sh`, accepting only `start` or `stop` and invoking the corresponding `systemctl` action for camera-streamer. A passwordless sudoers rule limited to that helper was proposed. Terminal commands to exercise stop/start and inspect `systemctl status camera-streamer` were supplied, but the thread contains no reported test outcome.

The service name and helper path are historical, not deployment requirements. If such a helper is ever used, its file and parent directories must be protected from unprivileged modification, arguments strictly validated, and noninteractive privilege failures handled. Running OctoPrint as root or granting general systemctl privileges was not the operator's preference. The active architecture does not require this helper.

### 7.3 Preview intent and control states

The operator wanted the normal preview window to show the live camera-streamer output. During capture, the same area should show a low-resolution, tiled preview of the whole fiche that builds as individual tiles are acquired. The preview was for progress, coverage and operator feedback, not the final archival image.

Start Capture should lock most inputs; Cancel Capture should be available only while capturing. The power control should reflect state, and Prepare Machine should be available as an explicit action. Machine/calibration settings were intended to live in the settings window rather than clutter the operator tab. An illustrative OctoPrint tab mockup was created before this settings-window clarification; it is not a current UI specification.

The assistant proposed downscaled JPEG thumbnails (384 px long side was an example), logical row/column placement and periodic status polling. No thumbnail size, refresh rate or overlap-blending algorithm was approved. An overview should retain correct fiche geometry and not confuse overlapping tiles with edge-to-edge equal-sized cells; the old canvas did not account for that.

The standalone architecture centralizes operator interaction on the processing server and transfers only completed successful datasets. The historical progressive-preview request does not authorize transfer of partial archival batches or a web service on each capture node. If a later approved design needs progress imagery, distinguish ephemeral previews from the completed dataset contract. No additional preview transport is mandated by this note.

## 8. Disposition of OctoPrint prototypes and handoff

The initial v0.1–v0.3 scaffolds attempted spreadsheet parsing/import and then a native grid editor. Subsequent prototype code introduced power, preparation, autofocus, four orientation choices, four traversal choices, camera handoff and mosaic preview. A build called v5 was advertised, but the regenerated archive contained only a placeholder README. The operator asked to rename the intended latest build v4 because version 4 had been skipped. A v4 source listing was subsequently supplied, but successful installation or complete execution was not demonstrated. The v4 name is historical and is not the current standalone project's release number.

The earlier `handoff.md` was written to continue the OctoPrint plugin. It is now superseded as an implementation handoff. Its useful capture rationale is preserved here; its suggested next steps for repairing and installing the plugin do not apply to the adopted architecture.

Additional prototype review findings worth retaining to avoid repeating the same patterns:

- Queuing a G-code move through a host API is not evidence that physical motion has completed. The old loop could acquire an image before reaching the target. An `M400` completion barrier with verified firmware acknowledgement was proposed, not tested. The same issue applies to homing and focus moves.
- Long-running synchronous capture in an HTTP request undermined status polling and cancellation. Use the current agent/job architecture rather than reviving that API loop. Cancellation must stop further acquisition, preserve the applicable data lifecycle and avoid assuming that an already queued motion can be instantly undone.
- The proposed dynamic `_printer.register_receive_hook()` for M114 was not verified against OctoPrint. There is no reason to recreate an OctoPrint-specific hook for the standalone serial controller.
- Early direct-capture command examples omitted explicit PNG encoding despite using a `.png` filename, used immediate capture and proposed fixed white-balance gains of 1.0/1.0 without calibration. They are not authoritative camera command lines. Use the active compatibility report and verified camera options.
- Reusing a common tile folder and filenames could overwrite an earlier capture. The current staging README's per-fiche directory and acknowledgment rules supersede that design.
- Status polling, front-end settings bindings, preview URL serving, cancellation and relay logic were not validated on the actual OctoPrint installation. No old archive or listing should be treated as a tested software baseline.

These observations concern historical source listings and reported artifact failures, not new compatibility tests.

## 9. Related repository material

- [CR-MFDIG-01 — Camera Stack & Capture Node Hardware Compatibility](CR-MFDIG-01.md): later camera findings and hardware allocation; supersedes the planned Pi 5/OctoPrint deployment.
- [DN-MFDIG-05 — Historical Capture and Processing Design Trade Studies](DN-MFDIG-05.md): spreadsheet provenance, tiled imaging rationale, processing alternatives, FOV/count formula, compute and ingest trade studies.
- [Capture node](../capture-node/README.md), [camera agent](../capture-node/agent/camera/README.md), [motion agent](../capture-node/agent/motion/README.md), [staging](../capture-node/agent/staging/README.md): current capture component responsibilities and completed-batch lifecycle.
- [Hardware](../hardware/README.md) and [mechanical notes](../hardware/notes/README.md): present repository locations for hardware configuration and calibration.
- [Processing server](../processing-server/README.md): centralized operator interface and processing responsibilities.

**Disposition:** Preserve the operator's historical preferences, reported hardware observations and geometry conventions. Do not re-open OctoPrint, per-tile camera service cycling, Excel integration, the old Pi 5 allocation or the prior plugin versioning as active design choices. Where later requirements differ, retain the later requirements; this note exists only to explain the earlier reasoning.
