# DN-MFDIG-10 — Historical Mosaic Compute, Exposure and Edge Sharpness Trade Studies

**Document type:** Design Note  
**Project:** MFDIG — Microfiche Digitizer  
**Status:** Historical / Superseded  
**Recorded:** 2026-11-30  
**Source:** ChatGPT discussion on Pi 5 document mosaicing, multiple exposures and observed edge softness.  
**Repository comparison:** tree `8403ff09bd816405a3b8639b06ae12f0931dca6e`.

## 1. Purpose and authority

Preserve missing historical rationale and observations to prevent re-litigating earlier decisions. This note is not a benchmark, test report, implementation specification or new work order. Current repository documentation and later approved decisions take precedence.

DN-MFDIG-05 already covers per-document processing, compute alternatives and the abandonment of Pi-based final stitching. DN-MFDIG-06 covers scan geometry and autofocus. The stitching README already specifies the basic registration and blending pipeline. This note supplements those records rather than restating the architecture.

## 2. Historical Pi 5 processing feasibility

The operator considered a Raspberry Pi 5 with 4 GB RAM and a 1 TB NVMe drive for individual document processing, assuming most documents would require no more than six tiles. Six is a historical workload assumption, not a hard limit or measured distribution.

Small document mosaics were considered plausibly feasible with bounded memory and sequential processing. No implementation or benchmark was run. CR-MFDIG-01 allocates two Pi 3B+ units to capture, the ninth-generation Core i5 Dell Optiplex MFF with 16 GB RAM to processing, and reserves the Pi 5 for other work. Do not reopen that allocation based on this feasibility discussion.

At 4056 × 3040, a decoded grayscale 8-bit tile occupies 12.33 MB; six occupy approximately 74 MB (70.6 MiB). RGB8 requires approximately 222 MB for six tiles, before masks, warps, float buffers and pyramids. The original response understated memory for its hypothetical 12–24 MP grayscale tiles by a factor of two. NVMe capacity is not a substitute for RAM.

Historical, unmeasured timing estimates were 0.5–3 seconds per adjacent-pair feature match, 0.5–2 seconds per warp/blend and roughly 5–20 seconds per six-tile document, potentially 30–60 seconds for harder cases. These are not acceptance criteria or reliable throughput predictions; decoding, output encoding, canvas size and registration failures were not characterized.

Additional suggestions not established as requirements:

- Match reduced-resolution images (roughly 1/4–1/8 linear scale), with ORB around 5,000–8,000 features or AKAZE as a candidate fallback; refine at higher resolution where necessary.
- Use known stage geometry to constrain matching and warp full-resolution data after estimating consistent transforms. Consider exposure compensation, seam selection and three to five multiband levels.
- Limit simultaneous documents and intermediate buffers; use disk rather than RAM-backed temporary storage for large scratch data.
- Pi-specific suggestions included a 64-bit OS, ARM SIMD and parallel OpenCV builds, active cooling and optional compressed swap. None constitutes a current deployment requirement.

The illustrative pseudocode matched every tile directly against tile zero, which fails when distant tiles do not overlap it. A connected adjacency graph with consistent global transforms is needed; incremental blending can also introduce order dependence. Do not reuse the pseudocode as production code. For calibrated planar capture, prefer the simplest transform supported by measured geometry rather than assuming unconstrained homography is always necessary.

## 3. Multiple exposures per tile

The operator asked whether additional exposures offered benefits beyond increased processing time. The historical recommendation was a single well-exposed capture by default, with extra exposures justified only by demonstrated image-quality gains. This was advice, not an explicitly approved capture-mode specification.

| Method | Potential benefit | Limitation |
|---|---|---|
| Exposure bracketing / HDR | Preserve detail across unusually large film-density ranges | Additional acquisition, storage and merging; requires radiometric consistency and registration |
| Repeated identical exposures | Reduce independent random noise by averaging (standard deviation ideally scales as 1/sqrt(N)) | Does not remove systematic blur or fixed-pattern errors; motion may degrade the result |
| Single higher-bit-depth RAW exposure | Retain more sensor tonal information before rendering | Does not recover saturated data; actual sensor and capture format support must be verified |

