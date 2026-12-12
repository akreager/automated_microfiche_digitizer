# Staging

Local tile staging, batch transfer, and lifecycle management.

`publish.py` writes staged files atomically and exclusively: each to a temporary name, synced, then hard-linked into place, all or none. `still.full` uses it for a raw tile and its sidecar. `datasets.py` writes, lists and acknowledges scan-job datasets ([DN-MFDIG-16](../../../docs/DN-MFDIG-16.md) §7, §8) with the same helpers.

## Dataset layout

```
<staging.dir>/
├── active/<dataset_id>/       being written; never pulled
├── ready/<dataset_id>/        complete; the server pulls from here
├── incomplete/<dataset_id>/   failed or interrupted; never acknowledged
└── acks.jsonl                 one line per acknowledged dataset
```

`dataset_id` is the UTC start and the job's ID, `YYYYMMDDTHHMMSSZ-<job_id>`. Each dataset holds:

| File | Contents |
|---|---|
| `job.json` | The submitted job, byte-for-byte |
| `dataset.json` | `mfdig.dataset/1`: IDs, state, times, agent version, node config hash, firmware, camera, calibration snapshot, settings, light, tile counts, focus mode used and any fallback, warm-ups (each with its trigger, `start` or `resume`), pauses and the fault |
| `tiles/<tile_id>.raw` or `.y8` | One payload per tile (§7.3), CSI-2 packed RAW12 or 8-bit luma |
| `tiles.jsonl` | One `mfdig.tile/1` record per tile, appended after its payload (§7.4) |
| `focus.jsonl` | Every focus sweep, and the plan with its leave-one-out differences |
| `telemetry.jsonl` | Every node event while the job ran |
| `SHA256SUMS` | `sha256sum -c` format, every other file, sorted; written last, in `ready/` only |

Every file is written under a temporary name (`.mfdig-*.tmp`), synced, then renamed or linked, so a final name always holds complete bytes. JSON-lines files are appended a whole line at a time and synced. The rename from `active/` to `ready/` is the completion signal. Only `dataset.ack` with the SHA-256 of `SHA256SUMS` deletes a dataset; the operator removes `incomplete/` ones after diagnosis.
