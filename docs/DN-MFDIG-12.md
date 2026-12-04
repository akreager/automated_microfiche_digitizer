# DN-MFDIG-12 — Container Deployment Architecture

**Document type:** Design Note
**Project:** MFDIG — Microfiche Digitizer
**Status:** Active Direction / Details Pending
**Recorded:** 2026-11-30

## 1. Decision

Use Docker to maximize deployability and reproducibility on capture nodes and the processing server. The embedded motion controller remains independent firmware, not a container. The Pi runs a headless Linux host with no operator-facing web server. OctoPrint is out of scope.

## 2. Deployment candidates

| | Capture node | Processing server |
|---|---|---|
| Host | Pi 3B+, 1 GB RAM | Dell Optiplex MFF, 9th-gen i5, 16 GB DDR4 |
| Target image architecture | ARM64 proposed; qualify camera/OS first | AMD64 |
| Host OS | Raspberry Pi OS Lite candidate; exact release TBD | Headless Linux; exact distribution/release TBD |
| Application | Thin Python capture agent | FastAPI, SQLite, processing pipeline |
| Hardware access | USB serial, CSI camera, optional GPIO/SPI | Persistent storage/network |

Docker Compose and GHCR versioned images are proposed deployment mechanisms, not implemented services. Use pinned tags/digests and rollback; avoid production dependence on mutable `latest` tags.

## 3. Persistence and hardware access

Mount node configuration and staged datasets from host storage; preserve incomplete datasets locally and retain successful batches until transfer acknowledgment per existing staging contract. Persist processing configuration, database, raw datasets, workspaces and outputs independently of disposable containers.

Expose only required devices and permissions. Qualify serial device identity, enumeration and reconnection after USB unplug/replug (device mappings may require container recreation). Verify camera userspace/kernel pipeline compatibility on the target host. If necessary, qualify a minimal host camera helper rather than reintroducing a preview service or printer stack. Optional GPIO/SPI access is separate from motion transport.

## 4. Qualification gates

- Full-resolution lossless camera capture using the qualified camera stack; record host and container versions in CR-MFDIG-01 or a follow-on report.
- Serial communication and recovery using CR-MFDIG-02.
- Memory and CPU behavior on Pi 3B+ during representative capture and encoding.
- Storage capacity and completed-batch retention/recovery.
- Restart and power-loss behavior, persistent SQLite data and safe motion recovery.
- Local-network transfer and processing throughput; no change to the existing job/dataset contract is implied.

## 5. Open items

Host OS and image architecture, camera device/library requirements, Compose configuration, registry and CI details, exact storage sizes, startup and recovery behavior. No Dockerfiles or deployment scripts are claimed to exist or work yet.

## References

[CR-MFDIG-01](CR-MFDIG-01.md), [DN-MFDIG-11](DN-MFDIG-11.md), [CR-MFDIG-02](CR-MFDIG-02.md).
