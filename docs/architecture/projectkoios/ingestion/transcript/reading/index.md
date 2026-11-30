# `projectkoios.ingestion.transcript.reading`

Reading-scale transcript evidence and deterministic projections. This package is distinct from clean-transcript normalization, Workflow orchestration, Search chunking, and nominal transcript bases.

[`evidence`](evidence/index.md) owns the canonical rebuildable reading-evidence projection required by page projection.

[`readiness`](readiness/index.md) owns a pure operator-facing observation that makes document and note scope, native/OCR selection, mathematical limitations, and the machine-unreviewed boundary explicit without changing canonical evidence schemas.
