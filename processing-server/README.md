# Processing Server

FastAPI + SQLite server running on the Dell Optiplex MFF. This is the single point of operator interaction for the entire system.

## Responsibilities

- Receiving and ingesting complete fiche tile batches from capture nodes
- Running the image processing pipeline (stitching, segmentation, normalization)
- Maintaining the fiche database
- Serving the web dashboard to operators
- Exposing the REST API consumed by capture node agents
- Monitoring capture node heartbeats and status

## Hardware

Dell Optiplex MFF, Intel Core i5 9th gen, 16 GB DDR4

## Deployment

Docker is the intended packaging strategy on the Dell Optiplex. Persist application configuration, SQLite database, incoming datasets, processing workspaces and completed outputs outside disposable containers.

Capture node firmware and serial communication are node-local implementation details. The processing server communicates through the job, status and dataset interfaces. See [DN-MFDIG-12](../docs/DN-MFDIG-12.md).
