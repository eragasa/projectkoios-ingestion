"""Ollama implementation of the layout-annotation invocation port."""

from __future__ import annotations

import base64
from collections.abc import Callable

from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.layout.annotation.model.actionizer import (
    LayoutAnnotationModelActionizer,
)
from projectkoios.ingestion.layout.annotation.model.invocation import (
    LayoutAnnotationModelInvocationFailureKind,
    LayoutAnnotationModelInvocationResult,
    LayoutAnnotationModelInvocationStatus,
)
from projectkoios.ingestion.layout.annotation.model.request import (
    LayoutAnnotationModelRequest,
)
from projectkoios.ingestion.sha256.fingerprinter import SHA256Fingerprinter
from projectkoios.llm.inference.ollama import (
    OLLAMA_BACKEND_NAME,
    OllamaChatMessage,
    OllamaGenerationOptions,
    OllamaInferenceClient,
    OllamaInferenceConfiguration,
    OllamaInferenceFailureKind,
    OllamaInferenceLimits,
    OllamaInferenceRequest,
    OllamaInferenceStatus,
    OllamaTransport,
    normalize_ollama_endpoint,
)

OllamaLayoutAnnotationImageByteResolver = Callable[
    [ManagedArtifactReference], bytes | None
]

_IMAGE_MEDIA_TYPES = frozenset(
    (
        ManagedArtifactMediaType.IMAGE_JPEG,
        ManagedArtifactMediaType.IMAGE_PNG,
        ManagedArtifactMediaType.IMAGE_WEBP,
    )
)

_PROVIDER_FAILURE_KINDS = {
    OllamaInferenceFailureKind.INPUT_LIMIT: (
        LayoutAnnotationModelInvocationFailureKind.REQUEST_LIMIT
    ),
    OllamaInferenceFailureKind.MODEL_MISSING: (
        LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH
    ),
    OllamaInferenceFailureKind.RUNTIME_VERSION_MISMATCH: (
        LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH
    ),
    OllamaInferenceFailureKind.MODEL_DIGEST_MISMATCH: (
        LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH
    ),
    OllamaInferenceFailureKind.MODEL_CAPABILITY_MISMATCH: (
        LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH
    ),
    OllamaInferenceFailureKind.TIMEOUT: (
        LayoutAnnotationModelInvocationFailureKind.TRANSPORT
    ),
    OllamaInferenceFailureKind.RESPONSE_LIMIT: (
        LayoutAnnotationModelInvocationFailureKind.RESPONSE_LIMIT
    ),
    OllamaInferenceFailureKind.HTTP_ERROR: (
        LayoutAnnotationModelInvocationFailureKind.PROVIDER_PROTOCOL
    ),
    OllamaInferenceFailureKind.TRANSPORT_ERROR: (
        LayoutAnnotationModelInvocationFailureKind.TRANSPORT
    ),
    OllamaInferenceFailureKind.PROTOCOL_ERROR: (
        LayoutAnnotationModelInvocationFailureKind.PROVIDER_PROTOCOL
    ),
    OllamaInferenceFailureKind.MALFORMED_RESPONSE: (
        LayoutAnnotationModelInvocationFailureKind.PROVIDER_PROTOCOL
    ),
    OllamaInferenceFailureKind.OUTPUT_LIMIT: (
        LayoutAnnotationModelInvocationFailureKind.RESPONSE_LIMIT
    ),
}


