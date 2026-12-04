# DN-MFDIG-05 — Historical Capture and Processing Design Trade Studies

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded where indicated  
**Recorded:** 2026-11-30  
**Source:** September 2025 ChatGPT discussion: spreadsheet replacement, capture architecture, image processing, ingest and server UI.  
**Repository comparison:** main tree `db048c580aa948e280e7afda2b5a8186740a19bd`.

## 1. Purpose and authority

Preserve earlier decisions, rejected alternatives, observations and preliminary estimates to avoid re-litigating settled questions. This is not an implementation specification, compatibility report, benchmark or new work order. Current repository architecture and later approved decisions take precedence. Proposals were not necessarily adopted or tested.

Number 05 avoids the unregistered DN-MFDIG-01 and DN-MFDIG-04 already referenced in CR-MFDIG-01 and leaves the intervening numbers available. No current architecture or hardware baseline is changed by this note.

## 2. Original spreadsheet and operator interface

The original workbook was `G-Code Generator; GM Parts Catalog.xlsx`. Its four sheets were described by the operator as follows:

| Sheet | Purpose |
|---|---|
| Data input | Enter fiche information and identify occupied document positions in a grid. |
| Processing | Conditionally enable or disable commands according to document occupancy. |
| G-code descriptions | Library of command-description comments. |
| G-code output | Assemble processing results into conventional G-code. |

The workbook was an operator interface, not an intended runtime dependency. Early OctoPrint prototypes (v0.1–0.3) retained Excel cell mappings and import, contrary to the subsequent clarification that the input sheet itself should be recreated in the interface. Clickable cells, grid dimensions, fiche metadata, motion settings and preview/generate/stream controls were proposed, not validated workbook parity. Exact worksheet cells and formulas were not successfully inspected in the original discussion.

**Superseded:** OctoPrint, workbook-dependent execution and manual document occupancy as a prerequisite to scanning. CR-MFDIG-01 and capture-node/README.md describe the standalone thin agent and central operator interface. Retain separation between operator job data, motion planning and execution; do not reintroduce Excel or printer-specific UI solely for historical compatibility.

## 3. Optical strategy evolution

The converted printer replaced its extruder with a microscope lens and Raspberry Pi camera; the heated bed became a light box and fiche holder. Initially the goal was one high-resolution exposure per document, with height and manual lens focus set so a document approximately filled the sensor. Mixed document sizes and orientations required different setups.

The revised strategy captures overlapping high-resolution tiles over the entire viewable fiche, decoupling physical setup from individual document geometry. The subsequent decision was to process individual documents rather than necessarily render a full-resolution fiche mosaic.

### 3.1 Observations and planning inputs

- Viewable fiche area reported as 90.3 × 148 mm.
- Test PNGs: 4056 × 3040 pixels, approximately 16 MB each (observed, not a universal file size).
- Hundreds of fiches; dozens of documents per fiche, generally letter/A4 proportions, occasionally large blueprint-like drawings.
- Regular grids observed, with documents separated by a few millimeters. Both negative documents on transparent backgrounds and positive documents on dark backgrounds were observed; color space also varies.
- Physical per-frame field of view was not measured in this thread. Fiche dimensions and sensor resolution alone cannot determine tile count.

### 3.2 Early geometric planning

For fiche width W, height H, measured fields of view Fx/Fy, and fractional overlap o, proposed maximum pitches are Fx(1−o) and Fy(1−o). Coverage counts are max(1, ceil((W−Fx)/(Fx(1−o)))+1) and the analogous expression for H/Fy. The minimum-one guard is an editorial clarification. Edge placement, orientation and calibration remain the responsibility of the current planner.

The initial overlap recommendation was 10–15%, starting at 15%; this was not a measured optimum. Suggested FOV calibration: image a ruler or measure stage displacement required to move a recognizable feature across the frame. Proposed tile names and manifest fields: row, col, x_mm, y_mm, filename. Fixed exposure and settling dwell were suggested. Current staging metadata and camera/motion contracts take precedence.

### 3.3 Later decision (2026-11-30): overview-guided tile selection

**Operator decision, recorded after this note's source discussion.** For HW2, a fixed, non-magnified secondary camera will capture the whole fiche, and that overview image will guide which high-resolution tiles are acquired. This **supersedes full-fiche tile acquisition as the HW2 baseline**: the microscope camera visits only the tile footprints needed to cover detected documents, not every position over the viewable area. The origin of the idea and the camera discussion are in [DN-MFDIG-14](DN-MFDIG-14.md) §5.1.

Scope of the change:

- **Still in force:** the per-document output decision (§4) and the overlapping-tile, multi-tile-per-document imaging strategy above. This is not a return to one-document-per-exposure scanning (§8).
- **Brought forward:** segmentation into a document layout happens *before* high-resolution acquisition. The same overview is a natural input to the Hough-based segmentation stage, which already works from "a fiche overview image".
- **Changed:** the per-fiche tile set depends on detected document geometry instead of being a fixed grid.

