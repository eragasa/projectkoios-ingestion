"""Composable bounded Ollama inference client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .json import (
    OllamaJsonError,
    canonical_json_bytes,
    parse_strict_json_object,
    validate_untrusted_text,
)
from .model import (
    OllamaInferenceConfiguration,
    OllamaInferenceFailure,
    OllamaInferenceFailureKind,
    OllamaInferenceRequest,
    OllamaInferenceResult,
    OllamaInferenceStatus,
    OllamaMetadataResponseIdentity,
    OllamaMetadataStage,
    OllamaModelVerification,
    OllamaModelVerificationStatus,
    OllamaRawResponseIdentity,
    sha256_bytes,
    validate_model_digest,
)
from .transport import (
    LoopbackOllamaHttpTransport,
    OllamaHttpResponse,
    OllamaTransport,
    OllamaTransportError,
    OllamaTransportFailureKind,
)


@dataclass(frozen=True, slots=True)
class _Preflight:
    runtime_version: str
    observed_digest: str
    advertised_capabilities: tuple[str, ...]


class OllamaInferenceClient:
    """Preflight, invoke, postflight, and verify one bounded inference."""

    __slots__ = ("configuration", "_transport")

    def __init__(
        self,
        *,
        configuration: OllamaInferenceConfiguration,
        transport: OllamaTransport | None = None,
    ) -> None:
        if not isinstance(configuration, OllamaInferenceConfiguration):
            raise TypeError(
                "configuration must be OllamaInferenceConfiguration"
            )
        selected = transport or LoopbackOllamaHttpTransport()
        if not isinstance(selected, OllamaTransport) and not callable(
            getattr(selected, "request", None)
        ):
            raise TypeError("transport must implement OllamaTransport")
        self.configuration = configuration
        self._transport = selected

    @property
    def transport(self) -> OllamaTransport:
        """Return the injected transport seam."""
        return self._transport

    def infer(self, request: OllamaInferenceRequest) -> OllamaInferenceResult:
        """Execute one request without retries or domain-specific adaptation."""
        if not isinstance(request, OllamaInferenceRequest):
            raise TypeError("request must be OllamaInferenceRequest")
        metadata: list[OllamaMetadataResponseIdentity] = []
        preflight, failure = self._preflight(metadata)
        if failure is not None or preflight is None:
            return self._failed(request, metadata, failure)

        body = self._chat_body(request)
        if len(body) > self.configuration.limits.max_request_bytes:
            return self._failed(
                request,
                metadata,
                OllamaInferenceFailure(
                    kind=OllamaInferenceFailureKind.INPUT_LIMIT,
                    code="ollama.input.request_bytes",
                    message="Ollama request exceeds the configured byte limit",
                    retryable=False,
                ),
            )
        try:
            response = self._request(
                method="POST",
                path="/api/chat",
                body=body,
                max_response_bytes=self.configuration.limits.max_response_bytes,
            )
        except OllamaTransportError as error:
            return self._failed(
                request,
                metadata,
                OllamaInferenceFailure.from_transport(error, "chat"),
            )
        raw_response = self._raw_identity(response, assistant_content=None)
        postflight_digest, failure = self._postflight(metadata)
        if failure is not None or postflight_digest is None:
            return self._failed(
                request,
                metadata,
                failure,
                raw_response=raw_response,
            )
        verification = OllamaModelVerification(
            runtime_version=preflight.runtime_version,
            model_name=self.configuration.model_name,
            expected_model_digest=self.configuration.expected_model_digest,
            preflight_observed_digest=preflight.observed_digest,
            postflight_observed_digest=postflight_digest,
            advertised_capabilities=preflight.advertised_capabilities,
            status=(
                OllamaModelVerificationStatus.EXPECTED_DIGEST_VERIFIED_BEFORE_AND_AFTER
            ),
        )
        failure = self._http_failure(response, "chat")
        if failure is not None:
            return self._failed(
                request,
                metadata,
                failure,
                verification=verification,
                raw_response=raw_response,
            )
        try:
            value = parse_strict_json_object(
                response.body,
                context="ollama.chat.response",
                limits=self.configuration.limits.json,
            )
            assistant_content = self._assistant_content(value)
        except OllamaJsonError as error:
            return self._failed(
                request,
                metadata,
                self._json_failure(error),
                verification=verification,
                raw_response=raw_response,
            )
        raw_response = self._raw_identity(
            response,
            assistant_content=assistant_content,
        )
        if value["done_reason"] == "length":
            return self._failed(
                request,
                metadata,
                OllamaInferenceFailure(
                    kind=OllamaInferenceFailureKind.OUTPUT_LIMIT,
                    code="ollama.chat.output_limit",
                    message=(
                        "Ollama exhausted the configured output token budget"
                    ),
                    retryable=False,
                ),
                verification=verification,
                raw_response=raw_response,
            )
        return OllamaInferenceResult(
            request_id=request.request_id,
            status=OllamaInferenceStatus.COMPLETE,
            metadata_responses=tuple(metadata),
            model_verification=verification,
            raw_response=raw_response,
            assistant_content=assistant_content,
            failure=None,
        )

    def _preflight(
        self,
        metadata: list[OllamaMetadataResponseIdentity],
    ) -> tuple[_Preflight | None, OllamaInferenceFailure | None]:
        response, failure = self._metadata_request(
            stage=OllamaMetadataStage.PREFLIGHT_VERSION,
            method="GET",
            path="/api/version",
            body=None,
            metadata=metadata,
        )
        if failure is not None or response is None:
            return None, failure
        try:
            value = parse_strict_json_object(
                response.body,
                context="ollama.preflight.version",
                limits=self.configuration.limits.json,
            )
            self._require_keys(value, {"version"}, "ollama.preflight.version")
            runtime_version = value["version"]
            validate_untrusted_text(
                context="ollama.preflight.version",
                value=runtime_version,
                maximum_bytes=128,
                allow_line_controls=False,
            )
        except (OllamaJsonError, KeyError, TypeError) as error:
            return None, self._metadata_parse_failure(error, "version")
        if runtime_version != self.configuration.expected_runtime_version:
            return None, OllamaInferenceFailure(
                kind=OllamaInferenceFailureKind.RUNTIME_VERSION_MISMATCH,
                code="ollama.preflight.version_mismatch",
                message="Ollama runtime version does not match configuration",
                retryable=False,
            )

        response, failure = self._metadata_request(
            stage=OllamaMetadataStage.PREFLIGHT_TAGS,
            method="GET",
            path="/api/tags",
            body=None,
            metadata=metadata,
        )
        if failure is not None or response is None:
            return None, failure
        observed_digest, failure = self._model_digest_from_tags(response.body)
        if failure is not None or observed_digest is None:
            return None, failure
        if observed_digest != self.configuration.expected_model_digest:
            return None, OllamaInferenceFailure(
                kind=OllamaInferenceFailureKind.MODEL_DIGEST_MISMATCH,
                code="ollama.preflight.model_digest_mismatch",
                message="Ollama model digest does not match configuration",
                retryable=False,
            )

        show_body = canonical_json_bytes(
            {"model": self.configuration.model_name, "verbose": False}
        )
        response, failure = self._metadata_request(
            stage=OllamaMetadataStage.PREFLIGHT_SHOW,
            method="POST",
            path="/api/show",
            body=show_body,
            metadata=metadata,
        )
        if failure is not None or response is None:
            return None, failure
        try:
            value = parse_strict_json_object(
                response.body,
                context="ollama.preflight.show",
                limits=self.configuration.limits.json,
            )
            capabilities = value.get("capabilities")
            if not isinstance(capabilities, list) or any(
                not isinstance(item, str) or not item for item in capabilities
            ):
                raise OllamaJsonError(
                    "ollama.preflight.show.capabilities",
                    "ollama.preflight.show capabilities are malformed",
                )
            if len(set(capabilities)) != len(capabilities):
                raise OllamaJsonError(
                    "ollama.preflight.show.duplicate_capability",
                    "ollama.preflight.show capabilities contain duplicates",
                )
            advertised = tuple(sorted(capabilities))
            if not set(self.configuration.required_capabilities).issubset(
                advertised
            ):
                return None, OllamaInferenceFailure(
                    kind=OllamaInferenceFailureKind.MODEL_CAPABILITY_MISMATCH,
                    code="ollama.preflight.model_capability_mismatch",
                    message=(
                        "Ollama model does not advertise required capabilities"
                    ),
                    retryable=False,
                )
        except OllamaJsonError as error:
            return None, self._json_failure(error)
        return (
            _Preflight(
                runtime_version=runtime_version,
                observed_digest=observed_digest,
                advertised_capabilities=advertised,
            ),
            None,
        )

    def _postflight(
        self,
        metadata: list[OllamaMetadataResponseIdentity],
    ) -> tuple[str | None, OllamaInferenceFailure | None]:
        response, failure = self._metadata_request(
            stage=OllamaMetadataStage.POSTFLIGHT_TAGS,
            method="GET",
            path="/api/tags",
            body=None,
            metadata=metadata,
        )
        if failure is not None or response is None:
            return None, failure
        observed_digest, failure = self._model_digest_from_tags(response.body)
        if failure is not None or observed_digest is None:
            return None, failure
        if observed_digest != self.configuration.expected_model_digest:
            return None, OllamaInferenceFailure(
                kind=OllamaInferenceFailureKind.MODEL_DIGEST_MISMATCH,
                code="ollama.postflight.model_digest_mismatch",
                message="Ollama model digest changed across inference",
                retryable=False,
            )
        return observed_digest, None

    def _metadata_request(
        self,
        *,
        stage: OllamaMetadataStage,
        method: str,
        path: str,
        body: bytes | None,
        metadata: list[OllamaMetadataResponseIdentity],
    ) -> tuple[OllamaHttpResponse | None, OllamaInferenceFailure | None]:
        try:
            response = self._request(
                method=method,
                path=path,
                body=body,
                max_response_bytes=(
                    self.configuration.limits.max_metadata_response_bytes
                ),
            )
        except OllamaTransportError as error:
            return None, OllamaInferenceFailure.from_transport(
                error, stage.value
            )
        metadata.append(
            OllamaMetadataResponseIdentity(
                stage=stage,
                path=path,
                http_body_sha256=sha256_bytes(response.body),
                http_body_byte_length=len(response.body),
            )
        )
        failure = self._http_failure(response, stage.value)
        if failure is not None:
            return None, failure
        return response, None

    def _model_digest_from_tags(
        self, body: bytes
    ) -> tuple[str | None, OllamaInferenceFailure | None]:
        try:
            value = parse_strict_json_object(
                body,
                context="ollama.tags",
                limits=self.configuration.limits.json,
            )
            self._require_keys(value, {"models"}, "ollama.tags")
            models = value["models"]
            if not isinstance(models, list):
                raise OllamaJsonError(
                    "ollama.tags.models", "ollama.tags models must be an array"
                )
            observed: list[str] = []
            for item in models:
                if not isinstance(item, dict):
                    raise OllamaJsonError(
                        "ollama.tags.model",
                        "ollama.tags model entries must be objects",
                    )
                name = item.get("name")
                model = item.get("model")
                if (
                    not isinstance(name, str)
                    or not isinstance(model, str)
                    or name != model
                ):
                    raise OllamaJsonError(
                        "ollama.tags.model.name_mismatch",
                        "ollama.tags model name fields disagree",
                    )
                if name == self.configuration.model_name:
                    digest = item.get("digest")
                    if not isinstance(digest, str):
                        raise OllamaJsonError(
                            "ollama.tags.model.digest",
                            "ollama.tags model digest is missing",
                        )
                    try:
                        observed.append(validate_model_digest(digest))
                    except (TypeError, ValueError) as error:
                        raise OllamaJsonError(
                            "ollama.tags.model.digest",
                            "ollama.tags model digest is malformed",
                        ) from error
            if not observed:
                return None, OllamaInferenceFailure(
                    kind=OllamaInferenceFailureKind.MODEL_MISSING,
                    code="ollama.preflight.model_missing",
                    message="configured Ollama model is not installed",
                    retryable=False,
                )
            if len(observed) != 1:
                raise OllamaJsonError(
                    "ollama.tags.model.duplicate",
                    "ollama.tags contains duplicate exact model entries",
                )
            return observed[0], None
        except OllamaJsonError as error:
            return None, self._json_failure(error)

    def _assistant_content(self, value: dict[str, Any]) -> str:
        required = {"model", "created_at", "message", "done", "done_reason"}
        optional_metrics = {
            "total_duration",
            "load_duration",
            "prompt_eval_count",
            "prompt_eval_cached_count",
            "prompt_eval_duration",
            "eval_count",
            "eval_duration",
        }
        if not required.issubset(value) or not set(value).issubset(
            required | optional_metrics
        ):
            raise OllamaJsonError(
                "ollama.chat.response.fields",
                "ollama.chat response has missing or unknown fields",
            )
        if value["model"] != self.configuration.model_name:
            raise OllamaJsonError(
                "ollama.chat.model_mismatch",
                "ollama.chat response model does not match request",
            )
        if value["done"] is not True:
            raise OllamaJsonError(
                "ollama.chat.not_done",
                "ollama.chat response is not a completed response",
            )
        if value["done_reason"] not in ("stop", "length"):
            raise OllamaJsonError(
                "ollama.chat.done_reason",
                "ollama.chat response has an unsupported done reason",
            )
        created_at = value["created_at"]
        validate_untrusted_text(
            context="ollama.chat.created_at",
            value=created_at,
            maximum_bytes=256,
            allow_line_controls=False,
        )
        if not created_at:
            raise OllamaJsonError(
                "ollama.chat.created_at",
                "ollama.chat response timestamp is empty",
            )
        for key in optional_metrics:
            if key in value and (
                isinstance(value[key], bool)
                or not isinstance(value[key], int)
                or value[key] < 0
            ):
                raise OllamaJsonError(
                    "ollama.chat.metric",
                    "ollama.chat response contains an invalid metric",
                )
        message = value["message"]
        if not isinstance(message, dict):
            raise OllamaJsonError(
                "ollama.chat.message", "ollama.chat message must be an object"
            )
        self._require_keys(message, {"role", "content"}, "ollama.chat.message")
        if message["role"] != "assistant":
            raise OllamaJsonError(
                "ollama.chat.role", "ollama.chat message role is not assistant"
            )
        content = message["content"]
        maximum = self.configuration.limits.json.maximum_string_bytes
        validate_untrusted_text(
            context="ollama.chat.content",
            value=content,
            maximum_bytes=maximum,
            allow_line_controls=True,
        )
        return content

    def _chat_body(self, request: OllamaInferenceRequest) -> bytes:
        value: dict[str, object] = {
            "model": self.configuration.model_name,
            "messages": [item.as_ollama_json() for item in request.messages],
            "stream": False,
            "think": False,
            "options": self.configuration.options.as_ollama_json(),
            "keep_alive": self.configuration.options.keep_alive,
        }
        response_format = request.response_format()
        if response_format is not None:
            value["format"] = response_format
        return canonical_json_bytes(value)

    def _request(
        self,
        *,
        method: str,
        path: str,
        body: bytes | None,
        max_response_bytes: int,
    ) -> OllamaHttpResponse:
        response = self._transport.request(
            endpoint=self.configuration.endpoint,
            method=method,
            path=path,
            body=body,
            connect_timeout_seconds=(
                self.configuration.connect_timeout_seconds
            ),
            read_timeout_seconds=self.configuration.read_timeout_seconds,
            max_response_bytes=max_response_bytes,
        )
        if not isinstance(response, OllamaHttpResponse):
            raise OllamaTransportError(
                kind=OllamaTransportFailureKind.PROTOCOL,
                message="Ollama transport returned an unsupported response",
            )
        if len(response.body) > max_response_bytes:
            raise OllamaTransportError(
                kind=OllamaTransportFailureKind.RESPONSE_LIMIT,
                message="Ollama transport returned an oversized response",
            )
        return response

    @staticmethod
    def _http_failure(
        response: OllamaHttpResponse, stage: str
    ) -> OllamaInferenceFailure | None:
        if response.status_code != 200:
            return OllamaInferenceFailure(
                kind=OllamaInferenceFailureKind.HTTP_ERROR,
                code=f"ollama.{stage}.http_error",
                message="Ollama returned an unexpected HTTP status",
                retryable=response.status_code >= 500,
            )
        if (
            response.content_type.split(";", 1)[0].strip().lower()
            != "application/json"
        ):
            return OllamaInferenceFailure(
                kind=OllamaInferenceFailureKind.PROTOCOL_ERROR,
                code=f"ollama.{stage}.content_type",
                message="Ollama returned a non-JSON response",
                retryable=False,
            )
        return None

    @staticmethod
    def _require_keys(
        value: dict[str, Any], allowed: set[str], context: str
    ) -> None:
        if set(value) != allowed:
            raise OllamaJsonError(
                f"{context}.fields",
                f"{context} has missing or unknown fields",
            )

    @staticmethod
    def _raw_identity(
        response: OllamaHttpResponse,
        *,
        assistant_content: str | None,
    ) -> OllamaRawResponseIdentity:
        encoded = (
            None
            if assistant_content is None
            else assistant_content.encode("utf-8")
        )
        return OllamaRawResponseIdentity(
            http_body_sha256=sha256_bytes(response.body),
            http_body_byte_length=len(response.body),
            assistant_content_sha256=(
                None if encoded is None else sha256_bytes(encoded)
            ),
            assistant_content_utf8_byte_length=(
                None if encoded is None else len(encoded)
            ),
        )

    @staticmethod
    def _json_failure(error: OllamaJsonError) -> OllamaInferenceFailure:
        protocol_codes = (
            ".model_mismatch",
            ".not_done",
            ".done_reason",
        )
        kind = (
            OllamaInferenceFailureKind.PROTOCOL_ERROR
            if error.code.endswith(protocol_codes)
            else OllamaInferenceFailureKind.MALFORMED_RESPONSE
        )
        return OllamaInferenceFailure(
            kind=kind,
            code=error.code,
            message=error.message,
            retryable=False,
        )

    def _metadata_parse_failure(
        self, error: Exception, stage: str
    ) -> OllamaInferenceFailure:
        if isinstance(error, OllamaJsonError):
            return self._json_failure(error)
        return OllamaInferenceFailure(
            kind=OllamaInferenceFailureKind.MALFORMED_RESPONSE,
            code=f"ollama.preflight.{stage}.malformed",
            message=f"Ollama {stage} response is malformed",
            retryable=False,
        )

    @staticmethod
    def _failed(
        request: OllamaInferenceRequest,
        metadata: list[OllamaMetadataResponseIdentity],
        failure: OllamaInferenceFailure | None,
        *,
        verification: OllamaModelVerification | None = None,
        raw_response: OllamaRawResponseIdentity | None = None,
    ) -> OllamaInferenceResult:
        if failure is None:
            raise RuntimeError("failed inference requires a failure")
        return OllamaInferenceResult(
            request_id=request.request_id,
            status=OllamaInferenceStatus.FAILED,
            metadata_responses=tuple(metadata),
            model_verification=verification,
            raw_response=raw_response,
            assistant_content=None,
            failure=failure,
        )
