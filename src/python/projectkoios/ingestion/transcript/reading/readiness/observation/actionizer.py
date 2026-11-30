"""Pure synchronous observation of operator-facing paper-reading scope."""

from __future__ import annotations

from projectkoios.base import DataObjectActionizer
from projectkoios.ingestion.transcript.reading.evidence.equation.disposition import (  # noqa: E501
    ReadingEquationSelectionDisposition,
)
from projectkoios.ingestion.transcript.reading.evidence.identity.definition import (  # noqa: E501
    ReadingEvidenceIdentity,
)
from projectkoios.ingestion.transcript.reading.evidence.limitation.affected import (  # noqa: E501
    ReadingAffectedEvidenceIdentityInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.limitation.code import (
    ReadingEvidenceLimitationCode,
)
from projectkoios.ingestion.transcript.reading.evidence.limitation.definition import (  # noqa: E501
    ReadingEvidenceLimitation,
)
from projectkoios.ingestion.transcript.reading.evidence.limitation.inventory import (  # noqa: E501
    ReadingEvidenceLimitationInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.status.review import (
    ReadingReviewStatus,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.kind import (
    ReadingTextStreamKind,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.measures import (  # noqa: E501
    ReadingReadinessObservationMeasures,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.request import (  # noqa: E501
    ReadingReadinessObservationRequest,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.result import (  # noqa: E501
    ReadingReadinessObservationResult,
)


class ReadingReadinessObservationActionizer(
    DataObjectActionizer[
        ReadingReadinessObservationRequest,
        ReadingReadinessObservationResult,
    ]
):
    """Observe bounded evidence without accepting reading readiness."""

    __slots__ = ()

    def action(
        self,
        *,
        request: ReadingReadinessObservationRequest,
    ) -> ReadingReadinessObservationResult:
        """Return one deterministic machine observation without I/O."""
        if type(request) is not ReadingReadinessObservationRequest:
            raise TypeError(
                "request must be ReadingReadinessObservationRequest"
            )
        source = request.source_result
        selected_page_indexes = set(request.document_scope.pages)
        selected_pages = tuple(
            page
            for page in source.document.pages
            if page.page_location.physical_page_index in selected_page_indexes
        )
        native_stream_page_count = 0
        ocr_stream_page_count = 0
        selected_native_page_count = 0
        selected_ocr_page_count = 0
        selected_page_text_character_count = 0
        selected_page_text_utf8_byte_count = 0
        accepted_page_text_count = 0
        unreviewed_page_text_count = 0
        rejected_page_text_count = 0
        for page in selected_pages:
            streams = tuple(page.page_text.streams)
            native_stream_page_count += any(
                stream.kind is ReadingTextStreamKind.NATIVE
                for stream in streams
            )
            ocr_stream_page_count += any(
                stream.kind is ReadingTextStreamKind.OCR for stream in streams
            )
            selected = page.page_text.streams.require(
                page.page_text.selection.selected_stream_id
            )
            if selected.kind is ReadingTextStreamKind.NATIVE:
                selected_native_page_count += 1
            else:
                selected_ocr_page_count += 1
            selected_page_text_character_count += len(selected.text)
            selected_page_text_utf8_byte_count += selected.utf8_byte_length
            if page.page_text.review_status is ReadingReviewStatus.ACCEPTED:
                accepted_page_text_count += 1
            elif page.page_text.review_status is ReadingReviewStatus.UNREVIEWED:
                unreviewed_page_text_count += 1
            else:
                rejected_page_text_count += 1

        scoped_ids: set[ReadingEvidenceIdentity] = set()
        for value in source.request.clean_text:
            if value.page_location.physical_page_index in selected_page_indexes:
                scoped_ids.update(value.warning_ids)
                scoped_ids.update(
                    span.geometry_warning_id
                    for span in value.source_spans
                    if span.geometry_warning_id is not None
                )
        scoped_equations = tuple(
            value
            for value in source.document.retained_equations
            if value.lineage.page_location.physical_page_index
            in selected_page_indexes
        )
        producer_values = (
            *source.document.retained_figures,
            *source.document.retained_tables,
            *scoped_equations,
        )
        for value in producer_values:
            if (
                value.lineage.page_location.physical_page_index
                not in selected_page_indexes
            ):
                continue
            scoped_ids.add(value.record_id)
            scoped_ids.update(value.lineage.warning_ids)
            scoped_ids.update(
                span.geometry_warning_id
                for span in value.lineage.source_spans
                if span.geometry_warning_id is not None
            )

        scoped_limitations: list[ReadingEvidenceLimitation] = []
        for limitation in source.limitations:
            affected = tuple(
                value
                for value in limitation.affected_ids
                if value in scoped_ids
            )
            if affected:
                scoped_limitations.append(
                    ReadingEvidenceLimitation(
                        code=limitation.code,
                        affected_ids=(
                            ReadingAffectedEvidenceIdentityInventory(*affected)
                        ),
                    )
                )
        limitations = ReadingEvidenceLimitationInventory(
            *sorted(
                scoped_limitations,
                key=lambda value: value.limitation_id.value,
            )
        )
        equation_ids = {value.record_id for value in scoped_equations}
        primary_equation_ids = {
            value.record_id
            for value in scoped_equations
            if value.selection_disposition
            is ReadingEquationSelectionDisposition.PRIMARY
        }
        unresolved_equation_ids: set[ReadingEvidenceIdentity] = set()
        omitted_equation_ids: set[ReadingEvidenceIdentity] = set()
        for limitation in limitations:
            affected_equations = equation_ids.intersection(
                limitation.affected_ids
            )
            if limitation.code in {
                ReadingEvidenceLimitationCode.UNACCEPTED_EQUATION_EVIDENCE,
                ReadingEvidenceLimitationCode.MISSING_OPTIONAL_RECOGNITION,
            }:
                unresolved_equation_ids.update(affected_equations)
            elif (
                limitation.code
                is ReadingEvidenceLimitationCode.UNPLACED_PRODUCER_EVIDENCE
            ):
                omitted_equation_ids.update(
                    primary_equation_ids.intersection(affected_equations)
                )
        measures = ReadingReadinessObservationMeasures(
            source_page_count=len(source.document.pages),
            observed_page_count=len(selected_pages),
            native_stream_page_count=native_stream_page_count,
            ocr_stream_page_count=ocr_stream_page_count,
            selected_native_page_count=selected_native_page_count,
            selected_ocr_page_count=selected_ocr_page_count,
            selected_page_text_character_count=(
                selected_page_text_character_count
            ),
            selected_page_text_utf8_byte_count=(
                selected_page_text_utf8_byte_count
            ),
            accepted_page_text_count=accepted_page_text_count,
            unreviewed_page_text_count=unreviewed_page_text_count,
            rejected_page_text_count=rejected_page_text_count,
            equation_evidence_count=len(scoped_equations),
            unresolved_equation_count=len(unresolved_equation_ids),
            omitted_equation_count=len(omitted_equation_ids),
            managed_artifact_count=len(source.document.managed_artifacts),
            limitation_count=len(limitations),
        )
        return ReadingReadinessObservationResult(
            request=request,
            measures=measures,
            limitations=limitations,
        )
