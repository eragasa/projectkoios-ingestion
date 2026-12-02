"""Stable public Ollama inference boundary.

API version ``1.0`` owns loopback transport, bounded requests and responses,
strict JSON, runtime/model verification, raw response identities, neutral
failures, and transport injection. It intentionally imports no ingestion types.
"""

from .client import OllamaInferenceClient
from .json import (
    OllamaJsonError,
    OllamaJsonLimits,
    canonical_json_bytes,
    parse_strict_json_object,
    validate_untrusted_text,
)
from .model import (
    OLLAMA_BACKEND_NAME,
    OLLAMA_INFERENCE_API_VERSION,
    OllamaChatMessage,
    OllamaGenerationOptions,
    OllamaInferenceConfiguration,
    OllamaInferenceFailure,
    OllamaInferenceFailureKind,
    OllamaInferenceLimits,
    OllamaInferenceRequest,
    OllamaInferenceResult,
    OllamaInferenceStatus,
    OllamaMetadataResponseIdentity,
    OllamaMetadataStage,
    OllamaModelVerification,
    OllamaModelVerificationStatus,
    OllamaRawResponseIdentity,
    OllamaRequestOptions,
    sha256_bytes,
    validate_model_digest,
    validate_version,
)
from .transport import (
    OLLAMA_ROUTES,
    LoopbackOllamaHttpTransport,
    OllamaConfigurationError,
    OllamaHttpResponse,
    OllamaTransport,
    OllamaTransportError,
    OllamaTransportFailureKind,
    normalize_ollama_endpoint,
)

__all__ = (
    "OLLAMA_BACKEND_NAME",
    "OLLAMA_INFERENCE_API_VERSION",
    "OLLAMA_ROUTES",
    "LoopbackOllamaHttpTransport",
    "OllamaChatMessage",
    "OllamaConfigurationError",
    "OllamaGenerationOptions",
    "OllamaHttpResponse",
    "OllamaInferenceClient",
    "OllamaInferenceConfiguration",
    "OllamaInferenceFailure",
    "OllamaInferenceFailureKind",
    "OllamaInferenceLimits",
    "OllamaInferenceRequest",
    "OllamaInferenceResult",
    "OllamaInferenceStatus",
    "OllamaJsonError",
    "OllamaJsonLimits",
    "OllamaMetadataResponseIdentity",
    "OllamaMetadataStage",
    "OllamaModelVerification",
    "OllamaModelVerificationStatus",
    "OllamaRawResponseIdentity",
    "OllamaRequestOptions",
    "OllamaTransport",
    "OllamaTransportError",
    "OllamaTransportFailureKind",
    "canonical_json_bytes",
    "normalize_ollama_endpoint",
    "parse_strict_json_object",
    "sha256_bytes",
    "validate_model_digest",
    "validate_untrusted_text",
    "validate_version",
)