Constraints carried over from §4 and the staging contract:

- Map overview pixels to machine coordinates through a calibrated transform.
- Select tiles by their actual footprint intersecting a document's extent plus a margin, never by tile-centre inclusion, so document margins are not clipped.
- A missed or merged document means the archive loses data that cannot be recovered later without rescanning. The policy for that case (whether low-confidence detection falls back to a full-grid scan) is open.

**Open:**

- Overview camera hardware, mounting and calibration.
- Where detection runs (on the node or on the server) and how the selected tile list enters the job contract.
- Whether the overview image is kept in the staged dataset (`meta.json`).
- Selection margin and minimum overlap.
- Low-confidence and fallback behaviour.

None of this has been tested.

## 4. Processing alternatives and rationale

The pipeline READMEs already specify normalization, Hough segmentation and per-document ORB/AKAZE stitching. The missing historical context is the alternatives and reasons for the chosen direction.

| Alternative | Historical disposition |
|---|---|
| Fiji/ImageJ Grid/Collection Stitching | Proposed exploratory microscopy-grid baseline using known positions and overlap; not selected as a production dependency. |
| Hugin/Panotools | General panorama alternative; not selected. |
| ASHLAR, MIST, BigStitcher | Microscopy-oriented candidates; mentioned but not evaluated. |
| OpenCV | Favored for custom automation and known-stage-coordinate alignment; current repository specifies feature/transform/blend stages. |
| libvips/pyvips, pyramidal BigTIFF, DeepZoom | Proposed for streaming huge whole-fiche mosaics and zoomable viewing; not required by the later per-document output decision. |

Whole-fiche stitching was replaced by identifying documents on a reduced-resolution overview, mapping their boundaries back to capture coordinates, selecting intersecting tile footprints and stitching only required regions. This avoids materializing the entire full-resolution fiche and yields one TIFF/PNG per document. It reduces potential peak working-set size; total processing time savings are not established because neighboring documents may share tiles.

The operator explicitly required Hough line detection and flexibility across document sizes and polarities. Retrospective engineering cautions: Hough lines should provide structural evidence rather than force every fiche into a uniform Cartesian grid. Large drawings, empty cells, double gutter edges, text lines and partial grid lines are relevant failure cases. Use calibrated transforms and actual tile footprints, not tile-center inclusion or assumed overlap; avoid clipping document margins. Manual correction and confidence flags were suggested, not approved requirements.

The historical `fiche_detect_and_partition.py` was conceptual. Its polarity selection compared Canny edge sums of opposite binary polarities, not a reliable polarity classifier; rotation options did not implement actual deskew; footprint inference assumed 15% overlap and matching coordinate origin; and global line intersections formed every cell. These are retrospective observations of the code shown in the thread, not experimental results. Do not qualify it as production code.

## 5. Compute, memory and storage trade study

The operator preferred used office desktops and expected capture/ingest to become the bottleneck. Final processing on the Pi was rejected. DDR4 capacity was favored over purchasing DDR5 specifically for this workload. CPU, RAM capacity, decoding, compositing and storage were considered more relevant than memory generation alone. GPUs were discussed as optional accelerators for supported feature extraction/matching and blending, not mandatory hardware.

A 4056 × 3040 tile contains 12,330,240 pixels. An RGB8 representation occupies about 37 MB (35.3 MiB); 160 such tiles total 5.92 GB before intermediate buffers. At the reported 16 MB PNG size, 160 tiles occupy roughly 2.56 GB on disk before preview and packaging. A 15%-overlapped 16 × 10 grid produces approximately 55,770 × 26,296 pixels, 1.47 Gpx and 4.4 GB RGB8 for a full mosaic. These are recalculated illustrative values, not actual measured grid or channel format.

Historical assistant estimates for 160 tiles and a whole-fiche streaming workflow:

| CPU | Grid-only | Grid + neighbor refinement |
|---|---:|---:|
| Core i7-8700K | 2–4 min | 5–10 min |
| Ryzen 7 3700X | 2–3.5 min | 4–9 min |
| Xeon E5-2690 v4 | 2–4 min | 5–10 min |
| Core i9-10900 | 2–3 min | 4–8 min |

**Unvalidated estimates**, not benchmarks or predictions for the current per-document pipeline or adopted ninth-generation i5/16 GB Optiplex MFF. Historical suggestions of 32–64 GB RAM, 8–12 cores, dual 1–2 TB NVMe RAID0 scratch and optional CUDA GPU were shopping guidance, not minimum requirements. RAID0 was proposed for scratch, not archive storage; its benefit is unmeasured and it increases failure exposure. No GPU speedup, DDR4/DDR5 comparison or cloud cost break-even was measured.

Cloud was considered for occasional burst compute; local processing was preferred in discussion for hundreds of fiches, predictable ownership costs and avoiding external transfer. No cloud service was selected. Current server hardware is documented in the root and processing-server READMEs. Benchmark actual segmentation, alignment, decoding, blending, output and ingest before reopening hardware selection.

