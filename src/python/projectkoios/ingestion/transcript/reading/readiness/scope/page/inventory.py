"""Bounded physical-page indexes for one declared reading scope."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from projectkoios.ingestion.transcript.reading.evidence.limits.definition import (  # noqa: E501
    READING_EVIDENCE_LIMITS,
)
from projectkoios.ingestion.transcript.reading.readiness.error import (
    ReadingReadinessError,
)


@dataclass(frozen=True, slots=True, init=False)
class ReadingScopePageInventory:
    """Own sorted unique zero-based physical-page indexes."""

    _page_indices: tuple[int, ...] = field(repr=True)

    def __init__(self, *page_indices: int) -> None:
        values = tuple(page_indices)
        if not values:
            raise ReadingReadinessError("reading scope must include a page")
        if len(values) > READING_EVIDENCE_LIMITS.maximum_pages:
            raise ReadingReadinessError("reading scope exceeds the page limit")
        if any(type(value) is not int or value < 0 for value in values):
            raise TypeError(
                "reading scope page indexes must be nonnegative ints"
            )
        if values != tuple(sorted(values)) or len(values) != len(set(values)):
            raise ReadingReadinessError(
                "reading scope page indexes must be sorted and unique"
            )
        object.__setattr__(self, "_page_indices", values)

    def __iter__(self) -> Iterator[int]:
        return iter(self._page_indices)

    def __len__(self) -> int:
        return len(self._page_indices)

    def identity_material(self) -> list[int]:
        """Return ephemeral canonical physical-page identity material."""
        return list(self._page_indices)
