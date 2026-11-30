"""Closed operator-facing reading-scope kinds."""

from enum import StrEnum


class ReadingScopeKind(StrEnum):
    """State whether evidence covers a document, whole pages, or excerpts."""

    FULL_DOCUMENT = "full_document"
    PAGE_WINDOW = "page_window"
    PARTIAL_EXCERPT = "partial_excerpt"
