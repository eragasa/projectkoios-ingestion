from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass, field

import pytest
from projectkoios.llm.inference.ollama import (
    OLLAMA_INFERENCE_API_VERSION,
    OllamaChatMessage,
    OllamaHttpResponse,
    OllamaInferenceClient,
    OllamaInferenceConfiguration,
    OllamaInferenceFailureKind,
    OllamaInferenceRequest,
    OllamaInferenceStatus,
    OllamaJsonError,
    OllamaMetadataStage,
    OllamaTransport,
    parse_strict_json_object,
)

_MODEL = "local-model:tag"
_DIGEST = "a" * 64


def _json(value: object) -> OllamaHttpResponse:
    return OllamaHttpResponse(
        status_code=200,
        content_type="application/json",
        body=json.dumps(value, separators=(",", ":")).encode(),
    )


@dataclass
class RecordingTransport(OllamaTransport):
    postflight_digest: str = _DIGEST
    done_reason: str = "stop"
    assistant_content: str = '{"answer":"ok"}'
    calls: list[dict[str, object]] = field(default_factory=list)

    def request(
        self,
        *,
        endpoint: str,
        method: str,
        path: str,
        body: bytes | None,
        connect_timeout_seconds: float,
        read_timeout_seconds: float,
        max_response_bytes: int,
    ) -> OllamaHttpResponse:
        self.calls.append(
            {
                "endpoint": endpoint,
                "method": method,
                "path": path,
                "body": body,
                "max_response_bytes": max_response_bytes,
            }
        )
        if path == "/api/version":
            return _json({"version": "0.12.3"})
        if path == "/api/tags":
            digest = (
                self.postflight_digest
                if len([call for call in self.calls if call["path"] == path])
                > 1
                else _DIGEST
            )
            return _json(
                {
                    "models": [
                        {
                            "name": _MODEL,
                            "model": _MODEL,
                            "digest": digest,
                        }
                    ]
                }
            )
        if path == "/api/show":
            return _json({"capabilities": ["completion", "vision"]})
        assert body is not None
        request = json.loads(body)
        assert request["model"] == _MODEL
        assert request["stream"] is False
        assert request["think"] is False
        assert request["keep_alive"] == "0"
        assert request["format"]["type"] == "object"
        return _json(
            {
                "model": _MODEL,
                "created_at": "2026-01-01T00:00:00Z",
                "message": {
                    "role": "assistant",
                    "content": self.assistant_content,
                },
                "done": True,
                "done_reason": self.done_reason,
            }
        )


def _configuration() -> OllamaInferenceConfiguration:
    return OllamaInferenceConfiguration(
        endpoint="http://127.0.0.1:11434",
        model_name=_MODEL,
        expected_model_digest=_DIGEST,
        expected_runtime_version="0.12.3",
        required_capabilities=("vision",),
    )


def _request() -> OllamaInferenceRequest:
    return OllamaInferenceRequest.create(
        messages=(
            OllamaChatMessage(
                role="user",
                content="Return JSON.",
                images=("cG5n",),
            ),
        ),
        response_format={
            "type": "object",
            "additionalProperties": False,
        },
    )


def test__configuration_accepts_authorized_ten_minute_timeout_only() -> None:
    configuration = OllamaInferenceConfiguration(
        endpoint="http://127.0.0.1:11434",
        model_name=_MODEL,
        expected_model_digest=_DIGEST,
        expected_runtime_version="0.12.3",
        required_capabilities=("vision",),
        read_timeout_seconds=600.0,
    )

    assert configuration.read_timeout_seconds == 600.0
    with pytest.raises(ValueError):
        OllamaInferenceConfiguration(
            endpoint="http://127.0.0.1:11434",
            model_name=_MODEL,
            expected_model_digest=_DIGEST,
            expected_runtime_version="0.12.3",
            required_capabilities=("vision",),
            read_timeout_seconds=600.001,
        )


def test__public_api_is_versioned_and_imports_no_ingestion_namespace() -> None:
    assert OLLAMA_INFERENCE_API_VERSION == "1.0"
    code = (
        "import sys; import projectkoios.llm.inference.ollama; "
        "assert not any(n.startswith('projectkoios.ingestion') "
        "for n in sys.modules), sorted(n for n in sys.modules "
        "if n.startswith('projectkoios.ingestion'))"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test__client_injection_and_preflight_postflight_verification() -> None:
    transport = RecordingTransport()
    result = OllamaInferenceClient(
        configuration=_configuration(), transport=transport
    ).infer(_request())

    assert result.status is OllamaInferenceStatus.COMPLETE
    assert result.assistant_content == '{"answer":"ok"}'
    assert [call["path"] for call in transport.calls] == [
        "/api/version",
        "/api/tags",
        "/api/show",
        "/api/chat",
        "/api/tags",
    ]
    assert tuple(item.stage for item in result.metadata_responses) == (
        OllamaMetadataStage.PREFLIGHT_VERSION,
        OllamaMetadataStage.PREFLIGHT_TAGS,
        OllamaMetadataStage.PREFLIGHT_SHOW,
        OllamaMetadataStage.POSTFLIGHT_TAGS,
    )
    assert result.model_verification is not None
    assert result.model_verification.preflight_observed_digest == _DIGEST
    assert result.model_verification.postflight_observed_digest == _DIGEST
    assert result.raw_response is not None
    assert (
        result.raw_response.assistant_content_sha256
        == hashlib.sha256(b'{"answer":"ok"}').hexdigest()
    )


def test__length_done_reason_maps_output_limit_and_retains_identities() -> None:
    content = '{"partial":"bounded"}'
    result = OllamaInferenceClient(
        configuration=_configuration(),
        transport=RecordingTransport(
            done_reason="length", assistant_content=content
        ),
    ).infer(_request())

    assert result.status is OllamaInferenceStatus.FAILED
    assert result.assistant_content is None
    assert result.failure is not None
    assert result.failure.kind is OllamaInferenceFailureKind.OUTPUT_LIMIT
    assert result.failure.code == "ollama.chat.output_limit"
    assert result.raw_response is not None
    assert (
        result.raw_response.assistant_content_sha256
        == hashlib.sha256(content.encode()).hexdigest()
    )
    assert result.raw_response.assistant_content_utf8_byte_length == len(
        content.encode()
    )
    assert result.raw_response.http_body_byte_length > len(content)


def test__postflight_digest_change_discards_assistant_content() -> None:
    result = OllamaInferenceClient(
        configuration=_configuration(),
        transport=RecordingTransport(postflight_digest="b" * 64),
    ).infer(_request())

    assert result.status is OllamaInferenceStatus.FAILED
    assert result.assistant_content is None
    assert result.model_verification is None
    assert result.raw_response is not None
    assert result.raw_response.assistant_content_sha256 is None
    assert result.failure is not None
    assert (
        result.failure.kind is OllamaInferenceFailureKind.MODEL_DIGEST_MISMATCH
    )


def test__strict_json_rejects_duplicate_fields_and_non_object_roots() -> None:
    with pytest.raises(OllamaJsonError):
        parse_strict_json_object(b'{"a":1,"a":2}', context="test")
    with pytest.raises(OllamaJsonError):
        parse_strict_json_object(b"[]", context="test")
