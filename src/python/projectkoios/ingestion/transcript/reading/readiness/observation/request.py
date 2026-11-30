"""Immutable request for one bounded reading-readiness observation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

from projectkoios.base import DataObjectActionRequest
from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
from projectkoios.ingestion.sha256.fingerprinter import SHA256Fingerprinter
from projectkoios.ingestion.sha256.hash import SHA256Hash
from projectkoios.ingestion.transcript.reading.evidence.projection.result import (  # noqa: E501
    ReadingEvidenceProjectionResult,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.definition import (  # noqa: E501
    ReadingScope,
)


@dataclass(frozen=True, slots=True)
class ReadingReadinessObservationRequest(DataObjectActionRequest):
    """Bind canonical reading evidence to document and note scopes."""

    CONTRACT_NAME: ClassVar[str] = "reading-readiness-observation-request"
    CONTRACT_VERSION: ClassVar[str] = "1.0"

    source_result: ReadingEvidenceProjectionResult
    document_scope: ReadingScope
    note_scope: ReadingScope
    request_id: SHA256Hash = field(init=False)

    def __post_init__(self) -> None:
        if type(self.source_result) is not ReadingEvidenceProjectionResult:
            raise TypeError(
                "source_result must be ReadingEvidenceProjectionResult"
            )
        if type(self.document_scope) is not ReadingScope:
            raise TypeError("document_scope must be ReadingScope")
        if type(self.note_scope) is not ReadingScope:
            raise TypeError("note_scope must be ReadingScope")
        source_page_count = len(self.source_result.document.pages)
        if (
            self.document_scope.source_page_count != source_page_count
            or self.note_scope.source_page_count != source_page_count
        ):
            raise ReadingReadinessError(
                "reading scopes differ from the canonical document page count"
            )
        if not self.document_scope.contains(self.note_scope):
            raise ReadingReadinessError(
                "note scope is not contained by the observed document scope"
            )
        material = {
            "source_result_id": self.source_result.result_id.value,
            "document_scope": self.document_scope.identity_material(),
            "note_scope": self.note_scope.identity_material(),
            "contract_version": self.CONTRACT_VERSION,
        }
        object.__setattr__(
            self,
            "request_id",
            SHA256Fingerprinter.fingerprint(
                content=CanonicalJsonSerializer.serialize_bytes(material)
            ),
        )
