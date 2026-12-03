"""Concrete layout-annotation agents."""

from .agent_ollama import (
    OllamaLayoutAnnotationImageByteResolver,
    OllamaLayoutAnnotator,
)

__all__ = (
    "OllamaLayoutAnnotator",
    "OllamaLayoutAnnotationImageByteResolver",
)
