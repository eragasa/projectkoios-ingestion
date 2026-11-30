"""Immutable machine observation of bounded reading readiness evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from projectkoios.ingestion.artifact.managed.inventory import (
    ManagedArtifactReferenceInventory,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.base.actionizer.result import (
    AbstractDataObjectActionResult,
)
from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
from projectkoios.ingestion.sha256.fingerprinter import SHA256Fingerprinter
from projectkoios.ingestion.sha256.hash import SHA256Hash
from projectkoios.ingestion.transcript.reading.evidence.identity.definition import (  # noqa: E501
    ReadingEvidenceIdentity,
)
from projectkoios.ingestion.transcript.reading.evidence.limitation.inventory import (  # noqa: E501
    ReadingEvidenceLimitationInventory,
)
from projectkoios.ingestion.transcript.reading.evidence.status.review import (
    ReadingReviewStatus,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.measures import (  # noqa: E501
    ReadingReadinessObservationMeasures,
)
from projectkoios.ingestion.transcript.reading.readiness.observation.request import (  # noqa: E501
    ReadingReadinessObservationRequest,
)


@dataclass(frozen=True, slots=True)
class ReadingReadinessObservationResult(AbstractDataObjectActionResult):
    """Report machine-observed scope without making a readiness decision."""

    CONTRACT_NAME: ClassVar[str] = "reading-readiness-observation-result"
    CONTRACT_VERSION: ClassVar[str] = "1.0"

    request: ReadingReadinessObservationRequest
    measures: ReadingReadinessObservationMeasures
    limitations: ReadingEvidenceLimitationInventory
    human_review_status: ReadingReviewStatus = ReadingReviewStatus.UNREVIEWED
    text_completeness_established: bool = False
    result_id: SHA256Hash = field(init=False)

    def __post_init__(self) -> None:
        if type(self.request) is not ReadingReadinessObservationRequest:
            raise TypeError(
                "request must be ReadingReadinessObservationRequest"
            )
        if type(self.measures) is not ReadingReadinessObservationMeasures:
            raise TypeError(
                "measures must be ReadingReadinessObservationMeasures"
            )
        if type(self.limitations) is not ReadingEvidenceLimitationInventory:
            raise TypeError(
                "limitations must be ReadingEvidenceLimitationInventory"
            )
        if self.human_review_status is not ReadingReviewStatus.UNREVIEWED:
            raise ReadingReadinessError(
                "machine observation cannot claim human-reviewed readiness"
            )
        if self.text_completeness_established is not False:
            raise ReadingReadinessError(
                "text measures cannot establish document completeness"
            )
        if self.measures.source_page_count != len(
            self.request.source_result.document.pages
        ):
            raise ReadingReadinessError(
                "observation source page count differs from the document"
            )
        if self.measures.observed_page_count != len(
            self.request.document_scope.pages
        ):
            raise ReadingReadinessError(
                "observation page count differs from document scope"
            )
        if self.measures.managed_artifact_count != len(
            self.request.source_result.document.managed_artifacts
        ):
            raise ReadingReadinessError(
                "managed artifact count differs from reading evidence"
            )
        if self.measures.limitation_count != len(self.limitations):
            raise ReadingReadinessError(
                "limitation count differs from scoped limitations"
            )
        material = {
            "request_id": self.request.request_id,
            "measures": self.measures.identity_material(),
            "limitation_ids": self.limitations.identity_material(),
            "human_review_status": self.human_review_status,
            "text_completeness_established": (
                self.text_completeness_established
            ),
            "contract_version": self.CONTRACT_VERSION,
        }
        object.__setattr__(
            self,
            "result_id",
            SHA256Fingerprinter.fingerprint(
                content=CanonicalJsonSerializer.serialize_bytes(material)
            ),
        )

    @property
    def source_id(self) -> ReadingEvidenceIdentity:
        """Return the exact source identity observed by this result."""
        return self.request.source_result.document.source_id

    @property
    def source_artifact(self) -> ManagedArtifactReference:
        """Return the exact source PDF artifact reference."""
        document = self.request.source_result.document
        return document.producer_evidence.source_artifact

    @property
    def managed_artifacts(self) -> ManagedArtifactReferenceInventory:
        """Return the complete exact artifact inventory bound upstream."""
        return self.request.source_result.document.managed_artifacts
