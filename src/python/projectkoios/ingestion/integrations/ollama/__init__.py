"""Ollama integration namespace."""

from .layout import (
    OllamaLayoutAnnotationImageByteResolver,
    OllamaLayoutAnnotator,
)

__all__ = (
    "OllamaLayoutAnnotator",
    "OllamaLayoutAnnotationImageByteResolver",
)
