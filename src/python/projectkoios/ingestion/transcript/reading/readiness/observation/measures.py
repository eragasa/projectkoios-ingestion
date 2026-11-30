"""Bounded operator-facing measures from one reading scope observation."""

from __future__ import annotations

from dataclasses import dataclass

from projectkoios.ingestion.transcript.reading.evidence.limits.definition import (  # noqa: E501
    READING_EVIDENCE_LIMITS,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)


@dataclass(frozen=True, slots=True)
class ReadingReadinessObservationMeasures:
    """Separate text evidence, review state, math gaps, and artifact counts."""

    source_page_count: int
    observed_page_count: int
    native_stream_page_count: int
    ocr_stream_page_count: int
    selected_native_page_count: int
    selected_ocr_page_count: int
    selected_page_text_character_count: int
    selected_page_text_utf8_byte_count: int
    accepted_page_text_count: int
    unreviewed_page_text_count: int
    rejected_page_text_count: int
    equation_evidence_count: int
    unresolved_equation_count: int
    omitted_equation_count: int
    managed_artifact_count: int
    limitation_count: int

    def __post_init__(self) -> None:
        names = (
            "source_page_count",
            "observed_page_count",
            "native_stream_page_count",
            "ocr_stream_page_count",
            "selected_native_page_count",
            "selected_ocr_page_count",
            "selected_page_text_character_count",
            "selected_page_text_utf8_byte_count",
            "accepted_page_text_count",
            "unreviewed_page_text_count",
            "rejected_page_text_count",
            "equation_evidence_count",
            "unresolved_equation_count",
            "omitted_equation_count",
            "managed_artifact_count",
            "limitation_count",
        )
        for name in names:
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise TypeError(f"{name} must be a nonnegative int")
        maximums = {
            "selected_page_text_character_count": (
                READING_EVIDENCE_LIMITS.maximum_aggregate_characters
            ),
            "selected_page_text_utf8_byte_count": (
                READING_EVIDENCE_LIMITS.maximum_document_text_bytes
            ),
            "equation_evidence_count": READING_EVIDENCE_LIMITS.maximum_records,
            "unresolved_equation_count": (
                READING_EVIDENCE_LIMITS.maximum_records
            ),
            "omitted_equation_count": READING_EVIDENCE_LIMITS.maximum_records,
            "managed_artifact_count": (
                READING_EVIDENCE_LIMITS.maximum_references
            ),
            "limitation_count": READING_EVIDENCE_LIMITS.maximum_limitations,
        }
        if any(
            getattr(self, name) > maximum for name, maximum in maximums.items()
        ):
            raise ReadingReadinessError(
                "reading observation measure exceeds its bound"
            )
        if (
            not 1
            <= self.source_page_count
            <= READING_EVIDENCE_LIMITS.maximum_pages
        ):
            raise ReadingReadinessError(
                "source page count is outside its bounds"
            )
        if not 1 <= self.observed_page_count <= self.source_page_count:
            raise ReadingReadinessError("observed page count is inconsistent")
        page_bounded_counts = (
            self.native_stream_page_count,
            self.ocr_stream_page_count,
            self.selected_native_page_count,
            self.selected_ocr_page_count,
            self.accepted_page_text_count,
            self.unreviewed_page_text_count,
            self.rejected_page_text_count,
        )
        if any(
            value > self.observed_page_count for value in page_bounded_counts
        ):
            raise ReadingReadinessError("page evidence count exceeds scope")
        if (
            self.selected_native_page_count + self.selected_ocr_page_count
            != self.observed_page_count
        ):
            raise ReadingReadinessError(
                "selected native and OCR counts do not cover the scope"
            )
        if (
            self.accepted_page_text_count
            + self.unreviewed_page_text_count
            + self.rejected_page_text_count
            != self.observed_page_count
        ):
            raise ReadingReadinessError(
                "page-text review counts do not cover the scope"
            )
        if self.selected_native_page_count > self.native_stream_page_count:
            raise ReadingReadinessError(
                "selected native text lacks native stream evidence"
            )
        if self.selected_ocr_page_count > self.ocr_stream_page_count:
            raise ReadingReadinessError(
                "selected OCR text lacks OCR stream evidence"
            )
        if (
            self.unresolved_equation_count > self.equation_evidence_count
            or self.omitted_equation_count > self.equation_evidence_count
        ):
            raise ReadingReadinessError(
                "mathematical limitation counts exceed equation evidence"
            )
        if self.managed_artifact_count < 1:
            raise ReadingReadinessError(
                "reading observation requires the source artifact"
            )

    def identity_material(self) -> dict[str, int]:
        """Return exact canonical measure material for result identity."""
        return {
            "source_page_count": self.source_page_count,
            "observed_page_count": self.observed_page_count,
            "native_stream_page_count": self.native_stream_page_count,
            "ocr_stream_page_count": self.ocr_stream_page_count,
            "selected_native_page_count": self.selected_native_page_count,
            "selected_ocr_page_count": self.selected_ocr_page_count,
            "selected_page_text_character_count": (
                self.selected_page_text_character_count
            ),
            "selected_page_text_utf8_byte_count": (
                self.selected_page_text_utf8_byte_count
            ),
            "accepted_page_text_count": self.accepted_page_text_count,
            "unreviewed_page_text_count": self.unreviewed_page_text_count,
            "rejected_page_text_count": self.rejected_page_text_count,
            "equation_evidence_count": self.equation_evidence_count,
            "unresolved_equation_count": self.unresolved_equation_count,
            "omitted_equation_count": self.omitted_equation_count,
            "managed_artifact_count": self.managed_artifact_count,
            "limitation_count": self.limitation_count,
        }