Stable diffuse illumination, appropriate exposure and gain, and tonal adjustment were preferred before adding routine multi-exposure capture. CLAHE and gamma/log adjustments may improve readability but cannot recover clipped or absent detail. Flat-field correction can address illumination and sensitivity variation; a proper dark/flat calibration is not simply subtracting a blank fiche image. Higher-bit-depth capture was suggested, not selected as a replacement for the current output format.

Additional exposures increase capture count and approximately multiply source storage by the number of exposures; processing cost need not scale identically. Mechanical settling and any inter-exposure movement matter. No HDR, averaging or RAW comparison was performed in the thread. Reconsider only if representative captures demonstrate clipping, noise or recoverable detail that cannot be adequately addressed by baseline capture.

## 4. Observed edge sharpness loss

**Operator observation:** Test images were sharp at the center; outer edges remained readable but were less sharp. No image, quantitative sharpness map, lens setting or measured blur width accompanied this report. The cause was not established.

Possible causes discussed were field curvature or other lens aberrations, nonparallel film/sensor planes, film unevenness and limited depth of field. These are hypotheses, not diagnosed faults.

Mosaicing can only replace a soft region with sharper data if another tile actually contains a sharper view of the same region. Standard multiband blending does not automatically select the sharpest source. Registration and blending may instead spread blur or introduce doubled fine lines. A calibrated spatial sharpness weight or quality-aware seam is a possible mitigation, not an adopted algorithm.

The historical suggestion to increase overlap from 5–10% to 15–20% was exploratory and does not replace earlier overlap choices or the current planner. At 15% overlap, the shared strip lies near both tile edges, not necessarily near either optical center. If a symmetric soft border occupies fraction b of each tile dimension at each edge, the usable central width is (1−2b) times the full width. For a regular grid, overlap of at least 2b is needed to avoid gaps between usable central regions, assuming accurate placement and sufficient coverage at the fiche perimeter. For example, a 10% soft border on each side implies at least 20% overlap in that dimension. This is a retrospective geometric clarification, not a measured optimum. Evaluate X and Y independently and account for outer boundaries and corner softness.

Other historical mitigation candidates:

- Check fiche flatness and camera-to-film parallelism before attributing softness to the lens. Four-corner Z leveling addresses between-position height variation, not necessarily within-tile field curvature.
- Stop down if the optics permit, balancing depth of field and aberrations against diffraction and exposure time.
- Consider flat-field macro/reproduction optics only if existing optics prove inadequate.
- Mild sharpening or deconvolution may improve perceived detail but cannot reliably restore information never resolved. Flat-field illumination correction does not correct optical defocus.

No overlap optimization, optical replacement, focus map or sharpening experiment was completed in this thread. If the issue becomes material, characterize center/edge/corner sharpness on a representative target across Z before changing overlap or optics. Focus stacking was not evaluated in the original discussion; do not confuse it with exposure bracketing.

## 5. Disposition

Retain the reported edge softness as historical evidence and the exposure/compute alternatives as conditional trade-study rationale. Do not restore Pi 5 processing, require NVMe on capture nodes, impose a six-tile limit, change the overlap baseline or add HDR/stacking by virtue of this note. Current processing-server architecture remains authoritative.

## References

- [CR-MFDIG-01 — Camera Stack & Capture Node Hardware Compatibility](CR-MFDIG-01.md)
- [DN-MFDIG-05 — Historical Capture and Processing Design Trade Studies](DN-MFDIG-05.md)
- [DN-MFDIG-06 — Historical Capture Controls, Scan Geometry and Autofocus Decisions](DN-MFDIG-06.md)
- [Stitching pipeline](../processing-server/pipeline/stitching/README.md)
