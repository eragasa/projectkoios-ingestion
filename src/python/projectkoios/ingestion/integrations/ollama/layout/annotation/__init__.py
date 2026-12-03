"""Concrete Ollama layout-annotation invocation adapter."""

from .annotator import (
    OllamaLayoutAnnotationImageByteResolver,
    OllamaLayoutAnnotator,
)

__all__ = (
    "OllamaLayoutAnnotator",
    "OllamaLayoutAnnotationImageByteResolver",
)
