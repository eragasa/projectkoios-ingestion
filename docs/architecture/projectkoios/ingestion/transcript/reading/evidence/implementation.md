# `projectkoios.ingestion.transcript.reading.evidence` implementation

## Status and clean-break boundary

Clean rewrite. Foundational values, exact producer-input records, current structured-item and clean-text producers, canonical document/page/block values, independent inventory reconciliation, and the pure `ReadingEvidenceProjectionActionizer` are implemented. Persistence, migration, and page projection remain separate slices. Prototype code remains executable discovery material until replaced, but it is not authoritative for API, wire format, identity, or persistence. Every new package initializer is a docstring-only marker; defining leaves are imported directly.

## Exact producer input

`ReadingEvidenceProjectionRequest` binds:

- one `ReadingDocumentProducerEvidence`;
- complete `ReadingPageTextProducerEvidenceInventory` with separate native/OCR streams and explicit selection;
- complete `ReadingStructuredItemProducerEvidenceInventory` owning semantic item kind and order;
- complete `ReadingCleanTextProducerEvidenceInventory` owning cleaned source-block text and transformations;
- complete figure, table, and equation producer inventories;
- exact managed artifact references;
- one expected inventory; and
- immutable `ReadingEvidenceProjectionConfiguration` and limits.

The request contains no canonical output pages. Producer document/source/page identities and each clean record's exact selected page stream must agree before any join or identity derivation. The managed inventory must equal—rather than merely contain—the source and retained-producer references.

## Current producer actions

`ReadingStructuredItemProducerActionizer` projects one exact current `StructuredTranscriptionResult` and complete page-text producer inventory into structured-item evidence. It omits page anchors, maps only the closed prose/heading/figure/table/equation vocabulary, converts source join keys into typed identities, and derives contiguous order independently per page. Its immutable result binds the source transcription identity and every page-text producer identity.

`ReadingCleanTextProducerActionizer` projects one exact current `CleanTranscript`, its exact `StructuredTranscriptionResult`, and complete page-text producer inventory into clean-text evidence. Each block is bound to the explicit selected page stream. The action reconstructs non-overlapping raw-coordinate transformations for current dehyphenation, control/soft-hyphen sanitation, and whitespace normalization, then requires exact replay to the retained clean text. It also normalizes valid source geometry against the exact extracted page dimensions and replaces invalid geometry with `bounding_box=None` plus a linked warning identity. Unsupported or stale transformation or source evidence fails closed. Its immutable result binds the source clean-transcript identity and every page-text producer identity.

These actions are current producers, not compatibility adapters or legacy decoders. They perform no I/O, preserve no prototype wire bytes, and do not construct canonical reading pages. Structured source-block sequences preserve producer-declared order through `ReadingSourceBlockIdentityInventory`; they are not identity-sorted.

Figure, table, and equation records compose `ReadingProducerLineage`, which owns shared source-object/page/span/warning/artifact/producer validation. Figure and table records additionally compose `ReadingVisualAssessment`, which owns typed associations and confidence/status/review state. Derived identities use `init=False` fields and are computed after semantic validation; future persistence decoders must compare stored identity text with the reconstructed value at the external boundary rather than accepting an identity as constructor input.

## Deterministic projection

`ReadingEvidenceProjectionActionizer` is the sole normal constructor of complete `ReadingEvidenceDocument` values. It performs no I/O. Canonical values are split by semantic ownership across `block/`, `caption/`, `page/`, `document/`, `lineage/`, `limitation/`, `inventory/`, and `reconciliation/` defining leaves. Projection identities are hierarchical: large bounded inventories are fingerprinted once, and request/document/result identities consume only their small typed aggregate identities.

For text items:

1. accept only configured structured item kinds `PARAGRAPH` and `HEADING`;
2. resolve every structured source-block identity to exactly one `ReadingCleanTextProducerEvidence` on the same page and selected page stream;
3. require resolved records to be contiguous in clean-text producer order and unused by another emitted text item;
4. derive output text as the exact clean texts joined with one `"\n"` separator in producer order;
5. assign paragraph/heading role and page order from the structured item; and
6. bind `ReadingTextBlockProjectionBasis.CLEAN_PRODUCER_EXACT`, structured item identity, clean-text record identities, raw/clean digests, and transformation evidence into block identity.

