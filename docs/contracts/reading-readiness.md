# Paper-reading readiness observation

## Lifecycle status and ownership

**Lifecycle status:** owner-internal implementation contract candidate.

This additive candidate is implemented and owned by
`projectkoios-ingestion`. It is not a registered cross-repository contract, an
accepted lifecycle boundary, a release declaration, or evidence of consumer
adoption. It must not be promoted into the Project Koios contract catalog
without a separate owner decision and governance review.

It provides a pure machine observation of the evidence available for a bounded
reading task. It does not add a registry, persistence schema, workflow engine,
or pipeline.

The action family is:

```text
ReadingReadinessObservationRequest
    -> ReadingReadinessObservationActionizer
    -> ReadingReadinessObservationResult
```

The source is one current `ReadingEvidenceProjectionResult`. Existing canonical
reading-evidence schemas are unchanged. The request and result classes retain
an internal `CONTRACT_VERSION = "1.0"` only to bind their implemented local
shape and deterministic identities. That value is not a cross-repository
contract version, release version, lifecycle acceptance, compatibility promise,
or consumer-adoption signal.

## Explicit scope

A request carries separate `document_scope` and `note_scope` values. Each scope
binds the source page count, exact zero-based physical page indexes, and one
closed kind:

- `full_document` includes every source page;
- `page_window` includes contiguous whole pages but not the complete document;
- `partial_excerpt` states that only excerpts on the named pages are in scope.

The note scope must be contained by the document scope. A partial-excerpt
document scope cannot support a whole-page or full-document note scope. The
contract binds scope intent; because it receives no note payload, it does not
verify that prose in a downstream note stays within that intent.

## Machine-observed evidence

The result reports, for the document scope:

- source and observed page counts;
- pages with native and OCR streams;
- pages selecting native text versus OCR text;
- exact selected-page-stream character and UTF-8 byte counts for the named
  pages (not excerpt-span lengths);
- accepted, unreviewed, and rejected page-text evidence counts;
- retained equation evidence count;
- equations affected by unresolved recognition or acceptance limitations;
- primary equation evidence omitted from canonical ordered blocks;
- the complete upstream managed-artifact count and page-scoped limitation
  count; and
- the existing typed `ReadingEvidenceLimitationInventory` filtered to evidence
  on the observed pages. For `partial_excerpt`, limitation filtering remains
  page-intersecting because this contract does not carry excerpt geometry.

The upstream source identity, source PDF artifact reference, complete managed
artifact inventory, native/OCR stream evidence, equation gates, and review
states remain authoritative. The observation does not copy source bytes or
invent replacement evidence.

## Completeness and review boundary

Text volume is an observation, not a completeness test. The result therefore
fixes `text_completeness_established` to `false`, including when selected native
text is dense.

The action is machine-only. Its `human_review_status` is the existing
`ReadingReviewStatus.UNREVIEWED`, and construction rejects an automated claim of
`ACCEPTED` or `REJECTED`. The result has no `ready` boolean and no acceptance
operation. A later human-owned review boundary may consume the observation, but
this contract does not implement or authorize that decision.

Unaccepted, unrecognized, or unplaced mathematical evidence remains explicit
through the existing reading-evidence limitation codes. Passing software tests
or observing full-document text does not establish mathematical, scientific,
or semantic completeness.

## Exclusions

The contract does not:

- infer missing equation candidates from text density;
- run OCR or equation recognition;
- repair omitted mathematical content;
- proofread native or OCR text;
- validate a downstream note payload;
- automate human readiness acceptance;
- establish scientific validity or publication suitability; or
- own retries, checkpoints, leases, orchestration, or persistence.