## 6. Ingest trade study and historical transfer preference

The operator clarified that “remote server” means another computer on the same home LAN, not an internet-hosted system. The operator explicitly selected processing-server-initiated pull via rsync/SSH after discussing push, SMB and NFS. Server-controlled scheduling/backpressure, resumability and avoiding permanent mounted shares were the rationale. Neither SMB nor NFS was selected. Current capture-node documentation specifies complete-batch delivery and acknowledgment without explicitly identifying the transfer initiator. This records historical preference, not a change to the current contract.

Early capacity assumption: 2–3 capture stations per processing server, each with 1 TB SSD staging because of prior microSD failures. This was an earlier hardware assumption, not a current procurement specification. The later Pi 3B+ architecture and reconsidered buffer sizing supersede the earlier assumptions. Early packaging concept: compressed folder of raw captures, manifest CSV and overview/preview under 1 GB; tar.zst, SHA-256 sidecars and ready markers were proposed. Current staging README instead describes a directory with meta.json and numbered PNGs; do not silently change the active format.

Durability rationale: only completed captures become eligible for transfer; verify the complete dataset before durable queue acknowledgment; make retries idempotent; remove only exact acknowledged source datasets. Partial datasets remain for inspection/retry. Earlier shell snippets were illustrative and not production-safe: file filters did not actually gate transfers on ready-marker presence, checksum generation used an unqualified basename, multi-file moves were not atomic, and time-based deletion did not prove acknowledgment. Do not reuse unchanged.

Network assumptions: consumer router, gigabit switches, mixed Cat5e/Cat6, home LAN. Sequential pulls and optional bandwidth limiting were proposed to avoid shared-link contention. Dedicated 2.5GbE and USB3 NICs were considered for Pi 4/5; **superseded** by Pi 3B+ hardware (shared USB 2.0 bus, no USB3). Old Pi 4/5 throughput estimates do not apply. No transfer benchmark was performed. Same-switch LAN traffic need not traverse the router; shared uplinks, CPU and storage still matter. Do not upgrade the network based on old estimates.

## 7. Database and operator dashboard requirements

Existing documentation specifies FastAPI, SQLite/SQLModel, Fiche/Document/Node tables, heartbeat routes, dashboard, fiche detail and ZIP download. The operator explicitly requested recording fiche name, date/time, processing duration per fiche and number of extracted documents. Those metrics are additional detail to the existing model README.

Early candidate schema: separate capture and processing timestamps, processing_secs, num_documents, source/title/ID, bundle/preview references and job status; per-document index, image path, bounding box, tile count and file size; node name/IP, last seen, queued jobs, free space and status. These are not a frozen schema. Proposed heartbeat interval: 30–60 seconds; offline after 120 seconds; neither is an adopted timeout.

The operator wanted a headless server with a web interface showing basic capture-node status, a database view and downloadable ZIP of documents belonging to a selected fiche. Dashboard counts, average processing time, logs, thumbnails, filters and ZIP caching were assistant suggestions. Centralized UI supersedes the node-local OctoPrint UI.

The starter `fiche_server_app.zip` was offered, but its final generation code replaced main.py with a placeholder. It is not a working server deliverable. The earlier proposed implementation also accumulated the ZIP in RAM despite calling it streaming, accepted unrestricted file paths, and registered completion before all documents were registered. Do not revive that prototype; validate completion, file access and bounded-memory downloads in the real implementation. These observations concern code shown in the thread, not a new runtime test.

## 8. Disposition

Do not reopen solely because they appeared in early discussions: Excel/OctoPrint operation, one-document-per-exposure scanning (overview-guided *multi-tile* selection, §3.3, is a separate, adopted HW2 direction), Pi-based final stitching, mandatory whole-fiche BigTIFF output, Pi 4/5 and USB3 networking, SMB/NFS ingest, cloud-first processing or speculative workstation upgrades.

Retain operator observations, original interface intent, document-first reasoning, local pull preference, data lifecycle safeguards and explicit database metrics. Unresolved implementation details belong in the current architecture, compatibility report or test plan, not in revival of old prototype code.

## 9. Related repository material

- [CR-MFDIG-01 — Camera Stack & Capture Node Hardware Compatibility](CR-MFDIG-01.md)
- [Capture node](../capture-node/README.md) and [staging](../capture-node/agent/staging/README.md)
- [Processing server](../processing-server/README.md) and [pipeline](../processing-server/pipeline/README.md)
- [Segmentation](../processing-server/pipeline/segmentation/README.md), [stitching](../processing-server/pipeline/stitching/README.md), [storage](../processing-server/storage/README.md)
- [Database models](../processing-server/webapp/models/README.md), [routes](../processing-server/webapp/routers/README.md), [templates](../processing-server/webapp/templates/README.md)