For visual/equation items, the projector joins structured source-object identity and page/order to exactly one eligible producer record. Figure captions are selected only from explicit `CAPTION` associations under the configured deterministic rule. Table evidence remains structured evidence, not invented text. Only configured primary equation evidence enters ordered blocks; auxiliary/rejected evidence remains retained outside the ordered block inventory. Equation text never enters page text merely because recognition succeeded.

Unmatched required structured items, multiply matched producer records, page disagreement, duplicate source use, missing references, inconsistent review gates, or out-of-bound work fail projection. No adapter or MongoDB provider infers missing semantics.

## Canonical values

- `ReadingTextStreamKind`: `NATIVE` and `OCR`.
- `ReadingTextSelectionBasis`: `NATIVE_EXACT` and `OCR_COMPOSITION_EXACT`.
- `ReadingTextBlockProjectionBasis`: `CLEAN_PRODUCER_EXACT`.
- `ReadingAssociationRole`: `CAPTION`, `LEGEND`, `NOTE`, `SUBFIGURE_LABEL`, `TITLE`.
- `ReadingVisualEvidenceStatus`: `PROPOSED`, `AMBIGUOUS`, `OBSERVED`.
- `ReadingReviewStatus`: `UNREVIEWED`, `ACCEPTED`, `REJECTED`.
- `ReadingTableBoundaryKind`: `RULED`, `UNRULED`, `MIXED`.
- `ReadingEquationRecognitionStatus`: `NOT_REQUESTED`, `DEFERRED`, `SUCCEEDED`, `FAILED`.
- `ReadingEquationSelectionDisposition`: `PRIMARY`, `AUXILIARY`, `REJECTED`.
- `ReadingTextTransformationKind`: `DEHYPHENATION`, `GLYPH_SUBSTITUTION`, `PAGE_ARTIFACT_REMOVAL`, `UNICODE_NORMALIZATION`, and `WHITESPACE_NORMALIZATION`.

`ReadingTextStreamEvidence` retains exact upstream and producer identities, optional OCR composition identity, automated state, accepted state, and review status with the content digest and byte count. Empty native streams remain valid exact evidence. `ReadingTextSelection` copies the selected producer and composition identities while retaining every alternative stream.

`ReadingSourceSpanEvidence` uses normalized `ReadingBoundingBox` values. Invalid producer geometry is represented by no box and a typed geometry-warning identity; source spans, source labels, and associations preserve declared source order.

Role-specific fields use role-specific semantic inventories or typed identity values; the generic identity inventory cannot substitute for grammar validation.

`ReadingEvidencePage` binds page location, streams, selection, and ordered blocks. `ReadingEvidenceDocument` binds source identity, complete page inventory, retained auxiliary evidence, managed references, exact producer lineage, and limitations. Its cross-component validation is owned by `document/validation.py`; it reconstructs producer inventory identities, requires every placed visual/equation block's exact producer in retained evidence, and enforces exact managed-reference closure. `ReadingEvidenceInventory` is recomputed observationally. `ReadingEvidenceReconciliation` compares it with `ExpectedReadingEvidenceInventory`; expected values cannot self-certify completion, and mismatch fields are retained in canonical lexical order.

## Identity

All external values and aggregate work are bounded and semantically validated before hashing. `ReadingEvidenceIdentity` pairs syntax-valid identity text with one closed `ReadingEvidenceIdentityKind`; `ReadingEvidenceIdentityDerivation` serializes each typed identity material once through the canonical one-way serializer and fingerprints those exact bytes with `SHA256Fingerprinter`. Prototype paths, IDs, JSON bytes, database names, and provider configuration do not participate.

## Source and persistence

`ReadingEvidenceSourceActionizer` returns only current canonical records. The normal provider is MongoDB, materialized from pure projection results and rebuildable authoritative inputs. Large payload bytes remain outside MongoDB as managed references.

MongoDB schema evolution is handled only by the explicit side-by-side versioned migration hierarchy. Core readers never decode old schemas.

## Adjacent reading-readiness observation

`projectkoios.ingestion.transcript.reading.readiness` consumes the current projection result without changing this schema. It declares full-document, page-window, or partial-excerpt document scope separately from note scope; observes native/OCR selection and existing mathematical limitations; and remains explicitly machine-unreviewed. It is not a persistence generation or compatibility layer.

## Exclusions

The package does not own model execution, retries, leases, checkpoints, concurrency, approvals, database migration orchestration, Search chunks, embeddings, ranking, rights, publication, or scientific acceptance.
