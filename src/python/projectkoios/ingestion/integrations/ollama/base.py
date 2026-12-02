"""Compatibility imports for the public Ollama inference boundary.

New generic consumers must import from ``projectkoios.llm.inference.ollama``.
This module remains for the ingestion multimodal API's existing import surface.
"""

from projectkoios.llm.inference.ollama import (
    OLLAMA_BACKEND_NAME,
    OllamaConfigurationError,
    OllamaHttpResponse,
    OllamaRequestOptions,
    OllamaTransport,
    OllamaTransportError,
    OllamaTransportFailureKind,
)

OllamaMultimodalConfigurationError = OllamaConfigurationError

__all__ = (
    "OLLAMA_BACKEND_NAME",
    "OllamaHttpResponse",
    "OllamaMultimodalConfigurationError",
    "OllamaRequestOptions",
    "OllamaTransport",
    "OllamaTransportError",
    "OllamaTransportFailureKind",
)
