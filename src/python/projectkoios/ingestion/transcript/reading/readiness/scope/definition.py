"""Explicit bounded scope for document evidence or a downstream note."""

from __future__ import annotations

from dataclasses import dataclass

from projectkoios.ingestion.transcript.reading.evidence.limits.definition import (  # noqa: E501
    READING_EVIDENCE_LIMITS,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.kind import (
    ReadingScopeKind,
)
from projectkoios.ingestion.transcript.reading.readiness.scope.page.inventory import (  # noqa: E501
    ReadingScopePageInventory,
)


@dataclass(frozen=True, slots=True)
class ReadingScope:
    """Declare exact physical pages and whether they are whole or excerpted."""

    kind: ReadingScopeKind
    source_page_count: int
    pages: ReadingScopePageInventory

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ReadingScopeKind):
            raise TypeError("kind must be ReadingScopeKind")
        if type(self.source_page_count) is not int or not (
            1 <= self.source_page_count <= READING_EVIDENCE_LIMITS.maximum_pages
        ):
            raise ReadingReadinessError(
                "source_page_count is outside the reading page bounds"
            )
        if type(self.pages) is not ReadingScopePageInventory:
            raise TypeError("pages must be ReadingScopePageInventory")
        page_indices = tuple(self.pages)
        if page_indices[-1] >= self.source_page_count:
            raise ReadingReadinessError(
                "reading scope includes a page outside the source document"
            )
        complete_document = tuple(range(self.source_page_count))
        if self.kind is ReadingScopeKind.FULL_DOCUMENT:
            if page_indices != complete_document:
                raise ReadingReadinessError(
                    "full-document scope must include every physical page"
                )
        elif self.kind is ReadingScopeKind.PAGE_WINDOW:
            if page_indices == complete_document:
                raise ReadingReadinessError(
                    "complete page coverage must use full-document scope"
                )
            if page_indices != tuple(
                range(page_indices[0], page_indices[-1] + 1)
            ):
                raise ReadingReadinessError(
                    "page-window scope must contain contiguous whole pages"
                )

    def contains(self, other: ReadingScope) -> bool:
        """Return whether this scope can contain one exact downstream scope."""
        if type(other) is not ReadingScope:
            raise TypeError("other must be ReadingScope")
        if self.source_page_count != other.source_page_count:
            return False
        if not set(other.pages).issubset(self.pages):
            return False
        if self.kind is ReadingScopeKind.PARTIAL_EXCERPT:
            return other.kind is ReadingScopeKind.PARTIAL_EXCERPT
        if self.kind is ReadingScopeKind.PAGE_WINDOW:
            return other.kind is not ReadingScopeKind.FULL_DOCUMENT
        return True

    def identity_material(self) -> dict[str, object]:
        """Return bounded canonical material for request identity."""
        return {
            "kind": self.kind,
            "source_page_count": self.source_page_count,
            "pages": self.pages.identity_material(),
        }
