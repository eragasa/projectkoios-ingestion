from dataclasses import replace

import pytest
from projectkoios.ingestion.transcript.reading.evidence.limitation.code import (
    ReadingEvidenceLimitationCode,
)
from projectkoios.ingestion.transcript.reading.evidence.status.review import (
    ReadingReviewStatus,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.kind import (
    ReadingTextStreamKind,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.actionizer import (  # noqa: E501
    ReadingReadinessObservationActionizer,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.request import (  # noqa: E501
    ReadingReadinessObservationRequest,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.definition import (  # noqa: E501
    ReadingScope,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.kind import (
    ReadingScopeKind,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.page.inventory import (  # noqa: E501
    ReadingScopePageInventory,
)

from .fixture import ReadingReadinessFixture


def test__reading_scope__distinguishes_document_window_and_excerpt() -> None:
    full = ReadingScope(
        kind=ReadingScopeKind.FULL_DOCUMENT,
        source_page_count=4,
        pages=ReadingScopePageInventory(0, 1, 2, 3),
    )
    window = ReadingScope(
        kind=ReadingScopeKind.PAGE_WINDOW,
        source_page_count=4,
        pages=ReadingScopePageInventory(1, 2),
    )
    excerpt = ReadingScope(
        kind=ReadingScopeKind.PARTIAL_EXCERPT,
        source_page_count=4,
        pages=ReadingScopePageInventory(2),
    )

    assert full.contains(window)
    assert window.contains(excerpt)
    assert not excerpt.contains(window)
    with pytest.raises(ReadingReadinessError, match="contiguous"):
        ReadingScope(
            kind=ReadingScopeKind.PAGE_WINDOW,
            source_page_count=4,
            pages=ReadingScopePageInventory(0, 2),
        )


def test__observation__does_not_treat_dense_native_text_as_complete() -> None:
    fixture = ReadingReadinessFixture.build(omitted_equation_page_indexes=(0,))
    full_scope = ReadingScope(
        kind=ReadingScopeKind.FULL_DOCUMENT,
        source_page_count=1,
        pages=ReadingScopePageInventory(0),
    )
    note_scope = ReadingScope(
        kind=ReadingScopeKind.PARTIAL_EXCERPT,
        source_page_count=1,
        pages=ReadingScopePageInventory(0),
    )
    request = ReadingReadinessObservationRequest(
        source_result=fixture.source_result,
        document_scope=full_scope,
        note_scope=note_scope,
    )

    first = ReadingReadinessObservationActionizer().action(request=request)
    second = ReadingReadinessObservationActionizer().action(request=request)

    assert first == second
    assert first.request.document_scope.kind is ReadingScopeKind.FULL_DOCUMENT
    assert first.request.note_scope.kind is ReadingScopeKind.PARTIAL_EXCERPT
    assert first.measures.selected_page_text_character_count > 5_000
    assert first.measures.native_stream_page_count == 1
    assert first.measures.selected_native_page_count == 1
    assert first.measures.selected_ocr_page_count == 0
    assert first.text_completeness_established is False
    assert first.human_review_status is ReadingReviewStatus.UNREVIEWED
    assert first.measures.equation_evidence_count == 1
    assert first.measures.unresolved_equation_count == 1
    assert first.measures.omitted_equation_count == 1
    assert {limitation.code for limitation in first.limitations} == {
        ReadingEvidenceLimitationCode.UNACCEPTED_EQUATION_EVIDENCE,
        ReadingEvidenceLimitationCode.MISSING_OPTIONAL_RECOGNITION,
        ReadingEvidenceLimitationCode.UNPLACED_PRODUCER_EVIDENCE,
    }
    assert first.source_artifact in tuple(first.managed_artifacts)


def test__observation__separates_available_native_and_selected_ocr() -> None:
    fixture = ReadingReadinessFixture.build(
        selected_kind=ReadingTextStreamKind.OCR
    )
    full_scope = ReadingScope(
        kind=ReadingScopeKind.FULL_DOCUMENT,
        source_page_count=1,
        pages=ReadingScopePageInventory(0),
    )
    result = ReadingReadinessObservationActionizer().action(
        request=ReadingReadinessObservationRequest(
            source_result=fixture.source_result,
            document_scope=full_scope,
            note_scope=full_scope,
        )
    )

    assert result.measures.native_stream_page_count == 1
    assert result.measures.ocr_stream_page_count == 1
    assert result.measures.selected_native_page_count == 0
    assert result.measures.selected_ocr_page_count == 1


def test__page_window__excludes_out_of_scope_equation_limitations() -> None:
    fixture = ReadingReadinessFixture.build(
        page_count=3,
        omitted_equation_page_indexes=(0, 1, 2),
    )
    document_scope = ReadingScope(
        kind=ReadingScopeKind.PAGE_WINDOW,
        source_page_count=3,
        pages=ReadingScopePageInventory(1, 2),
    )
    note_scope = ReadingScope(
        kind=ReadingScopeKind.PARTIAL_EXCERPT,
        source_page_count=3,
        pages=ReadingScopePageInventory(2),
    )

    result = ReadingReadinessObservationActionizer().action(
        request=ReadingReadinessObservationRequest(
            source_result=fixture.source_result,
            document_scope=document_scope,
            note_scope=note_scope,
        )
    )

    equations_by_page = {
        value.lineage.page_location.physical_page_index: value.record_id
        for value in fixture.source_result.document.retained_equations
    }
    in_scope_equation_ids = {equations_by_page[1], equations_by_page[2]}
    affected_ids = {
        affected
        for limitation in result.limitations
        for affected in limitation.affected_ids
    }
    expected_character_count = sum(
        len(
            page.page_text.streams.require(
                page.page_text.selection.selected_stream_id
            ).text
        )
        for page in fixture.source_result.document.pages
        if page.page_location.physical_page_index in {1, 2}
    )

    assert result.measures.source_page_count == 3
    assert result.measures.observed_page_count == 2
    assert result.measures.native_stream_page_count == 2
    assert result.measures.selected_native_page_count == 2
    assert result.measures.selected_page_text_character_count == (
        expected_character_count
    )
    assert result.measures.equation_evidence_count == 2
    assert result.measures.unresolved_equation_count == 2
    assert result.measures.omitted_equation_count == 2
    assert affected_ids == in_scope_equation_ids
    assert equations_by_page[0] not in affected_ids
    assert all(
        set(limitation.affected_ids) == in_scope_equation_ids
        for limitation in result.limitations
    )


def test__request__rejects_note_scope_outside_document_scope() -> None:
    fixture = ReadingReadinessFixture.build(page_count=3)
    document_scope = ReadingScope(
        kind=ReadingScopeKind.PAGE_WINDOW,
        source_page_count=3,
        pages=ReadingScopePageInventory(0, 1),
    )
    note_scope = ReadingScope(
        kind=ReadingScopeKind.PAGE_WINDOW,
        source_page_count=3,
        pages=ReadingScopePageInventory(1, 2),
    )

    with pytest.raises(ReadingReadinessError, match="not contained"):
        ReadingReadinessObservationRequest(
            source_result=fixture.source_result,
            document_scope=document_scope,
            note_scope=note_scope,
        )


def test__machine_observation__cannot_claim_human_review_or_completeness() -> (
    None
):
    fixture = ReadingReadinessFixture.build()
    full_scope = ReadingScope(
        kind=ReadingScopeKind.FULL_DOCUMENT,
        source_page_count=1,
        pages=ReadingScopePageInventory(0),
    )
    result = ReadingReadinessObservationActionizer().action(
        request=ReadingReadinessObservationRequest(
            source_result=fixture.source_result,
            document_scope=full_scope,
            note_scope=full_scope,
        )
    )

    with pytest.raises(ReadingReadinessError, match="human-reviewed"):
        replace(result, human_review_status=ReadingReviewStatus.ACCEPTED)
    with pytest.raises(ReadingReadinessError, match="completeness"):
        replace(result, text_completeness_established=True)
