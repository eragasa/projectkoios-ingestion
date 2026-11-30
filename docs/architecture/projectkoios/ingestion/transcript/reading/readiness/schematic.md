# `projectkoios.ingestion.transcript.reading.readiness` schematic

```text
ReadingEvidenceProjectionResult
 + exact source/artifact inventory
 + native/OCR streams and selection
 + equation gates
 + typed limitations
             |
ReadingScope(document)
ReadingScope(note)
             |
             v
ReadingReadinessObservationRequest
             |
             v
ReadingReadinessObservationActionizer (pure)
 scope pages
 observe text-source selection
 filter existing limitations
 count unresolved/unplaced equations
             |
             v
ReadingReadinessObservationResult
 + human_review_status = UNREVIEWED
 + text_completeness_established = false
 + no readiness acceptance
```
