"""Ollama-backed layout integrations."""

from .annotation import (
    OllamaLayoutAnnotationImageByteResolver,
    OllamaLayoutAnnotator,
)

__all__ = (
    "OllamaLayoutAnnotator",
    "OllamaLayoutAnnotationImageByteResolver",
)
