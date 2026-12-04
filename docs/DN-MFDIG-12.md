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
| Target image architecture | ARM64 tested on HW1 | AMD64 |
| Host OS | Raspberry Pi OS Lite on HW1. Exact installed release and kernel pending. | Headless Linux; exact distribution/release TBD |
| Application | Thin Python capture agent | FastAPI, SQLite, processing pipeline |
| Hardware access | USB serial, CSI camera, optional GPIO/SPI | Persistent storage/network |

Docker Compose and GHCR versioned images are proposed deployment mechanisms, not implemented services. Use pinned tags/digests and rollback; avoid production dependence on mutable `latest` tags.

On December 3, 2026, the operator loaded `mfdig-capture:hw1` on the Pi. The one-shot commands reached Marlin over USB and saved full-resolution IMX477 PNGs from CSI to host storage. See the [HW1 Dockerfile and launcher](../capture-node/README.md) and [bench log](TL-MFDIG-03.md).

## 3. Persistence and hardware access

Mount node configuration and staged datasets from host storage; preserve incomplete datasets locally and retain successful batches until transfer acknowledgment per existing staging contract. Persist processing configuration, database, raw datasets, workspaces and outputs independently of disposable containers.

Expose only required devices and permissions. Qualify serial device identity, enumeration and reconnection after USB unplug/replug (device mappings may require container recreation). Verify camera userspace/kernel pipeline compatibility on the target host. If necessary, qualify a minimal host camera helper rather than reintroducing a preview service or printer stack. Optional GPIO/SPI access is separate from motion transport.

## 4. Qualification gates

- HW1 full-resolution PNG encoding and saving passed. Record the remaining host and camera package versions and a focused reference tile in [CR-MFDIG-01](CR-MFDIG-01.md) and [TL-MFDIG-03](TL-MFDIG-03.md).
- HW1 answered a stationary firmware query. Reconnection and recovery still need testing. [CR-MFDIG-02](CR-MFDIG-02.md) covers HW2 serial qualification.
- Memory and CPU behavior on Pi 3B+ during representative capture and encoding.
- Storage capacity and completed-batch retention/recovery.
- Restart and power-loss behavior, persistent SQLite data and safe motion recovery.
- Local-network transfer and processing throughput; no change to the existing job/dataset contract is implied.

## 5. Open items

Record the installed HW1 OS release and kernel for reproducibility. Repeat deployment and check device access after restart or USB reconnection. Processing-server packaging, Compose configuration, registry and CI details, storage sizing and batch recovery remain open.

## References

[CR-MFDIG-01](CR-MFDIG-01.md), [DN-MFDIG-11](DN-MFDIG-11.md), [CR-MFDIG-02](CR-MFDIG-02.md).
