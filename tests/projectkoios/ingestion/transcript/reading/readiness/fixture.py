"""Sanitized synthetic fixtures for reading-readiness observations."""

from __future__ import annotations

from dataclasses import dataclass, replace

from projectkoios.ingestion.artifact.managed.inventory import (
    ManagedArtifactReferenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.document.definition import (  # noqa: E501
    ReadingEvidenceDocument,
)
from projectkoios.ingestion.transcript.reading.evidence.equation.disposition import (  # noqa: E501
    ReadingEquationSelectionDisposition,
)
from projectkoios.ingestion.transcript.reading.evidence.equation.gate import (
    ReadingEquationGate,
)
from projectkoios.ingestion.transcript.reading.evidence.equation.status import (
    ReadingEquationRecognitionStatus,
)
from projectkoios.ingestion.transcript.reading.evidence.identity.kind import (
    ReadingEvidenceIdentityKind,
)
from projectkoios.ingestion.transcript.reading.evidence.input.equation.evidence import (  # noqa: E501
    ReadingEquationProducerEvidence,
)
from projectkoios.ingestion.transcript.reading.evidence.input.equation.inventory import (  # noqa: E501
    ReadingEquationProducerEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.input.page.evidence import (  # noqa: E501
    ReadingPageTextProducerEvidence,
)
from projectkoios.ingestion.transcript.reading.evidence.input.page.inventory import (  # noqa: E501
    ReadingPageTextProducerEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.evidence import (  # noqa: E501
    ReadingStructuredItemProducerEvidence,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.inventory import (  # noqa: E501
    ReadingStructuredItemProducerEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.kind import (  # noqa: E501
    ReadingStructuredItemKind,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.source import (  # noqa: E501
    ReadingSourceBlockIdentityInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.input.text.evidence import (  # noqa: E501
    ReadingCleanTextProducerEvidence,
)
from projectkoios.ingestion.transcript.reading.evidence.input.text.inventory import (  # noqa: E501
    ReadingCleanTextProducerEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.inventory.definition import (  # noqa: E501
    ReadingEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.inventory.expected import (  # noqa: E501
    ExpectedReadingEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.lineage.definition import (  # noqa: E501
    ReadingEvidenceLineage,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.actionizer import (  # noqa: E501
    ReadingEvidenceProjectionActionizer,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.limitation import (  # noqa: E501
    derive_reading_evidence_limitations,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.page import (
    project_reading_evidence_pages,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.request import (  # noqa: E501
    ReadingEvidenceProjectionRequest,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.result import (  # noqa: E501
    ReadingEvidenceProjectionResult,
)
from projectkoios.ingestion.transcript.reading.evidence.status.review import (
    ReadingReviewStatus,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.evidence import (
    ReadingTextStreamEvidence,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.inventory import (  # noqa: E501
    ReadingTextStreamEvidenceInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.kind import (
    ReadingTextStreamKind,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.selection.basis import (  # noqa: E501
    ReadingTextSelectionBasis,
)
from projectkoios.ingestion.transcript.reading.evidence.stream.selection.definition import (  # noqa: E501
    ReadingTextSelection,
)

from tests.projectkoios.ingestion.transcript.reading.evidence.projection.fixture import (  # noqa: E501
    ReadingEvidenceProjectionFixture,
)


@dataclass(frozen=True, slots=True)
class ReadingReadinessFixture:
    """Own one complete synthetic canonical source result."""

    source_result: ReadingEvidenceProjectionResult

    @classmethod
    def build(
        cls,
        *,
        selected_kind: ReadingTextStreamKind = ReadingTextStreamKind.NATIVE,
        page_count: int = 1,
        omitted_equation_page_indexes: tuple[int, ...] = (),
    ) -> ReadingReadinessFixture:
        """Build exact native/OCR evidence without external document bytes."""
        if type(page_count) is not int or page_count < 1:
            raise ValueError("page_count must be positive")
        if any(
            type(value) is not int or not 0 <= value < page_count
            for value in omitted_equation_page_indexes
        ):
            raise ValueError("equation page index is outside the document")
        if tuple(sorted(set(omitted_equation_page_indexes))) != (
            omitted_equation_page_indexes
        ):
            raise ValueError("equation page indexes must be sorted and unique")
        base = ReadingEvidenceProjectionFixture.build()
        request = base.request
        foundation = base.foundation
        source_clean = next(iter(request.clean_text))
        document = replace(request.document, expected_page_count=page_count)
        page_text_values: list[ReadingPageTextProducerEvidence] = []
        structured_values: list[ReadingStructuredItemProducerEvidence] = []
        clean_values: list[ReadingCleanTextProducerEvidence] = []
        for page_index in range(page_count):
            page_location = foundation.page(page_index)
            native_text = (
                f"Dense synthetic page {page_index + 1} prose retains "
                "source evidence. "
            ) * 160
            native = ReadingTextStreamEvidence(
                kind=ReadingTextStreamKind.NATIVE,
                page_location=page_location,
                text=native_text,
                upstream_id=foundation.identity(
                    ReadingEvidenceIdentityKind.EXTRACTION_RESULT,
                    f"dense-native-{page_index}",
                ),
                producer_id=foundation.identity(
                    ReadingEvidenceIdentityKind.PRODUCER, "native"
                ),
                composition_id=None,
                automated=True,
                accepted=False,
                review_status=ReadingReviewStatus.UNREVIEWED,
            )
            stream_values = [native]
            if selected_kind is ReadingTextStreamKind.OCR:
                stream_values.append(
                    ReadingTextStreamEvidence(
                        kind=ReadingTextStreamKind.OCR,
                        page_location=page_location,
                        text=f"OCR synthetic page {page_index + 1} text.",
                        upstream_id=foundation.identity(
                            ReadingEvidenceIdentityKind.OCR_RESULT,
                            f"ocr-{page_index}",
                        ),
                        producer_id=foundation.identity(
                            ReadingEvidenceIdentityKind.PRODUCER, "ocr"
                        ),
                        composition_id=foundation.identity(
                            ReadingEvidenceIdentityKind.COMPOSITION,
                            f"ocr-{page_index}",
                        ),
                        automated=True,
                        accepted=False,
                        review_status=ReadingReviewStatus.UNREVIEWED,
                    )
                )
            streams = ReadingTextStreamEvidenceInventory(*stream_values)
            selected_stream = next(
                value for value in streams if value.kind is selected_kind
            )
            selection = ReadingTextSelection(
                streams=streams,
                selected_stream_id=selected_stream.stream_id,
                basis=(
                    ReadingTextSelectionBasis.NATIVE_EXACT
                    if selected_kind is ReadingTextStreamKind.NATIVE
                    else ReadingTextSelectionBasis.OCR_COMPOSITION_EXACT
                ),
            )
            page_text_values.append(
                ReadingPageTextProducerEvidence(
                    streams=streams,
                    selection=selection,
                    producer_id=foundation.identity(
                        ReadingEvidenceIdentityKind.PRODUCER, "page-text"
                    ),
                    producer_version="1",
                    review_status=ReadingReviewStatus.UNREVIEWED,
                )
            )
            source_block_id = foundation.identity(
                ReadingEvidenceIdentityKind.SOURCE_BLOCK,
                f"paragraph-{page_index}",
            )
            structured_values.append(
                ReadingStructuredItemProducerEvidence(
                    page_location=page_location,
                    order_index=0,
                    kind=ReadingStructuredItemKind.PARAGRAPH,
                    source_block_ids=ReadingSourceBlockIdentityInventory(
                        source_block_id
                    ),
                    source_object_id=None,
                    producer_id=foundation.identity(
                        ReadingEvidenceIdentityKind.PRODUCER, "structure"
                    ),
                    producer_version="1",
                )
            )
            clean_values.append(
                ReadingCleanTextProducerEvidence(
                    selected_stream_id=selection.selected_stream_id,
                    source_block_id=source_block_id,
                    page_location=page_location,
                    order_index=0,
                    raw_text=selected_stream.text,
                    clean_text=selected_stream.text,
                    transformations=source_clean.transformations,
                    source_spans=foundation.text_source_spans(
                        page=page_location
                    ),
                    warning_ids=source_clean.warning_ids,
                    producer_id=source_clean.producer_id,
                    producer_version=source_clean.producer_version,
                )
            )
        page_text = ReadingPageTextProducerEvidenceInventory(*page_text_values)
        structured_items = ReadingStructuredItemProducerEvidenceInventory(
            *structured_values
        )
        clean_text = ReadingCleanTextProducerEvidenceInventory(*clean_values)
        equation_values: list[ReadingEquationProducerEvidence] = []
        for page_index in omitted_equation_page_indexes:
            page_location = foundation.page(page_index)
            equation_object_id = foundation.identity(
                ReadingEvidenceIdentityKind.SOURCE_OBJECT,
                f"omitted-displayed-math-{page_index}",
            )
            equation_values.append(
                ReadingEquationProducerEvidence(
                    assembly_id=foundation.identity(
                        ReadingEvidenceIdentityKind.ASSEMBLY,
                        f"displayed-math-{page_index}",
                    ),
                    candidate_id=foundation.identity(
                        ReadingEvidenceIdentityKind.CANDIDATE,
                        f"displayed-math-{page_index}",
                    ),
                    lineage=foundation.producer_lineage(
                        source_object_id=equation_object_id,
                        page=page_location,
                        producer_token="equation",
                    ),
                    native_representation=(
                        f"integral on synthetic page {page_index + 1}"
                    ),
                    recognized_representation=None,
                    selection_disposition=(
                        ReadingEquationSelectionDisposition.PRIMARY
                    ),
                    recognition_status=(
                        ReadingEquationRecognitionStatus.NOT_REQUESTED
                    ),
                    gate=ReadingEquationGate(
                        review_status=ReadingReviewStatus.UNREVIEWED,
                        accepted=False,
                        review_required=True,
                        chunk_text_eligible=False,
                    ),
                )
            )
        equations = ReadingEquationProducerEvidenceInventory(
            *sorted(
                equation_values,
                key=lambda value: value.record_id.value,
            )
        )
        references = [document.source_artifact]
        for equation in equations:
            references.extend(equation.lineage.artifacts)
        managed = ManagedArtifactReferenceInventory(
            *sorted(
                {value.artifact_id: value for value in references}.values(),
                key=lambda value: value.artifact_id,
            )
        )
        provisional = ReadingEvidenceProjectionRequest(
            document=document,
            page_text=page_text,
            structured_items=structured_items,
            clean_text=clean_text,
            figures=request.figures,
            tables=request.tables,
            equations=equations,
            managed_artifacts=managed,
            expected_inventory=request.expected_inventory,
            configuration=request.configuration,
            limits=request.limits,
        )
        page_projection = project_reading_evidence_pages(request=provisional)
        limitations = derive_reading_evidence_limitations(
            request=provisional,
            page_projection=page_projection,
        )
        lineage = ReadingEvidenceLineage(
            source_artifact=provisional.document.source_artifact,
            extraction_result_id=provisional.document.extraction_result_id,
            document_producer_id=provisional.document.record_id,
            page_text_inventory_id=provisional.page_text_inventory_id,
            structured_item_inventory_id=(
                provisional.structured_item_inventory_id
            ),
            clean_text_inventory_id=provisional.clean_text_inventory_id,
            figure_inventory_id=provisional.figure_inventory_id,
            table_inventory_id=provisional.table_inventory_id,
            equation_inventory_id=provisional.equation_inventory_id,
            projection_configuration_id=(
                provisional.configuration.configuration_id
            ),
            managed_artifacts=managed,
        )
        canonical_document = ReadingEvidenceDocument(
            producer_evidence=provisional.document,
            pages=page_projection.pages,
            retained_figures=provisional.figures,
            retained_tables=provisional.tables,
            retained_equations=provisional.equations,
            managed_artifacts=managed,
            lineage=lineage,
            limitations=limitations,
        )
        observed = ReadingEvidenceInventory.observe(canonical_document)
        final_request = replace(
            provisional,
            expected_inventory=ExpectedReadingEvidenceInventory(
                measures=observed.measures
            ),
        )
        return cls(
            source_result=ReadingEvidenceProjectionActionizer().action(
                request=final_request
            )
        )
