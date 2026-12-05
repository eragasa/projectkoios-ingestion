"""Ingestion-owned text chunk value."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class TextChunk:
    """Retain one line-bounded source-text chunk."""

    source_path: Path
    source_kind: str
    language: str
    chunk_index: int
    start_line: int
    end_line: int
    text: str
