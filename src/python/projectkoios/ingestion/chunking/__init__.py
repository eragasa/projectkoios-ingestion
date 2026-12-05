"""Ingestion-owned deterministic text chunking."""

from projectkoios.ingestion.chunking.line import LineChunker
from projectkoios.ingestion.chunking.model import TextChunk

__all__ = ["LineChunker", "TextChunk"]
