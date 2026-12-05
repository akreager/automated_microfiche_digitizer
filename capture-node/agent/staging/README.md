# Staging

Local tile staging, batch transfer, and lifecycle management.

`publish.py` writes staged files atomically and exclusively: each to a temporary name, synced, then hard-linked into place, all or none. `still.full` uses it for a raw tile and its sidecar. The dataset layout and transfer for scan jobs are being defined in [DN-MFDIG-16](../../../docs/DN-MFDIG-16.md), a draft, which replaces the PNG layout below.

## Staging Directory Layout

```
/home/pi/capture-staging/
└── FICHE-YYYYMMDD-NNN/
    ├── meta.json       # Fiche metadata, grid layout, capture parameters
    ├── tile_00_00.png
    ├── tile_00_01.png
    └── ...
```

A staging directory is created at the start of each scan. On successful capture and confirmed server acknowledgment, the directory is deleted. On failure, it remains for operator inspection and retry.