class OllamaLayoutAnnotator(LayoutAnnotationModelActionizer):
    """Resolve exact page pixels and invoke one verified Ollama model."""

    __slots__ = (
        "endpoint",
        "_image_byte_resolver",
        "_transport",
        "context_tokens",
        "output_tokens",
        "max_request_bytes",
        "max_metadata_response_bytes",
        "connect_timeout_seconds",
        "read_timeout_seconds",
    )

    def __init__(
        self,
        *,
        endpoint: str,
        image_byte_resolver: OllamaLayoutAnnotationImageByteResolver,
        transport: OllamaTransport | None = None,
        context_tokens: int = 8_192,
        output_tokens: int = 2_048,
        max_request_bytes: int = 48_000_000,
        max_metadata_response_bytes: int = 2_000_000,
        connect_timeout_seconds: float = 5.0,
        read_timeout_seconds: float = 120.0,
    ) -> None:
        if not callable(image_byte_resolver):
            raise TypeError("image_byte_resolver must be callable")
        if (
            transport is not None
            and not isinstance(transport, OllamaTransport)
            and not callable(getattr(transport, "request", None))
        ):
            raise TypeError("transport must implement OllamaTransport")
        self.endpoint = normalize_ollama_endpoint(endpoint)
        self._image_byte_resolver = image_byte_resolver
        self._transport = transport
        self.context_tokens = context_tokens
        self.output_tokens = output_tokens
        self.max_request_bytes = max_request_bytes
        self.max_metadata_response_bytes = max_metadata_response_bytes
        self.connect_timeout_seconds = connect_timeout_seconds
        self.read_timeout_seconds = read_timeout_seconds

    def action(
        self, *, request: LayoutAnnotationModelRequest
    ) -> LayoutAnnotationModelInvocationResult:
        """Execute one request without retries, parsing, or admission."""
        if type(request) is not LayoutAnnotationModelRequest:
            raise TypeError("request must be LayoutAnnotationModelRequest")
        request_document = request.document_bytes()
        resource_failure = self._resource_failure(request)
        if resource_failure is not None:
            return self._failed(
                request,
                request_document,
                LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH,
                resource_failure,
            )
        image_bytes, image_failure = self._resolve_image(request.image)
        if image_failure is not None or image_bytes is None:
            return self._failed(
                request,
                request_document,
                LayoutAnnotationModelInvocationFailureKind.INPUT_UNAVAILABLE,
                image_failure or "ollama.layout.image_unavailable",
            )

        configuration = OllamaInferenceConfiguration(
            endpoint=self.endpoint,
            model_name=request.resource.model_name,
            expected_model_digest=request.resource.model_sha256,
            expected_runtime_version=request.resource.runtime_version,
            required_capabilities=("vision",),
            options=OllamaGenerationOptions(
                temperature=request.configuration.temperature,
                seed=request.configuration.seed,
                context_tokens=self.context_tokens,
                output_tokens=self.output_tokens,
            ),
            limits=OllamaInferenceLimits(
                max_request_bytes=self.max_request_bytes,
                max_metadata_response_bytes=self.max_metadata_response_bytes,
                max_response_bytes=(
                    request.configuration.maximum_response_bytes
                ),
            ),
            connect_timeout_seconds=self.connect_timeout_seconds,
            read_timeout_seconds=self.read_timeout_seconds,
        )
        provider_request = OllamaInferenceRequest.create(
            messages=(
                OllamaChatMessage(
                    role="user",
                    content=request.prompt.text,
                    images=(base64.b64encode(image_bytes).decode("ascii"),),
                ),
            ),
            response_format=request.prompt.response_schema(),
        )
        provider_result = OllamaInferenceClient(
            configuration=configuration,
            transport=self._transport,
        ).infer(provider_request)
        if provider_result.status is OllamaInferenceStatus.COMPLETE:
            if provider_result.assistant_content is None:
                raise RuntimeError(
                    "complete Ollama inference omitted assistant content"
                )
            return LayoutAnnotationModelInvocationResult(
                request=request,
                status=LayoutAnnotationModelInvocationStatus.COMPLETE,
                request_document_bytes=request_document,
                raw_response_bytes=provider_result.assistant_content.encode(
                    "utf-8", errors="strict"
                ),
                failure_kind=None,
                failure_code=None,
            )
        if provider_result.failure is None:
            raise RuntimeError("failed Ollama inference omitted its failure")
        return self._failed(
            request,
            request_document,
            _PROVIDER_FAILURE_KINDS[provider_result.failure.kind],
            provider_result.failure.code,
        )

    @staticmethod
    def _resource_failure(
        request: LayoutAnnotationModelRequest,
    ) -> str | None:
        if request.resource.provider_name != OLLAMA_BACKEND_NAME:
            return "ollama.layout.provider_name_mismatch"
        if request.resource.runtime_name != OLLAMA_BACKEND_NAME:
            return "ollama.layout.runtime_name_mismatch"
        return None

    def _resolve_image(
        self, reference: ManagedArtifactReference
    ) -> tuple[bytes | None, str | None]:
        if reference.media_type not in _IMAGE_MEDIA_TYPES:
            return None, "ollama.layout.image_media_type"
        try:
            content = self._image_byte_resolver(reference)
        except OSError:
            return None, "ollama.layout.image_unavailable"
        if content is None:
            return None, "ollama.layout.image_unavailable"
        if not isinstance(content, bytes):
            return None, "ollama.layout.image_type"
        if len(content) != reference.byte_length:
            return None, "ollama.layout.image_length_mismatch"
        if SHA256Fingerprinter.fingerprint(content=content) != reference.sha256:
            return None, "ollama.layout.image_digest_mismatch"
        return content, None

    @staticmethod
    def _failed(
        request: LayoutAnnotationModelRequest,
        request_document: bytes,
        failure_kind: LayoutAnnotationModelInvocationFailureKind,
        failure_code: str,
    ) -> LayoutAnnotationModelInvocationResult:
        return LayoutAnnotationModelInvocationResult(
            request=request,
            status=LayoutAnnotationModelInvocationStatus.FAILED,
            request_document_bytes=request_document,
            raw_response_bytes=None,
            failure_kind=failure_kind,
            failure_code=failure_code,
        )
