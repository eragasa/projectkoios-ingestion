from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass, field

import pytest
from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.integrations.layout_parser.actionizer import (
    LayoutParserRegionProposalActionizer,
)
from projectkoios.ingestion.integrations.layout_parser.detection import (
    LayoutParserDetection,
)
from projectkoios.ingestion.integrations.layout_parser.request import (
    LayoutParserProposalRequest,
)
from projectkoios.ingestion.layout.annotation.agent.ollama import (
    OllamaLayoutAnnotator,
)
from projectkoios.ingestion.layout.annotation.model.configuration import (
    LayoutAnnotationModelConfiguration,
)
from projectkoios.ingestion.layout.annotation.model.invocation import (
    LayoutAnnotationModelInvocationFailureKind,
    LayoutAnnotationModelInvocationStatus,
)
from projectkoios.ingestion.layout.annotation.model.parsing.actionizer import (
    LayoutModelResponseParser,
)
from projectkoios.ingestion.layout.annotation.model.parsing.request import (
    LayoutModelResponseParsingRequest,
)
from projectkoios.ingestion.layout.annotation.model.parsing.status import (
    LayoutModelResponseParsingStatus,
)
from projectkoios.ingestion.layout.annotation.model.prompt import (
    LayoutAnnotationModelPrompt,
)
from projectkoios.ingestion.layout.annotation.model.request import (
    LayoutAnnotationModelRequest,
)
from projectkoios.ingestion.layout.annotation.model.resource import (
    LayoutAnnotationModelResource,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.contracts import (
    DeterministicLayoutProcessor,
)
from projectkoios.ingestion.layout.render.evidence import (
    LayoutPageRenderEvidence,
)
from projectkoios.ingestion.layout.review.actionizer import (
    DeterministicLayoutReviewActionizer,
)
from projectkoios.ingestion.layout.review.configuration import (
    LayoutReviewConfiguration,
)
from projectkoios.ingestion.layout.review.request import LayoutReviewRequest
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.sha256.hash import SHA256Hash
from projectkoios.llm.inference.ollama import (
    OllamaHttpResponse,
    OllamaTransport,
    OllamaTransportError,
    OllamaTransportFailureKind,
)

from tests.projectkoios.ingestion.layout.review.layout_review_support import (
    LayoutReviewFixture,
)

_IMAGE_BYTES = b"exact-layout-page-image"
_MODEL = "fixture-layout-vision:1"
_MODEL_DIGEST = "d" * 64
_RUNTIME_VERSION = "0.12.3"


def _json_response(
    value: object, *, status_code: int = 200
) -> OllamaHttpResponse:
    return OllamaHttpResponse(
        status_code=status_code,
        content_type="application/json",
        body=json.dumps(value, separators=(",", ":")).encode("utf-8"),
    )


def _case() -> LayoutReviewCase:
    fixture = LayoutReviewFixture()
    source, page, original = fixture.render_evidence()
    render = LayoutPageRenderEvidence.create(
        source_id=original.source_id,
        source_blob_id=original.source_blob_id,
        page_index=original.page_index,
        mapping=original.mapping,
        image_media_type=original.image_media_type,
        image_sha256=hashlib.sha256(_IMAGE_BYTES).hexdigest(),
        renderer_name=original.renderer_name,
        renderer_version=original.renderer_version,
        backend_name=original.backend_name,
        backend_version=original.backend_version,
        renderer_configuration_id=original.renderer_configuration_id,
    )
    detection = LayoutParserDetection.create(
        render_id=render.render_id,
        label="Text",
        bounding_box_pixels=(20.0, 20.0, 80.0, 40.0),
        confidence=0.95,
    )
    proposal_result = LayoutParserRegionProposalActionizer().action(
        request=LayoutParserProposalRequest.create(
            render=render,
            detections=(detection,),
            configuration=fixture.layout_parser_configuration(),
        )
    )
    layout = DeterministicLayoutProcessor().analyze_page(source, page)
    return DeterministicLayoutReviewActionizer().action(
        request=LayoutReviewRequest.create(
            layout=layout,
            render=render,
            proposal_source=proposal_result.proposal_source,
            proposals=proposal_result.proposals,
            configuration=LayoutReviewConfiguration(
                minimum_block_intersection_ratio=0.5,
                minimum_page_coverage_ratio=0.9,
            ),
        )
    )


def _scope(case: LayoutReviewCase) -> LayoutAnnotationModelScope:
    render = case.request.render
    crop = (0.0, 0.0, float(render.image_width), float(render.image_height))
    return LayoutAnnotationModelScope(
        case_id=case.case_id,
        parent_render_id=render.render_id,
        parent_image_width=render.image_width,
        parent_image_height=render.image_height,
        block_ids=tuple(
            block.block_id for block in case.request.layout.input_text_blocks
        ),
        proposal_ids=tuple(
            proposal.proposal_id for proposal in case.request.proposals
        ),
        full_page_crop_box_pixels=crop,
        source_crop_box=render.mapping.pixel_box_to_source_box(crop),
        image=ManagedArtifactReference(
            sha256=render.image_sha256,
            byte_length=len(_IMAGE_BYTES),
            media_type=ManagedArtifactMediaType.IMAGE_PNG,
        ),
        crop_to_full_page_pixel_matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
        full_page_to_crop_pixel_matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
    )


def _model_response(case: LayoutReviewCase) -> str:
    return json.dumps(
        {
            "schema_version": 3,
            "outcome": "no_failure_observed",
            "regions": [],
            "order_edges": [],
            "failures": [],
        },
        separators=(",", ":"),
        sort_keys=True,
    )


def _request(case: LayoutReviewCase) -> LayoutAnnotationModelRequest:
    scope = _scope(case)
    return LayoutAnnotationModelRequest(
        case=case,
        scope=scope,
        resource=LayoutAnnotationModelResource(
            provider_name="ollama",
            model_name=_MODEL,
            model_version="1",
            model_sha256=SHA256Hash(_MODEL_DIGEST),
            runtime_name="ollama",
            runtime_version=_RUNTIME_VERSION,
        ),
        prompt=LayoutAnnotationModelPrompt.create(case=case, scope=scope),
        configuration=LayoutAnnotationModelConfiguration(
            temperature=0.25,
            seed=17,
            maximum_response_bytes=256_000,
        ),
        replica_index=0,
    )


@dataclass
class FakeTransport(OllamaTransport):
    case: LayoutReviewCase
    mode: str = "complete"
    calls: list[dict[str, object]] = field(default_factory=list)
    tags_calls: int = 0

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
            version = (
                "0.11.0"
                if self.mode == "runtime_mismatch"
                else _RUNTIME_VERSION
            )
            return _json_response({"version": version})
        if path == "/api/tags":
            self.tags_calls += 1
            models = []
            if self.mode != "model_missing":
                models.append(
                    {
                        "name": _MODEL,
                        "model": _MODEL,
                        "digest": _MODEL_DIGEST,
                    }
                )
            return _json_response({"models": models})
        if path == "/api/show":
            capabilities = (
                ["completion"]
                if self.mode == "capability_mismatch"
                else ["completion", "vision"]
            )
            return _json_response({"capabilities": capabilities})
        if path != "/api/chat":
            raise AssertionError(path)
        if self.mode == "timeout":
            raise OllamaTransportError(
                OllamaTransportFailureKind.TIMEOUT, "injected timeout"
            )
        if self.mode == "response_limit":
            raise OllamaTransportError(
                OllamaTransportFailureKind.RESPONSE_LIMIT,
                "injected response limit",
            )
        if self.mode == "malformed":
            return OllamaHttpResponse(
                status_code=200,
                content_type="application/json",
                body=b"not-json",
            )
        if self.mode == "http_error":
            return _json_response({"error": "unavailable"}, status_code=503)
        return _json_response(
            {
                "model": _MODEL,
                "created_at": "2026-12-03T00:00:00Z",
                "message": {
                    "role": "assistant",
                    "content": _model_response(self.case),
                },
                "done": True,
                "done_reason": (
                    "length" if self.mode == "output_limit" else "stop"
                ),
            }
        )


def _annotator(
    case: LayoutReviewCase,
    *,
    transport: FakeTransport | None = None,
    image_bytes: bytes | None = _IMAGE_BYTES,
    max_request_bytes: int = 48_000_000,
) -> tuple[OllamaLayoutAnnotator, FakeTransport]:
    selected = transport or FakeTransport(case)
    return (
        OllamaLayoutAnnotator(
            endpoint="http://127.0.0.1:11434",
            image_byte_resolver=lambda _: image_bytes,
            transport=selected,
            max_request_bytes=max_request_bytes,
        ),
        selected,
    )


def test__invokes_generic_client_with_exact_prompt_image_and_schema() -> None:
    case = _case()
    request = _request(case)
    annotator, transport = _annotator(case)

    result = annotator.action(request=request)

    assert result.status is LayoutAnnotationModelInvocationStatus.COMPLETE
    assert result.request_document_bytes == request.document_bytes()
    assert result.raw_response_bytes == _model_response(case).encode("utf-8")
    assert [call["path"] for call in transport.calls] == [
        "/api/version",
        "/api/tags",
        "/api/show",
        "/api/chat",
        "/api/tags",
    ]
    chat_body = transport.calls[3]["body"]
    assert isinstance(chat_body, bytes)
    wire_request = json.loads(chat_body)
    assert wire_request["model"] == _MODEL
    assert wire_request["messages"] == [
        {
            "role": "user",
            "content": request.prompt.text,
            "images": [base64.b64encode(_IMAGE_BYTES).decode("ascii")],
        }
    ]
    assert wire_request["format"] == request.prompt.response_schema(
        request.scope
    )
    assert wire_request["options"]["temperature"] == 0.25
    assert wire_request["options"]["seed"] == 17
    parsing = LayoutModelResponseParser().action(
        request=LayoutModelResponseParsingRequest(invocation=result)
    )
    assert parsing.status is LayoutModelResponseParsingStatus.PARSED


@pytest.mark.parametrize(
    ("image_bytes", "failure_code"),
    (
        (None, "ollama.layout.image_unavailable"),
        (b"exact-layout-page-imagf", "ollama.layout.image_digest_mismatch"),
    ),
)
def test__rejects_unavailable_or_substituted_image_bytes_before_transport(
    image_bytes: bytes | None,
    failure_code: str,
) -> None:
    case = _case()
    annotator, transport = _annotator(case, image_bytes=image_bytes)

    result = annotator.action(request=_request(case))

    assert result.status is LayoutAnnotationModelInvocationStatus.FAILED
    assert (
        result.failure_kind
        is LayoutAnnotationModelInvocationFailureKind.INPUT_UNAVAILABLE
    )
    assert result.failure_code == failure_code
    assert transport.calls == []


@pytest.mark.parametrize(
    ("mode", "failure_kind", "failure_code"),
    (
        (
            "model_missing",
            LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH,
            "ollama.preflight.model_missing",
        ),
        (
            "runtime_mismatch",
            LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH,
            "ollama.preflight.version_mismatch",
        ),
        (
            "capability_mismatch",
            LayoutAnnotationModelInvocationFailureKind.RESOURCE_MISMATCH,
            "ollama.preflight.model_capability_mismatch",
        ),
        (
            "timeout",
            LayoutAnnotationModelInvocationFailureKind.TRANSPORT,
            "ollama.chat.timeout",
        ),
        (
            "response_limit",
            LayoutAnnotationModelInvocationFailureKind.RESPONSE_LIMIT,
            "ollama.chat.response_limit",
        ),
        (
            "output_limit",
            LayoutAnnotationModelInvocationFailureKind.RESPONSE_LIMIT,
            "ollama.chat.output_limit",
        ),
        (
            "malformed",
            LayoutAnnotationModelInvocationFailureKind.PROVIDER_PROTOCOL,
            "ollama.chat.response.invalid_json",
        ),
        (
            "http_error",
            LayoutAnnotationModelInvocationFailureKind.PROVIDER_PROTOCOL,
            "ollama.chat.http_error",
        ),
    ),
)
def test__maps_exact_provider_failures_into_domain_invocation_result(
    mode: str,
    failure_kind: LayoutAnnotationModelInvocationFailureKind,
    failure_code: str,
) -> None:
    case = _case()
    annotator, _ = _annotator(case, transport=FakeTransport(case, mode=mode))

    result = annotator.action(request=_request(case))

    assert result.status is LayoutAnnotationModelInvocationStatus.FAILED
    assert result.raw_response_bytes is None
    assert result.failure_kind is failure_kind
    assert result.failure_code == failure_code


def test__retains_output_limit_response_identities_without_parsing() -> None:
    case = _case()
    result = _annotator(
        case, transport=FakeTransport(case, mode="output_limit")
    )[0].action(request=_request(case))
    content = _model_response(case).encode()

    assert result.status is LayoutAnnotationModelInvocationStatus.FAILED
    assert result.raw_response_bytes is None
    assert result.failure_code == "ollama.chat.output_limit"
    assert result.provider_response_sha256 is not None
    assert result.provider_response_byte_length is not None
    assert (
        result.assistant_response_sha256 == hashlib.sha256(content).hexdigest()
    )
    assert result.assistant_response_byte_length == len(content)
    parsing = LayoutModelResponseParser().action(
        request=LayoutModelResponseParsingRequest(invocation=result)
    )
    assert parsing.status is LayoutModelResponseParsingStatus.REJECTED


def test__maps_generic_request_limit_without_calling_chat() -> None:
    case = _case()
    annotator, transport = _annotator(case, max_request_bytes=1)

    result = annotator.action(request=_request(case))

    assert result.status is LayoutAnnotationModelInvocationStatus.FAILED
    assert (
        result.failure_kind
        is LayoutAnnotationModelInvocationFailureKind.REQUEST_LIMIT
    )
    assert result.failure_code == "ollama.input.request_bytes"
    assert [call["path"] for call in transport.calls] == [
        "/api/version",
        "/api/tags",
        "/api/show",
    ]
