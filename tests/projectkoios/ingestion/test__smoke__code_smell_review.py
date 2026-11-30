from __future__ import annotations

import ast
import inspect
from collections.abc import Iterator
from dataclasses import dataclass, is_dataclass
from importlib import import_module
from importlib.util import resolve_name
from pathlib import Path
from typing import get_type_hints

import pytest
from projectkoios.base import (
    DataObjectActionizer,
    DataObjectActionRequest,
    DataObjectActionResult,
    DataObjectModel,
)
from projectkoios.ingestion.articles.structure.actionizer import (
    DeterministicArticleStructureActionizer,
)
from projectkoios.ingestion.articles.structure.request import (
    ArticleStructureRequest,
)
from projectkoios.ingestion.base.actionizer.configurable import (
    ConfigurableDataObjectActionizer,
)
from projectkoios.ingestion.base.actionizer.request import (
    ConfigurableDataObjectActionRequest,
)
from projectkoios.ingestion.base.actionizer.result import (
    AbstractDataObjectActionResult,
)
from projectkoios.ingestion.base.immutable import AbstractImmutableDataObject
from projectkoios.ingestion.integrations.coco.layout.actionizer import (
    CocoLayoutRegionProposalActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.admission.actionizer import (  # noqa: E501
    CocoLayoutRegionAdmissionActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.admission.request import (  # noqa: E501
    CocoLayoutRegionAdmissionRequest,
)
from projectkoios.ingestion.integrations.coco.layout.admission.result import (  # noqa: E501
    CocoLayoutRegionAdmissionResult,
)
from projectkoios.ingestion.integrations.coco.layout.detector.actionizer import (  # noqa: E501
    CocoLayoutDetectorObservationActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.detector.gate.actionizer import (  # noqa: E501
    CocoLayoutDetectorGateActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.detector.gate.request import (  # noqa: E501
    CocoLayoutDetectorGateRequest,
)
from projectkoios.ingestion.integrations.coco.layout.detector.gate.result import (  # noqa: E501
    CocoLayoutDetectorGateResult,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.actionizer import (  # noqa: E501
    CocoLayoutDetectorInvocationActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.parsing.actionizer import (  # noqa: E501
    CocoLayoutDetectorOutputParser,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.parsing.request import (  # noqa: E501
    CocoLayoutDetectorOutputParsingRequest,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.parsing.result import (  # noqa: E501
    CocoLayoutDetectorOutputParsingResult,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.request import (  # noqa: E501
    CocoLayoutDetectorInvocationRequest,
)
from projectkoios.ingestion.integrations.coco.layout.detector.invocation.result import (  # noqa: E501
    CocoLayoutDetectorInvocationResult,
)
from projectkoios.ingestion.integrations.coco.layout.detector.request import (  # noqa: E501
    CocoLayoutDetectorRequest,
)
from projectkoios.ingestion.integrations.coco.layout.detector.result import (  # noqa: E501
    CocoLayoutDetectorResult,
)
from projectkoios.ingestion.integrations.coco.layout.equation.actionizer import (  # noqa: E501
    CocoLayoutEquationProjectionActionizer,
)
from projectkoios.ingestion.integrations.coco.layout.equation.request import (  # noqa: E501
    CocoLayoutEquationProjectionRequest,
)
from projectkoios.ingestion.integrations.coco.layout.equation.result import (  # noqa: E501
    CocoLayoutEquationProjectionResult,
)
from projectkoios.ingestion.integrations.coco.layout.request import (
    CocoLayoutProposalRequest,
)
from projectkoios.ingestion.integrations.coco.layout.result import (
    CocoLayoutProposalResult,
)
from projectkoios.ingestion.integrations.layout_parser.actionizer import (
    LayoutParserRegionProposalActionizer,
)
from projectkoios.ingestion.integrations.layout_parser.request import (
    LayoutParserProposalRequest,
)
from projectkoios.ingestion.integrations.layout_parser.result import (
    LayoutParserProposalResult,
)
from projectkoios.ingestion.layout.annotation.model.parsing.actionizer import (
    LayoutModelResponseParser,
)
from projectkoios.ingestion.layout.annotation.model.parsing.request import (
    LayoutModelResponseParsingRequest,
)
from projectkoios.ingestion.layout.annotation.model.parsing.result import (
    LayoutModelResponseParsingResult,
)
from projectkoios.ingestion.layout.annotation.model.resolution.actionizer import (  # noqa: E501
    LayoutModelAnnotationResolutionActionizer,
)
from projectkoios.ingestion.layout.annotation.model.resolution.request import (
    LayoutModelAnnotationResolutionRequest,
)
from projectkoios.ingestion.layout.annotation.model.resolution.result import (
    LayoutModelAnnotationResolutionResult,
)
from projectkoios.ingestion.layout.reading.evaluation.actionizer import (
    LayoutReadingOrderEvaluationActionizer,
)
from projectkoios.ingestion.layout.reading.evaluation.request import (
    LayoutReadingOrderEvaluationRequest,
)
from projectkoios.ingestion.layout.reading.evaluation.result import (
    LayoutReadingOrderEvaluationResult,
)
from projectkoios.ingestion.layout.review.actionizer import (
    DeterministicLayoutReviewActionizer,
)
from projectkoios.ingestion.layout.review.request import LayoutReviewRequest
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.page.projection.actionizer import (
    PageProjectionActionizer,
)
from projectkoios.ingestion.page.projection.enrichment.actionizer import (
    PageProjectionEvidenceEnrichmentActionizer,
)
from projectkoios.ingestion.page.projection.enrichment.request import (
    PageProjectionEvidenceEnrichmentRequest,
)
from projectkoios.ingestion.page.projection.enrichment.result import (
    PageProjectionEvidenceEnrichmentResult,
)
from projectkoios.ingestion.page.projection.publication.actionizer import (
    PageProjectionPublicationActionizer,
)
from projectkoios.ingestion.page.projection.publication.read.actionizer import (
    PageProjectionPublicationReadActionizer,
)
from projectkoios.ingestion.page.projection.publication.read.request import (
    PageProjectionPublicationReadRequest,
)
from projectkoios.ingestion.page.projection.publication.read.result import (
    PageProjectionPublicationReadResult,
)
from projectkoios.ingestion.page.projection.publication.request import (
    PageProjectionPublicationRequest,
)
from projectkoios.ingestion.page.projection.publication.result import (
    PageProjectionPublicationResult,
)
from projectkoios.ingestion.page.projection.request import PageProjectionRequest
from projectkoios.ingestion.page.projection.result import PageProjectionResult
from projectkoios.ingestion.reference.claim.candidate import (
    ReferenceClaimCandidate,
)
from projectkoios.ingestion.reference.claim.projection.actionizer import (
    ReferenceClaimCandidateProjectionActionizer,
)
from projectkoios.ingestion.reference.claim.projection.request import (
    ReferenceClaimCandidateProjectionRequest,
)
from projectkoios.ingestion.reference.evidence.projection.actionizer import (
    ReferenceEvidenceProjectionActionizer,
)
from projectkoios.ingestion.reference.evidence.projection.request import (
    ReferenceEvidenceProjectionRequest,
)
from projectkoios.ingestion.reference.evidence.record import (
    ReferenceEvidenceRecord,
)
from projectkoios.ingestion.reference.evidence.verification.actionizer import (
    ReferenceEvidenceVerificationActionizer,
)
from projectkoios.ingestion.reference.evidence.verification.request import (
    ReferenceEvidenceVerificationRequest,
)
from projectkoios.ingestion.reference.evidence.verification.result import (
    ReferenceEvidenceVerificationResult,
)
from projectkoios.ingestion.reference.page.location.locator import (
    ReferencePageLocator,
)
from projectkoios.ingestion.reference.page.location.matching.actionizer import (
    ReferencePageLocationActionizer,
)
from projectkoios.ingestion.reference.page.location.matching.request import (
    ReferencePageLocationRequest,
)
from projectkoios.ingestion.reference.page.location.projection.actionizer import (  # noqa: E501
    ReferencePageLocatorProjectionActionizer,
)
from projectkoios.ingestion.reference.page.location.projection.request import (
    ReferencePageLocatorProjectionRequest,
)
from projectkoios.ingestion.reference.page.location.result import (
    ReferencePageLocatorResult,
)
from projectkoios.ingestion.structure import StructureAnalysis
from projectkoios.ingestion.transcript.reading.evidence.input.structure.production.actionizer import (  # noqa: E501
    ReadingStructuredItemProducerActionizer,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.production.request import (  # noqa: E501
    ReadingStructuredItemProductionRequest,
)
from projectkoios.ingestion.transcript.reading.evidence.input.structure.production.result import (  # noqa: E501
    ReadingStructuredItemProductionResult,
)
from projectkoios.ingestion.transcript.reading.evidence.input.text.production.actionizer import (  # noqa: E501
    ReadingCleanTextProducerActionizer,
)
from projectkoios.ingestion.transcript.reading.evidence.input.text.production.request import (  # noqa: E501
    ReadingCleanTextProductionRequest,
)
from projectkoios.ingestion.transcript.reading.evidence.input.text.production.result import (  # noqa: E501
    ReadingCleanTextProductionResult,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.actionizer import (  # noqa: E501
    ReadingEvidenceProjectionActionizer,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.request import (  # noqa: E501
    ReadingEvidenceProjectionRequest,
)
from projectkoios.ingestion.transcript.reading.evidence.projection.result import (  # noqa: E501
    ReadingEvidenceProjectionResult,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.actionizer import (  # noqa: E501
    ReadingReadinessObservationActionizer,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.request import (  # noqa: E501
    ReadingReadinessObservationRequest,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.result import (  # noqa: E501
    ReadingReadinessObservationResult,
)

pytestmark = pytest.mark.smoke


def _repository_root() -> Path:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "pyproject.toml").is_file() and (
            candidate / "src/python/projectkoios/ingestion"
        ).is_dir():
            return candidate
    raise RuntimeError("repository root is not discoverable")


_SOURCE_ROOT = _repository_root() / "src/python/projectkoios/ingestion"
_MIGRATED_SCOPES = (
    _SOURCE_ROOT / "page/projection",
    _SOURCE_ROOT / "articles",
    _SOURCE_ROOT / "base",
    _SOURCE_ROOT / "storage",
    _SOURCE_ROOT / "integrations/mongodb",
    _SOURCE_ROOT / "integrations/sqlite",
    _SOURCE_ROOT / "integrations/coco",
    _SOURCE_ROOT / "integrations/docling",
    _SOURCE_ROOT / "integrations/layout_parser",
    _SOURCE_ROOT / "layout/annotation",
    _SOURCE_ROOT / "layout/limits",
    _SOURCE_ROOT / "layout/proposal",
    _SOURCE_ROOT / "layout/reading",
    _SOURCE_ROOT / "layout/render",
    _SOURCE_ROOT / "layout/review",
    _SOURCE_ROOT / "layout/validation",
    _SOURCE_ROOT / "documents/structure",
    _SOURCE_ROOT / "figures/relevance",
    _SOURCE_ROOT / "ocr",
    _SOURCE_ROOT / "reconciliation",
    _SOURCE_ROOT / "reference/claim",
    _SOURCE_ROOT / "reference/evidence",
    _SOURCE_ROOT / "reference/page/location",
    _SOURCE_ROOT / "tables/structure",
    _SOURCE_ROOT / "textbooks",
    _SOURCE_ROOT / "transcript/reading/evidence",
    _SOURCE_ROOT / "transcript/reading/readiness",
    _SOURCE_ROOT / "transcription",
)
_NO_PRIVATE_MEMBER_FUNCTION_SCOPES = (
    _SOURCE_ROOT / "page/projection",
    _SOURCE_ROOT / "articles/structure",
    _SOURCE_ROOT / "figures/relevance",
    _SOURCE_ROOT / "integrations/coco",
    _SOURCE_ROOT / "integrations/docling",
    _SOURCE_ROOT / "integrations/layout_parser",
    _SOURCE_ROOT / "layout/annotation",
    _SOURCE_ROOT / "layout/limits",
    _SOURCE_ROOT / "layout/proposal",
    _SOURCE_ROOT / "layout/reading",
    _SOURCE_ROOT / "layout/render",
    _SOURCE_ROOT / "layout/review",
    _SOURCE_ROOT / "layout/validation",
    _SOURCE_ROOT / "reference/claim",
    _SOURCE_ROOT / "reference/evidence",
    _SOURCE_ROOT / "reference/page/location",
    _SOURCE_ROOT / "transcript/reading/evidence",
    _SOURCE_ROOT / "transcript/reading/readiness",
    _SOURCE_ROOT / "transcription",
)
_NO_STATIC_UTILITY_METHOD_SCOPES = (
    _SOURCE_ROOT / "reference/claim",
    _SOURCE_ROOT / "reference/page/location",
    _SOURCE_ROOT / "reference/evidence/validation.py",
    _SOURCE_ROOT / "reference/evidence/json/value.py",
)
_STATIC_UTILITY_METHOD_OWNER_SCOPES = (_SOURCE_ROOT / "sha256",)
_NO_PUBLIC_RAW_TUPLE_FIELD_SCOPES = (
    _SOURCE_ROOT / "page/projection",
    _SOURCE_ROOT / "integrations/mongodb/transcript/reading/evidence",
    _SOURCE_ROOT / "storage/transcript/reading/evidence",
    _SOURCE_ROOT / "reference/claim",
    _SOURCE_ROOT / "reference/evidence",
    _SOURCE_ROOT / "reference/page/location",
    _SOURCE_ROOT / "transcript/reading/evidence",
    _SOURCE_ROOT / "transcript/reading/readiness",
)
_NO_CROSS_MODULE_PRIVATE_IMPORT_SCOPES = (
    _SOURCE_ROOT / "page/projection",
    _SOURCE_ROOT / "integrations/coco",
    _SOURCE_ROOT / "integrations/docling",
    _SOURCE_ROOT / "integrations/layout_parser",
    _SOURCE_ROOT / "integrations/mongodb/transcript/reading/evidence",
    _SOURCE_ROOT / "storage/transcript/reading/evidence",
    _SOURCE_ROOT / "layout/annotation",
    _SOURCE_ROOT / "layout/limits",
    _SOURCE_ROOT / "layout/proposal",
    _SOURCE_ROOT / "layout/reading",
    _SOURCE_ROOT / "layout/render",
    _SOURCE_ROOT / "layout/review",
    _SOURCE_ROOT / "layout/validation",
    _SOURCE_ROOT / "reference/claim",
    _SOURCE_ROOT / "reference/evidence",
    _SOURCE_ROOT / "reference/page/location",
    _SOURCE_ROOT / "transcript/reading/evidence",
    _SOURCE_ROOT / "transcript/reading/readiness",
    _SOURCE_ROOT / "transcription",
)
_EXTERNAL_STATIC_UTILITY_METHODS: frozenset[tuple[str, str, str]] = frozenset()
_EXTERNAL_MODULE_FUNCTIONS = frozenset(
    {
        (
            "projectkoios.ingestion.equations.publication.inventory",
            "require_equation_publication_inventory",
        ),
        (
            "projectkoios.ingestion.equations.recognition.checkpoint.policy",
            "defer_equation_recognition",
        ),
        (
            "projectkoios.ingestion.integrations.ollama.multimodal.base",
            "build_ollama_multimodal_cache_key",
        ),
    }
)


@dataclass(frozen=True, slots=True)
class _ActionizedOperation:
    name: str
    request_type: type[object]
    request_base: type[object]
    actionizer_type: type[object]
    actionizer_base: type[object]
    result_type: type[object]
    result_base: type[object]
    configuration_field: str | None = None
    stateless_actionizer: bool = False


_ACTIONIZED_OPERATIONS = (
    _ActionizedOperation(
        name="article_structure",
        request_type=ArticleStructureRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=DeterministicArticleStructureActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=StructureAnalysis,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_detector_invocation",
        request_type=CocoLayoutDetectorInvocationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=CocoLayoutDetectorInvocationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=CocoLayoutDetectorInvocationResult,
        result_base=AbstractDataObjectActionResult,
    ),
    _ActionizedOperation(
        name="coco_layout_detector_output_parsing",
        request_type=CocoLayoutDetectorOutputParsingRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=CocoLayoutDetectorOutputParser,
        actionizer_base=DataObjectActionizer,
        result_type=CocoLayoutDetectorOutputParsingResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_detector_observation",
        request_type=CocoLayoutDetectorRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=CocoLayoutDetectorObservationActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=CocoLayoutDetectorResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_detector_gate",
        request_type=CocoLayoutDetectorGateRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=CocoLayoutDetectorGateActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=CocoLayoutDetectorGateResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_region_admission",
        request_type=CocoLayoutRegionAdmissionRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=CocoLayoutRegionAdmissionActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=CocoLayoutRegionAdmissionResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_equation_projection",
        request_type=CocoLayoutEquationProjectionRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=CocoLayoutEquationProjectionActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=CocoLayoutEquationProjectionResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="coco_layout_region_proposal",
        request_type=CocoLayoutProposalRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=CocoLayoutRegionProposalActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=CocoLayoutProposalResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="layout_parser_region_proposal",
        request_type=LayoutParserProposalRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=LayoutParserRegionProposalActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=LayoutParserProposalResult,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="layout_review",
        request_type=LayoutReviewRequest,
        request_base=ConfigurableDataObjectActionRequest,
        actionizer_type=DeterministicLayoutReviewActionizer,
        actionizer_base=ConfigurableDataObjectActionizer,
        result_type=LayoutReviewCase,
        result_base=AbstractDataObjectActionResult,
        configuration_field="configuration",
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="layout_model_response_parsing",
        request_type=LayoutModelResponseParsingRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=LayoutModelResponseParser,
        actionizer_base=DataObjectActionizer,
        result_type=LayoutModelResponseParsingResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="layout_model_annotation_resolution",
        request_type=LayoutModelAnnotationResolutionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=LayoutModelAnnotationResolutionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=LayoutModelAnnotationResolutionResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="layout_reading_order_evaluation",
        request_type=LayoutReadingOrderEvaluationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=LayoutReadingOrderEvaluationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=LayoutReadingOrderEvaluationResult,
        result_base=DataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="page_projection",
        request_type=PageProjectionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=PageProjectionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=PageProjectionResult,
        result_base=DataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="page_projection_evidence_enrichment",
        request_type=PageProjectionEvidenceEnrichmentRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=PageProjectionEvidenceEnrichmentActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=PageProjectionEvidenceEnrichmentResult,
        result_base=DataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="page_projection_publication",
        request_type=PageProjectionPublicationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=PageProjectionPublicationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=PageProjectionPublicationResult,
        result_base=DataObjectActionResult,
    ),
    _ActionizedOperation(
        name="page_projection_publication_read",
        request_type=PageProjectionPublicationReadRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=PageProjectionPublicationReadActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=PageProjectionPublicationReadResult,
        result_base=DataObjectActionResult,
    ),
    _ActionizedOperation(
        name="reference_claim_candidate_projection",
        request_type=ReferenceClaimCandidateProjectionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReferenceClaimCandidateProjectionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReferenceClaimCandidate,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reference_page_locator_projection",
        request_type=ReferencePageLocatorProjectionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReferencePageLocatorProjectionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReferencePageLocator,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reference_page_location",
        request_type=ReferencePageLocationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReferencePageLocationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReferencePageLocatorResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reference_evidence_projection",
        request_type=ReferenceEvidenceProjectionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReferenceEvidenceProjectionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReferenceEvidenceRecord,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reference_evidence_verification",
        request_type=ReferenceEvidenceVerificationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReferenceEvidenceVerificationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReferenceEvidenceVerificationResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reading_structured_item_production",
        request_type=ReadingStructuredItemProductionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReadingStructuredItemProducerActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReadingStructuredItemProductionResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reading_clean_text_production",
        request_type=ReadingCleanTextProductionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReadingCleanTextProducerActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReadingCleanTextProductionResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reading_evidence_projection",
        request_type=ReadingEvidenceProjectionRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReadingEvidenceProjectionActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReadingEvidenceProjectionResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
    _ActionizedOperation(
        name="reading_readiness_observation",
        request_type=ReadingReadinessObservationRequest,
        request_base=DataObjectActionRequest,
        actionizer_type=ReadingReadinessObservationActionizer,
        actionizer_base=DataObjectActionizer,
        result_type=ReadingReadinessObservationResult,
        result_base=AbstractDataObjectActionResult,
        stateless_actionizer=True,
    ),
)


def _semantic_name(name: str) -> str:
    return name[1:] if name.startswith("_") else name


def _source_owned_paths(root: Path) -> Iterator[Path]:
    # Runtime caches can preserve directories after their source modules move.
    for path in root.rglob("*"):
        if "__pycache__" in path.parts:
            continue
        if path.is_dir() and not any(
            child.name != "__pycache__" for child in path.iterdir()
        ):
            continue
        yield path


def _python_paths(scopes: tuple[Path, ...]) -> tuple[Path, ...]:
    paths: set[Path] = set()
    for root in scopes:
        candidates = (root,) if root.is_file() else root.rglob("*.py")
        paths.update(
            path
            for path in candidates
            if path.suffix == ".py" and "__pycache__" not in path.parts
        )
    return tuple(sorted(paths))


def _migrated_python_paths() -> tuple[Path, ...]:
    return _python_paths(_MIGRATED_SCOPES)


def _source_python_paths() -> tuple[Path, ...]:
    return _python_paths((_SOURCE_ROOT,))


def _module_name(path: Path) -> str:
    relative = path.relative_to(_SOURCE_ROOT).with_suffix("")
    parts = relative.parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    suffix = ".".join(parts)
    return "projectkoios.ingestion" + (f".{suffix}" if suffix else "")


def test__smoke__runtime_cache_only_directories_are_not_source_paths(
    tmp_path: Path,
) -> None:
    runtime_cache = tmp_path / "stale_flattened_name" / "__pycache__"
    runtime_cache.mkdir(parents=True)
    (runtime_cache / "module.cpython-314.pyc").touch()

    assert tuple(_source_owned_paths(tmp_path)) == ()


def test__smoke__registered_migrated_scopes_exist() -> None:
    registered_scopes = tuple(
        {
            *_MIGRATED_SCOPES,
            *_NO_PRIVATE_MEMBER_FUNCTION_SCOPES,
            *_NO_STATIC_UTILITY_METHOD_SCOPES,
            *_STATIC_UTILITY_METHOD_OWNER_SCOPES,
            *_NO_CROSS_MODULE_PRIVATE_IMPORT_SCOPES,
        }
    )
    missing = sorted(
        str(root.relative_to(_SOURCE_ROOT))
        for root in registered_scopes
        if not root.exists()
    )
    empty = sorted(
        str(root.relative_to(_SOURCE_ROOT))
        for root in registered_scopes
        if root.is_dir() and not any(root.rglob("*.py"))
    )

    assert missing == []
    assert empty == []


def test__smoke__migrated_scopes_have_no_flattened_semantic_names() -> None:
    flattened: list[str] = []
    for root in _MIGRATED_SCOPES:
        for path in _source_owned_paths(root):
            name = path.stem if path.is_file() else path.name
            if path.name == "__init__.py":
                continue
            if "_" in _semantic_name(name):
                flattened.append(str(path.relative_to(_SOURCE_ROOT)))

    assert flattened == []


def test__smoke__migrated_scopes_have_no_redundant_module_paths() -> None:
    redundant = sorted(
        str(path.relative_to(_SOURCE_ROOT))
        for root in _MIGRATED_SCOPES
        for path in root.rglob("*.py")
        if path.name != "__init__.py" and path.parent.name == path.stem
    )

    assert redundant == []


def test__smoke__migrated_package_initializers_are_ownership_markers() -> None:
    invalid: list[str] = []
    for root in _MIGRATED_SCOPES:
        for path in root.rglob("__init__.py"):
            body = ast.parse(path.read_text()).body
            is_docstring_only = (
                len(body) == 1
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            )
            if not is_docstring_only:
                invalid.append(str(path.relative_to(_SOURCE_ROOT)))

    assert invalid == []


def test__smoke__registered_scopes_have_no_private_member_functions() -> None:
    invalid: list[str] = []
    for path in _python_paths(_NO_PRIVATE_MEMBER_FUNCTION_SCOPES):
        for class_node in (
            node
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.ClassDef)
        ):
            for node in class_node.body:
                if (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and _semantic_name(node.name) != node.name
                    and not (
                        node.name.startswith("__") and node.name.endswith("__")
                    )
                ):
                    invalid.append(
                        f"{path.relative_to(_SOURCE_ROOT)}:"
                        f"{node.lineno}:{class_node.name}.{node.name}"
                    )

    assert invalid == []


def test__smoke__registered_scopes_have_no_static_utility_methods() -> None:
    invalid: list[str] = []
    for path in _python_paths(_NO_STATIC_UTILITY_METHOD_SCOPES):
        for class_node in (
            node
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.ClassDef)
        ):
            for node in class_node.body:
                if not isinstance(
                    node,
                    (ast.FunctionDef, ast.AsyncFunctionDef),
                ):
                    continue
                decorators = {
                    decorator.id
                    for decorator in node.decorator_list
                    if isinstance(decorator, ast.Name)
                }
                if decorators & {"classmethod", "staticmethod"}:
                    invalid.append(
                        f"{path.relative_to(_SOURCE_ROOT)}:"
                        f"{node.lineno}:{class_node.name}.{node.name}"
                    )

    assert invalid == []


def test__smoke__registered_static_utility_methods_have_source_owners() -> None:
    modules = {
        _module_name(path): (path, ast.parse(path.read_text()))
        for path in _source_python_paths()
    }
    definitions = {
        (module_name, class_node.name, method_node.name): (path, method_node)
        for path in _python_paths(_STATIC_UTILITY_METHOD_OWNER_SCOPES)
        for module_name in (_module_name(path),)
        for class_node in (
            node
            for node in ast.walk(modules[module_name][1])
            if isinstance(node, ast.ClassDef)
        )
        for method_node in class_node.body
        if isinstance(method_node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(
            isinstance(decorator, ast.Name)
            and decorator.id in {"classmethod", "staticmethod"}
            for decorator in method_node.decorator_list
        )
    }
    class_keys = {
        (module_name, class_node.name)
        for module_name, (_, tree) in modules.items()
        for class_node in tree.body
        if isinstance(class_node, ast.ClassDef)
    }
    references: set[tuple[str, str, str]] = set()
    for module_name, (path, tree) in modules.items():
        package_name = (
            module_name
            if path.name == "__init__.py"
            else module_name.rpartition(".")[0]
        )
        class_aliases = {
            class_name: (module_name, class_name)
            for owner_module, class_name in class_keys
            if owner_module == module_name
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            imported_module = node.module or ""
            if node.level:
                imported_module = resolve_name(
                    "." * node.level + imported_module,
                    package_name,
                )
            for imported in node.names:
                class_key = (imported_module, imported.name)
                if class_key in class_keys:
                    class_aliases[imported.asname or imported.name] = class_key
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in class_aliases
            ):
                continue
            owner_module, class_name = class_aliases[node.value.id]
            key = (owner_module, class_name, node.attr)
            if key in definitions:
                references.add(key)
        for class_node in (
            node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
        ):
            class_key = (module_name, class_node.name)
            for method_node in class_node.body:
                if (
                    not isinstance(
                        method_node,
                        (ast.FunctionDef, ast.AsyncFunctionDef),
                    )
                    or not method_node.args.args
                ):
                    continue
                receiver_name = method_node.args.args[0].arg
                for node in ast.walk(method_node):
                    if not (
                        isinstance(node, ast.Attribute)
                        and isinstance(node.value, ast.Name)
                        and node.value.id == receiver_name
                    ):
                        continue
                    key = (*class_key, node.attr)
                    if key in definitions:
                        references.add(key)

    invalid = sorted(
        f"{path.relative_to(_SOURCE_ROOT)}:{node.lineno}:"
        f"{class_name}.{method_name}"
        for key, (path, node) in definitions.items()
        for _, class_name, method_name in (key,)
        if key not in references and key not in _EXTERNAL_STATIC_UTILITY_METHODS
    )
    invalid_external_registrations = sorted(
        ":".join(key)
        for key in _EXTERNAL_STATIC_UTILITY_METHODS
        if key not in definitions or key in references
    )

    assert invalid == []
    assert invalid_external_registrations == []


def test__smoke__registered_scopes_have_no_public_raw_tuple_fields() -> None:
    invalid: list[str] = []
    for path in _python_paths(_NO_PUBLIC_RAW_TUPLE_FIELD_SCOPES):
        for class_node in (
            node
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.ClassDef)
        ):
            for node in class_node.body:
                if (
                    not isinstance(node, ast.AnnAssign)
                    or not isinstance(node.target, ast.Name)
                    or node.target.id.startswith("_")
                ):
                    continue
                annotation = node.annotation
                if (
                    isinstance(annotation, ast.Subscript)
                    and isinstance(annotation.value, ast.Name)
                    and annotation.value.id == "tuple"
                ):
                    invalid.append(
                        f"{path.relative_to(_SOURCE_ROOT)}:"
                        f"{node.lineno}:{class_node.name}.{node.target.id}"
                    )

    assert invalid == []


def test__smoke__registered_scopes_do_not_import_private_members() -> None:
    invalid: list[str] = []
    for path in _python_paths(_NO_CROSS_MODULE_PRIVATE_IMPORT_SCOPES):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                for imported in node.names:
                    if _semantic_name(imported.name) != imported.name:
                        invalid.append(
                            f"{path.relative_to(_SOURCE_ROOT)}:"
                            f"{node.lineno}:{imported.name}"
                        )
            elif isinstance(node, ast.Import):
                for imported in node.names:
                    member = imported.name.rpartition(".")[2]
                    if _semantic_name(member) != member:
                        invalid.append(
                            f"{path.relative_to(_SOURCE_ROOT)}:"
                            f"{node.lineno}:{imported.name}"
                        )

    assert invalid == []


def _forbidden_import_lines(
    *,
    source: str,
    module_name: str,
    forbidden_prefixes: tuple[str, ...],
) -> tuple[int, ...]:
    package_name = module_name.rpartition(".")[0]
    invalid: list[int] = []
    for node in ast.walk(ast.parse(source)):
        imported_modules: tuple[str, ...] = ()
        if isinstance(node, ast.Import):
            imported_modules = tuple(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported_module = node.module or ""
            if node.level:
                imported_module = resolve_name(
                    "." * node.level + imported_module,
                    package_name,
                )
            imported_modules = (
                imported_module,
                *(
                    f"{imported_module}.{imported.name}"
                    if imported_module
                    else imported.name
                    for imported in node.names
                ),
            )
        if any(
            module == prefix or module.startswith(f"{prefix}.")
            for module in imported_modules
            for prefix in forbidden_prefixes
        ):
            invalid.append(node.lineno)
    return tuple(invalid)


def test__smoke__execution_owner_import_detector_resolves_import_forms() -> (
    None
):
    forbidden = ("projectkoios.ingestion.integrations",)
    module_name = "projectkoios.ingestion.layout.reading.evaluation.example"

    assert _forbidden_import_lines(
        source="from ....integrations import coco",
        module_name=module_name,
        forbidden_prefixes=forbidden,
    ) == (1,)
    assert _forbidden_import_lines(
        source="from projectkoios.ingestion import integrations",
        module_name=module_name,
        forbidden_prefixes=forbidden,
    ) == (1,)
    assert _forbidden_import_lines(
        source="import projectkoios.ingestion.integrations.coco",
        module_name=module_name,
        forbidden_prefixes=forbidden,
    ) == (1,)


def test__smoke__reading_order_evaluation_has_no_execution_owner_imports() -> (
    None
):
    evaluation_root = _SOURCE_ROOT / "layout/reading/evaluation"
    forbidden_prefixes = (
        "httpx",
        "projectkoios.agent",
        "projectkoios.ingestion.integrations",
        "projectkoios.search",
        "projectkoios.workflow",
        "requests",
        "workflow",
    )
    invalid = sorted(
        f"{path.relative_to(_SOURCE_ROOT)}:{line_number}"
        for path in evaluation_root.rglob("*.py")
        for line_number in _forbidden_import_lines(
            source=path.read_text(),
            module_name=_module_name(path),
            forbidden_prefixes=forbidden_prefixes,
        )
    )

    assert invalid == []


def test__smoke__page_projection_has_no_flat_compatibility_module() -> None:
    assert not (_SOURCE_ROOT / "page_projection.py").exists()


def test__smoke__page_projection_has_no_execution_owner_imports() -> None:
    projection_root = _SOURCE_ROOT / "page/projection"
    forbidden_prefixes = (
        "httpx",
        "os",
        "pathlib",
        "pymongo",
        "projectkoios.agent",
        "projectkoios.ingestion.integrations",
        "projectkoios.search",
        "projectkoios.workflow",
        "requests",
        "workflow",
    )
    invalid = sorted(
        f"{path.relative_to(_SOURCE_ROOT)}:{line_number}"
        for path in projection_root.rglob("*.py")
        for line_number in _forbidden_import_lines(
            source=path.read_text(),
            module_name=_module_name(path),
            forbidden_prefixes=forbidden_prefixes,
        )
    )

    assert invalid == []


def test__smoke__source_has_no_empty_conditional_scaffolding() -> None:
    invalid = sorted(
        f"{path.relative_to(_SOURCE_ROOT)}:{node.lineno}"
        for path in _source_python_paths()
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.If)
        and len(node.body) == 1
        and isinstance(node.body[0], ast.Pass)
    )

    assert invalid == []


def test__smoke__module_functions_have_source_owners() -> None:
    modules = {
        _module_name(path): (path, ast.parse(path.read_text()))
        for path in _source_python_paths()
    }
    definitions = {
        (module_name, node.name): (path, node)
        for module_name, (path, tree) in modules.items()
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not (node.name.startswith("__") and node.name.endswith("__"))
    }
    references: set[tuple[str, str]] = set()
    for module_name, (path, tree) in modules.items():
        local_names = {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
        }
        references.update(
            key
            for key in definitions
            if key[0] == module_name and key[1] in local_names
        )

        package_name = (
            module_name
            if path.name == "__init__.py"
            else module_name.rpartition(".")[0]
        )
        module_aliases: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported_module = node.module or ""
                if node.level:
                    imported_module = resolve_name(
                        "." * node.level + imported_module,
                        package_name,
                    )
                for imported in node.names:
                    direct_key = (imported_module, imported.name)
                    if direct_key in definitions:
                        references.add(direct_key)
                    candidate_module = (
                        f"{imported_module}.{imported.name}"
                        if imported_module
                        else imported.name
                    )
                    if candidate_module in modules:
                        module_aliases[imported.asname or imported.name] = (
                            candidate_module
                        )
            elif isinstance(node, ast.Import):
                for imported in node.names:
                    if imported.name in modules:
                        module_aliases[
                            imported.asname or imported.name.split(".")[0]
                        ] = imported.name

        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in module_aliases
            ):
                continue
            key = (module_aliases[node.value.id], node.attr)
            if key in definitions:
                references.add(key)

    invalid = sorted(
        f"{path.relative_to(_SOURCE_ROOT)}:{node.lineno}:{node.name}"
        for key, (path, node) in definitions.items()
        if key not in references and key not in _EXTERNAL_MODULE_FUNCTIONS
    )
    invalid_external_registrations = sorted(
        f"{module_name}:{function_name}"
        for module_name, function_name in _EXTERNAL_MODULE_FUNCTIONS
        if (module_name, function_name) not in definitions
        or _semantic_name(function_name) != function_name
        or (module_name, function_name) in references
    )

    assert invalid == []
    assert invalid_external_registrations == []


def test__smoke__immutable_records_are_frozen_dataclasses() -> None:
    invalid: list[str] = []
    seen: set[type[object]] = set()
    for path in _migrated_python_paths():
        module = import_module(_module_name(path))
        for value in vars(module).values():
            if (
                not inspect.isclass(value)
                or value.__module__ != module.__name__
                or value in seen
            ):
                continue
            seen.add(value)
            if inspect.isabstract(value) or not issubclass(
                value,
                (DataObjectModel, AbstractImmutableDataObject),
            ):
                continue
            parameters = value.__dict__.get("__dataclass_params__")
            if not is_dataclass(value) or not (
                parameters is not None and parameters.frozen
            ):
                invalid.append(f"{module.__name__}:{value.__name__}")

    assert invalid == []


def test__smoke__registered_operations_use_action_contracts() -> None:
    invalid: list[str] = []
    for operation in _ACTIONIZED_OPERATIONS:
        request_type = operation.request_type
        actionizer_type = operation.actionizer_type
        result_type = operation.result_type
        if not issubclass(request_type, operation.request_base):
            invalid.append(f"{operation.name}:request_base")
        if not issubclass(actionizer_type, operation.actionizer_base):
            invalid.append(f"{operation.name}:actionizer_base")
        if not issubclass(result_type, operation.result_base):
            invalid.append(f"{operation.name}:result_base")
        if inspect.isabstract(actionizer_type):
            invalid.append(f"{operation.name}:abstract_actionizer")
        if getattr(actionizer_type, "_is_protocol", False):
            invalid.append(f"{operation.name}:protocol_actionizer")

        request_parameters = request_type.__dict__.get("__dataclass_params__")
        result_parameters = result_type.__dict__.get("__dataclass_params__")
        if not is_dataclass(request_type) or not (
            request_parameters is not None and request_parameters.frozen
        ):
            invalid.append(f"{operation.name}:mutable_request")
        if not is_dataclass(result_type) or not (
            result_parameters is not None and result_parameters.frozen
        ):
            invalid.append(f"{operation.name}:mutable_result")
        if operation.configuration_field is not None and (
            operation.configuration_field
            not in getattr(request_type, "__dataclass_fields__", {})
        ):
            invalid.append(f"{operation.name}:configuration_not_in_request")

        action = actionizer_type.__dict__.get("action")
        if action is None:
            invalid.append(f"{operation.name}:action_not_owned")
            continue
        parameters = inspect.signature(action).parameters
        if tuple(parameters) != ("self", "request") or (
            parameters["request"].kind is not inspect.Parameter.KEYWORD_ONLY
        ):
            invalid.append(f"{operation.name}:action_signature")
        hints = get_type_hints(action)
        if hints.get("request") is not request_type:
            invalid.append(f"{operation.name}:request_annotation")
        if hints.get("return") is not result_type:
            invalid.append(f"{operation.name}:result_annotation")

        if operation.stateless_actionizer:
            instance = actionizer_type()
            if hasattr(instance, "configuration"):
                invalid.append(f"{operation.name}:hidden_configuration")
            for legacy_method in ("analyze", "analyze_with_layout", "process"):
                if hasattr(instance, legacy_method):
                    invalid.append(
                        f"{operation.name}:legacy_{legacy_method}_method"
                    )

    assert invalid == []
