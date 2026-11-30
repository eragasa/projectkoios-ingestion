# Reading-readiness implementation

## Architecture choice

The owner-internal candidate is a pure request/actionizer/result operation
adjacent to canonical reading evidence. It consumes one
`ReadingEvidenceProjectionResult` and does no I/O. It is not a registered or
accepted cross-repository contract. It does not alter `ReadingEvidenceDocument`,
storage codecs, page projection, CleanTranscript, OCR, or
equation-recognition contracts.

`ReadingScope` owns scope semantics. `ReadingScopePageInventory` owns sorted,
unique, bounded physical-page indexes. `ReadingReadinessObservationActionizer`
selects the declared document pages, observes exact native/OCR streams and page
text selection, filters existing typed limitations to page-scoped evidence, and
counts unresolved equations plus unplaced primary equation evidence from those
limitations.

`ReadingReadinessObservationResult` re-exposes the exact upstream source and
managed-artifact inventory. Its machine-only invariants fix human review to
`UNREVIEWED` and text completeness to `false`. There is intentionally no
readiness acceptance action.

## Defining leaves

| Semantic owner | Defining leaf |
|---|---|
| scope kind | `scope/kind.py::ReadingScopeKind` |
| physical page inventory | `scope/page/inventory.py::ReadingScopePageInventory` |
| document/note scope | `scope/definition.py::ReadingScope` |
| observation request | `observation/request.py::ReadingReadinessObservationRequest` |
| operator-facing measures | `observation/measures.py::ReadingReadinessObservationMeasures` |
| pure observation action | `observation/actionizer.py::ReadingReadinessObservationActionizer` |
| machine-only result | `observation/result.py::ReadingReadinessObservationResult` |

## Boundary

Full-document, page-window, and partial-excerpt scope describe evidence
coverage, not correctness. Selected-text character counts never certify
completeness. Existing native/OCR provenance, equation gates, limitations, and
review states remain authoritative. Workflow retains orchestration and protected
human decisions.
