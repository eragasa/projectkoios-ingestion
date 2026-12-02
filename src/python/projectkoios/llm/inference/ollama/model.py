"""Stable public values for bounded Ollama inference."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import ClassVar

from .json import (
    OllamaJsonLimits,
    canonical_json_bytes,
    validate_untrusted_text,
)
from .transport import (
    OllamaConfigurationError,
    OllamaTransportError,
    OllamaTransportFailureKind,
    normalize_ollama_endpoint,
)

OLLAMA_INFERENCE_API_VERSION = "1.0"
OLLAMA_BACKEND_NAME = "ollama"
_HARD_MAX_MODEL_NAME_BYTES = 512
_HARD_MAX_TIMEOUT_SECONDS = 300.0
_HARD_MAX_REQUEST_BYTES = 100_000_000
_HARD_MAX_RESPONSE_BYTES = 16_000_000


def sha256_bytes(value: bytes) -> str:
    """Return a canonical lowercase SHA-256 digest."""
    if not isinstance(value, bytes):
        raise TypeError("SHA-256 input must be immutable bytes")
    return hashlib.sha256(value).hexdigest()


def validate_model_digest(value: str) -> str:
    """Return one canonical bare SHA-256 model digest."""
    if not isinstance(value, str):
        raise TypeError("model digest must be a string")
    digest = value.removeprefix("sha256:")
    if len(digest) != 64 or any(
        character not in "0123456789abcdef" for character in digest
    ):
        raise OllamaConfigurationError(
            "model digest must be a canonical SHA-256 digest"
        )
    return digest


def _require_canonical_sha256(value: str, name: str) -> None:
    if validate_model_digest(value) != value:
        raise ValueError(f"{name} must be a bare lowercase SHA-256 digest")


def validate_version(value: str) -> str:
    """Return a bounded control-free runtime version."""
    validate_untrusted_text(
        context="Ollama runtime version",
        value=value,
        maximum_bytes=128,
        allow_line_controls=False,
    )
    if not value or any(character.isspace() for character in value):
        raise OllamaConfigurationError(
            "Ollama runtime version must be nonempty and contain no whitespace"
        )
    return value


@dataclass(frozen=True, slots=True)
class OllamaGenerationOptions:
    """Versioned bounded generation options passed to Ollama."""

    CONTRACT_NAME: ClassVar[str] = "ollama-generation-options"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    temperature: float = 0.0
    seed: int = 0
    context_tokens: int = 8_192
    output_tokens: int = 2_048
    keep_alive: str = "0"

    def __post_init__(self) -> None:
        if isinstance(self.temperature, bool) or not isinstance(
            self.temperature, int | float
        ):
            raise OllamaConfigurationError("temperature must be numeric")
        if not 0.0 <= float(self.temperature) <= 2.0:
            raise OllamaConfigurationError(
                "temperature must be between 0 and 2"
            )
        for name, value, maximum in (
            ("seed", self.seed, 2**63 - 1),
            ("context_tokens", self.context_tokens, 1_000_000),
            ("output_tokens", self.output_tokens, 100_000),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < (0 if name == "seed" else 1)
                or value > maximum
            ):
                raise OllamaConfigurationError(
                    f"{name} is outside its supported bound"
                )
        if self.keep_alive != "0":
            raise OllamaConfigurationError(
                "keep_alive must be '0' for bounded inference"
            )

    def as_ollama_json(self) -> dict[str, int | float]:
        """Return the exact Ollama options object."""
        return {
            "temperature": float(self.temperature),
            "seed": self.seed,
            "num_ctx": self.context_tokens,
            "num_predict": self.output_tokens,
        }


OllamaRequestOptions = OllamaGenerationOptions


@dataclass(frozen=True, slots=True)
class OllamaInferenceLimits:
    """Configured bounds below immutable implementation maxima."""

    max_request_bytes: int = 48_000_000
    max_metadata_response_bytes: int = 2_000_000
    max_response_bytes: int = 8_000_000
    json: OllamaJsonLimits = OllamaJsonLimits()

    def __post_init__(self) -> None:
        for name, value, maximum in (
            (
                "max_request_bytes",
                self.max_request_bytes,
                _HARD_MAX_REQUEST_BYTES,
            ),
            (
                "max_metadata_response_bytes",
                self.max_metadata_response_bytes,
                _HARD_MAX_RESPONSE_BYTES,
            ),
            (
                "max_response_bytes",
                self.max_response_bytes,
                _HARD_MAX_RESPONSE_BYTES,
            ),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= maximum
            ):
                raise OllamaConfigurationError(
                    f"{name} must be positive and no greater than {maximum}"
                )
        if not isinstance(self.json, OllamaJsonLimits):
            raise TypeError("json must be OllamaJsonLimits")


@dataclass(frozen=True, slots=True)
class OllamaInferenceConfiguration:
    """Complete stable public configuration for one Ollama boundary."""

    CONTRACT_NAME: ClassVar[str] = "ollama-inference-configuration"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    endpoint: str
    model_name: str
    expected_model_digest: str
    expected_runtime_version: str
    required_capabilities: tuple[str, ...] = ()
    options: OllamaGenerationOptions = OllamaGenerationOptions()
    limits: OllamaInferenceLimits = OllamaInferenceLimits()
    connect_timeout_seconds: float = 5.0
    read_timeout_seconds: float = 120.0

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "endpoint", normalize_ollama_endpoint(self.endpoint)
        )
        validate_untrusted_text(
            context="Ollama model name",
            value=self.model_name,
            maximum_bytes=_HARD_MAX_MODEL_NAME_BYTES,
            allow_line_controls=False,
        )
        if not self.model_name or any(
            character.isspace() for character in self.model_name
        ):
            raise OllamaConfigurationError(
                "model_name must be nonempty and contain no whitespace"
            )
        object.__setattr__(
            self,
            "expected_model_digest",
            validate_model_digest(self.expected_model_digest),
        )
        object.__setattr__(
            self,
            "expected_runtime_version",
            validate_version(self.expected_runtime_version),
        )
        if (
            not isinstance(self.required_capabilities, tuple)
            or any(
                not isinstance(value, str) or not value
                for value in self.required_capabilities
            )
            or self.required_capabilities
            != tuple(sorted(set(self.required_capabilities)))
        ):
            raise OllamaConfigurationError(
                "required_capabilities must be a sorted unique tuple"
            )
        for value in self.required_capabilities:
            validate_untrusted_text(
                context="Ollama capability",
                value=value,
                maximum_bytes=256,
                allow_line_controls=False,
            )
        if not isinstance(self.options, OllamaGenerationOptions):
            raise TypeError("options must be OllamaGenerationOptions")
        if not isinstance(self.limits, OllamaInferenceLimits):
            raise TypeError("limits must be OllamaInferenceLimits")
        for name in ("connect_timeout_seconds", "read_timeout_seconds"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int | float)
                or not 0 < float(value) <= _HARD_MAX_TIMEOUT_SECONDS
            ):
                raise OllamaConfigurationError(
                    f"{name} must be positive and no greater than "
                    f"{_HARD_MAX_TIMEOUT_SECONDS}"
                )

    @property
    def configuration_digest(self) -> str:
        """Return a public stable configuration digest."""
        material = {
            "contract_version": self.CONTRACT_VERSION,
            "endpoint": self.endpoint,
            "model_name": self.model_name,
            "expected_model_digest": self.expected_model_digest,
            "expected_runtime_version": self.expected_runtime_version,
            "required_capabilities": list(self.required_capabilities),
            "options": self.options.as_ollama_json(),
            "keep_alive": self.options.keep_alive,
            "limits": {
                "max_request_bytes": self.limits.max_request_bytes,
                "max_metadata_response_bytes": (
                    self.limits.max_metadata_response_bytes
                ),
                "max_response_bytes": self.limits.max_response_bytes,
                "json": {
                    "maximum_depth": self.limits.json.maximum_depth,
                    "maximum_items": self.limits.json.maximum_items,
                    "maximum_string_bytes": (
                        self.limits.json.maximum_string_bytes
                    ),
                    "maximum_total_string_bytes": (
                        self.limits.json.maximum_total_string_bytes
                    ),
                    "maximum_number_characters": (
                        self.limits.json.maximum_number_characters
                    ),
                },
            },
            "connect_timeout_seconds": float(self.connect_timeout_seconds),
            "read_timeout_seconds": float(self.read_timeout_seconds),
        }
        return sha256_bytes(canonical_json_bytes(material))


@dataclass(frozen=True, slots=True)
class OllamaChatMessage:
    """One immutable chat message with already encoded image payloads."""

    role: str
    content: str
    images: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.role not in ("system", "user", "assistant"):
            raise ValueError("unsupported Ollama chat role")
        validate_untrusted_text(
            context="Ollama chat content",
            value=self.content,
            maximum_bytes=_HARD_MAX_REQUEST_BYTES,
            allow_line_controls=True,
        )
        if not isinstance(self.images, tuple) or any(
            not isinstance(value, str) or not value for value in self.images
        ):
            raise TypeError("images must be an immutable tuple of strings")
        for value in self.images:
            try:
                value.encode("ascii", errors="strict")
            except UnicodeError as error:
                raise ValueError("encoded images must be ASCII") from error

    def as_ollama_json(self) -> dict[str, object]:
        """Return the exact message object without adding empty image arrays."""
        value: dict[str, object] = {
            "role": self.role,
            "content": self.content,
        }
        if self.images:
            value["images"] = list(self.images)
        return value


@dataclass(frozen=True, slots=True)
class OllamaInferenceRequest:
    """One provider request independent of application-domain result types."""

    CONTRACT_NAME: ClassVar[str] = "ollama-inference-request"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    messages: tuple[OllamaChatMessage, ...]
    response_format_json: bytes | None
    request_id: str = field(init=False)

    @classmethod
    def create(
        cls,
        *,
        messages: tuple[OllamaChatMessage, ...],
        response_format: object | None = None,
    ) -> OllamaInferenceRequest:
        encoded = (
            None
            if response_format is None
            else canonical_json_bytes(response_format)
        )
        return cls(messages=messages, response_format_json=encoded)

    def __post_init__(self) -> None:
        if not isinstance(self.messages, tuple) or not self.messages:
            raise ValueError("messages must be a nonempty immutable tuple")
        if any(
            not isinstance(value, OllamaChatMessage) for value in self.messages
        ):
            raise TypeError("messages contain an unsupported value")
        if self.response_format_json is not None:
            if not isinstance(self.response_format_json, bytes):
                raise TypeError("response_format_json must be bytes or None")
            try:
                decoded = json.loads(self.response_format_json)
            except (UnicodeError, json.JSONDecodeError) as error:
                raise ValueError(
                    "response format must be canonical JSON"
                ) from error
            if canonical_json_bytes(decoded) != self.response_format_json:
                raise ValueError("response format JSON is not canonical")
        material = {
            "contract_version": self.CONTRACT_VERSION,
            "messages": [value.as_ollama_json() for value in self.messages],
            "response_format_sha256": (
                None
                if self.response_format_json is None
                else sha256_bytes(self.response_format_json)
            ),
        }
        object.__setattr__(
            self, "request_id", sha256_bytes(canonical_json_bytes(material))
        )

    def response_format(self) -> object | None:
        """Return a fresh JSON value for the configured response format."""
        if self.response_format_json is None:
            return None
        return json.loads(self.response_format_json)


class OllamaMetadataStage(StrEnum):
    PREFLIGHT_VERSION = "preflight_version"
    PREFLIGHT_TAGS = "preflight_tags"
    PREFLIGHT_SHOW = "preflight_show"
    POSTFLIGHT_TAGS = "postflight_tags"


@dataclass(frozen=True, slots=True)
class OllamaMetadataResponseIdentity:
    """Content identity for one exact metadata response body."""

    CONTRACT_NAME: ClassVar[str] = "ollama-metadata-response-identity"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    stage: OllamaMetadataStage
    path: str
    http_body_sha256: str
    http_body_byte_length: int

    def __post_init__(self) -> None:
        if not isinstance(self.stage, OllamaMetadataStage):
            raise TypeError("stage must be OllamaMetadataStage")
        expected_path = {
            OllamaMetadataStage.PREFLIGHT_VERSION: "/api/version",
            OllamaMetadataStage.PREFLIGHT_TAGS: "/api/tags",
            OllamaMetadataStage.PREFLIGHT_SHOW: "/api/show",
            OllamaMetadataStage.POSTFLIGHT_TAGS: "/api/tags",
        }[self.stage]
        if self.path != expected_path:
            raise ValueError("metadata stage and path do not agree")
        _require_canonical_sha256(
            self.http_body_sha256, "metadata response identity"
        )
        if (
            isinstance(self.http_body_byte_length, bool)
            or not isinstance(self.http_body_byte_length, int)
            or self.http_body_byte_length < 0
        ):
            raise ValueError("metadata response length must be non-negative")


class OllamaModelVerificationStatus(StrEnum):
    EXPECTED_DIGEST_VERIFIED_BEFORE_AND_AFTER = (
        "expected_digest_verified_before_and_after"
    )


@dataclass(frozen=True, slots=True)
class OllamaModelVerification:
    """Runtime, digest, and capability evidence around one inference call."""

    CONTRACT_NAME: ClassVar[str] = "ollama-model-verification"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    runtime_version: str
    model_name: str
    expected_model_digest: str
    preflight_observed_digest: str
    postflight_observed_digest: str
    advertised_capabilities: tuple[str, ...]
    status: OllamaModelVerificationStatus
    limitation: str = "non_atomic_tag_to_chat_binding"

    def __post_init__(self) -> None:
        validate_version(self.runtime_version)
        validate_untrusted_text(
            context="Ollama model name",
            value=self.model_name,
            maximum_bytes=_HARD_MAX_MODEL_NAME_BYTES,
            allow_line_controls=False,
        )
        expected = validate_model_digest(self.expected_model_digest)
        _require_canonical_sha256(
            self.expected_model_digest, "expected model digest"
        )
        _require_canonical_sha256(
            self.preflight_observed_digest, "preflight model digest"
        )
        _require_canonical_sha256(
            self.postflight_observed_digest, "postflight model digest"
        )
        if (
            self.preflight_observed_digest != expected
            or self.postflight_observed_digest != expected
        ):
            raise ValueError(
                "observed model digests must match expected digest"
            )
        if self.advertised_capabilities != tuple(
            sorted(set(self.advertised_capabilities))
        ):
            raise ValueError(
                "advertised capabilities must be sorted and unique"
            )
        if self.status is not (
            OllamaModelVerificationStatus.EXPECTED_DIGEST_VERIFIED_BEFORE_AND_AFTER
        ):
            raise ValueError("unsupported model verification status")
        if self.limitation != "non_atomic_tag_to_chat_binding":
            raise ValueError(
                "model verification limitation must remain explicit"
            )


@dataclass(frozen=True, slots=True)
class OllamaRawResponseIdentity:
    """SHA-256 and byte-length identity for raw and assistant responses."""

    CONTRACT_NAME: ClassVar[str] = "ollama-raw-response-identity"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    http_body_sha256: str
    http_body_byte_length: int
    assistant_content_sha256: str | None
    assistant_content_utf8_byte_length: int | None

    def __post_init__(self) -> None:
        _require_canonical_sha256(
            self.http_body_sha256, "raw response identity"
        )
        if (
            isinstance(self.http_body_byte_length, bool)
            or not isinstance(self.http_body_byte_length, int)
            or self.http_body_byte_length < 0
        ):
            raise ValueError("raw response length must be non-negative")
        if (self.assistant_content_sha256 is None) != (
            self.assistant_content_utf8_byte_length is None
        ):
            raise ValueError("assistant content identity must be all-or-none")
        if self.assistant_content_sha256 is not None:
            _require_canonical_sha256(
                self.assistant_content_sha256,
                "assistant content identity",
            )
            length = self.assistant_content_utf8_byte_length
            if (
                isinstance(length, bool)
                or not isinstance(length, int)
                or length < 0
            ):
                raise ValueError(
                    "assistant content length must be non-negative"
                )


class OllamaInferenceFailureKind(StrEnum):
    INPUT_LIMIT = "input_limit"
    MODEL_MISSING = "model_missing"
    RUNTIME_VERSION_MISMATCH = "runtime_version_mismatch"
    MODEL_DIGEST_MISMATCH = "model_digest_mismatch"
    MODEL_CAPABILITY_MISMATCH = "model_capability_mismatch"
    TIMEOUT = "timeout"
    RESPONSE_LIMIT = "response_limit"
    HTTP_ERROR = "http_error"
    TRANSPORT_ERROR = "transport_error"
    PROTOCOL_ERROR = "protocol_error"
    MALFORMED_RESPONSE = "malformed_response"
    OUTPUT_LIMIT = "output_limit"


@dataclass(frozen=True, slots=True)
class OllamaInferenceFailure:
    """Provider-boundary failure independent of application result types."""

    kind: OllamaInferenceFailureKind
    code: str
    message: str
    retryable: bool

    @classmethod
    def from_transport(
        cls, error: OllamaTransportError, stage: str
    ) -> OllamaInferenceFailure:
        mapping = {
            OllamaTransportFailureKind.TIMEOUT: (
                OllamaInferenceFailureKind.TIMEOUT,
                True,
            ),
            OllamaTransportFailureKind.RESPONSE_LIMIT: (
                OllamaInferenceFailureKind.RESPONSE_LIMIT,
                False,
            ),
            OllamaTransportFailureKind.NETWORK: (
                OllamaInferenceFailureKind.TRANSPORT_ERROR,
                True,
            ),
            OllamaTransportFailureKind.PROTOCOL: (
                OllamaInferenceFailureKind.PROTOCOL_ERROR,
                False,
            ),
        }
        kind, retryable = mapping[error.kind]
        return cls(
            kind=kind,
            code=f"ollama.{stage}.{error.kind.value}",
            message=str(error),
            retryable=retryable,
        )

    def __post_init__(self) -> None:
        if not isinstance(self.kind, OllamaInferenceFailureKind):
            raise TypeError("kind must be OllamaInferenceFailureKind")
        for name, value, maximum in (
            ("failure code", self.code, 256),
            ("failure message", self.message, 2_048),
        ):
            validate_untrusted_text(
                context=name,
                value=value,
                maximum_bytes=maximum,
                allow_line_controls=False,
            )
        if not isinstance(self.retryable, bool):
            raise TypeError("retryable must be a boolean")


class OllamaInferenceStatus(StrEnum):
    COMPLETE = "complete"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class OllamaInferenceResult:
    """Complete or failed provider result with exact metadata evidence."""

    CONTRACT_NAME: ClassVar[str] = "ollama-inference-result"
    CONTRACT_VERSION: ClassVar[str] = OLLAMA_INFERENCE_API_VERSION

    request_id: str
    status: OllamaInferenceStatus
    metadata_responses: tuple[OllamaMetadataResponseIdentity, ...]
    model_verification: OllamaModelVerification | None
    raw_response: OllamaRawResponseIdentity | None
    assistant_content: str | None
    failure: OllamaInferenceFailure | None
    result_id: str = field(init=False)

    def __post_init__(self) -> None:
        _require_canonical_sha256(self.request_id, "inference request ID")
        if not isinstance(self.status, OllamaInferenceStatus):
            raise TypeError("status must be OllamaInferenceStatus")
        if not isinstance(self.metadata_responses, tuple) or any(
            not isinstance(value, OllamaMetadataResponseIdentity)
            for value in self.metadata_responses
        ):
            raise TypeError("metadata_responses contain an invalid value")
        stages = tuple(value.stage for value in self.metadata_responses)
        full = (
            OllamaMetadataStage.PREFLIGHT_VERSION,
            OllamaMetadataStage.PREFLIGHT_TAGS,
            OllamaMetadataStage.PREFLIGHT_SHOW,
            OllamaMetadataStage.POSTFLIGHT_TAGS,
        )
        if stages != full[: len(stages)]:
            raise ValueError("metadata response stages are not canonical")
        if self.status is OllamaInferenceStatus.COMPLETE:
            if (
                self.model_verification is None
                or self.raw_response is None
                or self.assistant_content is None
                or self.failure is not None
                or stages != full
            ):
                raise ValueError("complete inference result is incomplete")
        elif self.failure is None or self.assistant_content is not None:
            raise ValueError("failed inference result has inconsistent fields")
        material = {
            "contract_version": self.CONTRACT_VERSION,
            "request_id": self.request_id,
            "status": self.status.value,
            "metadata_responses": [
                {
                    "stage": value.stage.value,
                    "path": value.path,
                    "sha256": value.http_body_sha256,
                    "byte_length": value.http_body_byte_length,
                }
                for value in self.metadata_responses
            ],
            "model_verification": (
                None
                if self.model_verification is None
                else {
                    "runtime_version": self.model_verification.runtime_version,
                    "model_name": self.model_verification.model_name,
                    "expected_model_digest": (
                        self.model_verification.expected_model_digest
                    ),
                    "preflight_observed_digest": (
                        self.model_verification.preflight_observed_digest
                    ),
                    "postflight_observed_digest": (
                        self.model_verification.postflight_observed_digest
                    ),
                    "advertised_capabilities": list(
                        self.model_verification.advertised_capabilities
                    ),
                    "status": self.model_verification.status.value,
                    "limitation": self.model_verification.limitation,
                }
            ),
            "raw_response": (
                None
                if self.raw_response is None
                else {
                    "http_body_sha256": self.raw_response.http_body_sha256,
                    "http_body_byte_length": (
                        self.raw_response.http_body_byte_length
                    ),
                    "assistant_content_sha256": (
                        self.raw_response.assistant_content_sha256
                    ),
                    "assistant_content_utf8_byte_length": (
                        self.raw_response.assistant_content_utf8_byte_length
                    ),
                }
            ),
            "assistant_content_sha256": (
                None
                if self.assistant_content is None
                else sha256_bytes(self.assistant_content.encode("utf-8"))
            ),
            "failure": (
                None
                if self.failure is None
                else {
                    "kind": self.failure.kind.value,
                    "code": self.failure.code,
                    "message": self.failure.message,
                    "retryable": self.failure.retryable,
                }
            ),
        }
        object.__setattr__(
            self, "result_id", sha256_bytes(canonical_json_bytes(material))
        )
