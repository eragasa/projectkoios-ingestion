from __future__ import annotations

import hashlib
import importlib.util
import json
import stat
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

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
from projectkoios.ingestion.layout.annotation.model.resolution.result import (
    LayoutModelAnnotationResolutionStatus,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.annotation.model.slicer import (
    LayoutAnnotationModelScopeSlice,
)
from projectkoios.ingestion.layout.contracts import DeterministicLayoutProcessor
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

_IMAGE = b"workflow-scoped-layout-image"


def load_workflow(repository_root: Path) -> ModuleType:
    path = (
        repository_root
        / "workflows/036.run_garrigue_scoped_layout_annotation.py"
    )
    spec = importlib.util.spec_from_file_location(
        "garrigue_scoped_layout_annotation_workflow", path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scoped Garrigue workflow")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def review_case() -> LayoutReviewCase:
    fixture = LayoutReviewFixture()
    source, page, original = fixture.render_evidence()
    render = LayoutPageRenderEvidence.create(
        source_id=original.source_id,
        source_blob_id=original.source_blob_id,
        page_index=original.page_index,
        mapping=original.mapping,
        image_media_type=original.image_media_type,
        image_sha256=hashlib.sha256(_IMAGE).hexdigest(),
        renderer_name=original.renderer_name,
        renderer_version=original.renderer_version,
        backend_name=original.backend_name,
        backend_version=original.backend_version,
        renderer_configuration_id=original.renderer_configuration_id,
    )
    proposal_result = LayoutParserRegionProposalActionizer().action(
        request=LayoutParserProposalRequest.create(
            render=render,
            detections=(
                LayoutParserDetection.create(
                    render_id=render.render_id,
                    label="Text",
                    bounding_box_pixels=(20.0, 20.0, 80.0, 40.0),
                    confidence=0.95,
                ),
            ),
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


def scope_slice(case: LayoutReviewCase) -> LayoutAnnotationModelScopeSlice:
    render = case.request.render
    crop = (0.0, 0.0, float(render.image_width), float(render.image_height))
    scope = LayoutAnnotationModelScope(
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
            sha256=SHA256Hash(hashlib.sha256(_IMAGE).hexdigest()),
            byte_length=len(_IMAGE),
            media_type=ManagedArtifactMediaType.IMAGE_PNG,
        ),
        crop_to_full_page_pixel_matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
        full_page_to_crop_pixel_matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
    )
    return LayoutAnnotationModelScopeSlice(scope=scope, image_bytes=_IMAGE)


def response_content(
    case: LayoutReviewCase, scope: LayoutAnnotationModelScope
) -> str:
    return json.dumps(
        {
            "schema_version": 3,
            "outcome": "no_failure_observed",
            "regions": [],
            "order_edges": [],
            "failures": [],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


@dataclass
class FakeTransport(OllamaTransport):
    case: LayoutReviewCase
    scope: LayoutAnnotationModelScope
    fail_chat: bool = False
    chat_delay_seconds: float = 0.0
    runtime_version: str = "0.40.20"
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
                "body": body,
                "path": path,
                "read_timeout_seconds": read_timeout_seconds,
            }
        )
        if path == "/api/version":
            value = {"version": self.runtime_version}
        elif path == "/api/tags":
            value = {
                "models": [
                    {
                        "name": "qwen3.5:9b",
                        "model": "qwen3.5:9b",
                        "digest": (
                            "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93e"
                            "f9a49f42eda893ea7"
                        ),
                    }
                ]
            }
        elif path == "/api/show":
            value = {"capabilities": ["completion", "vision"]}
        elif path == "/api/chat":
            if self.chat_delay_seconds:
                time.sleep(self.chat_delay_seconds)
            if self.fail_chat:
                raise OllamaTransportError(
                    OllamaTransportFailureKind.TIMEOUT, "fixture timeout"
                )
            value = {
                "model": "qwen3.5:9b",
                "created_at": "2026-12-03T00:00:00Z",
                "message": {
                    "role": "assistant",
                    "content": response_content(self.case, self.scope),
                },
                "done": True,
                "done_reason": "stop",
            }
        else:
            raise AssertionError(path)
        return OllamaHttpResponse(
            status_code=200,
            content_type="application/json",
            body=json.dumps(value, separators=(",", ":")).encode(),
        )


def test__workflow__runs_smoke_then_exactly_three_replicas(
    repository_root: Path,
    tmp_path: Path,
) -> None:
    workflow = load_workflow(repository_root)
    case = review_case()
    selected = scope_slice(case)
    transport = FakeTransport(case, selected.scope)

    result = workflow.execute_scope_inference(
        case=case,
        selected=selected,
        parent_case_payload={"fixture": True},
        source_manifest={"fixture": True},
        diagnostic_parity_evidence={"matched": True},
        artifact_root=tmp_path / "private-artifacts",
        transport=transport,
    )

    chat_calls = [
        call for call in transport.calls if call["path"] == "/api/chat"
    ]
    assert len(chat_calls) == 4
    assert all(call["read_timeout_seconds"] == 600.0 for call in chat_calls)
    assert [
        json.loads(call["body"])["options"]["seed"] for call in chat_calls
    ] == [
        196613,
        104729,
        130363,
        155921,
    ]
    assert all(
        json.loads(call["body"])["options"]["num_predict"] == 2_048
        for call in chat_calls
    )
    assert result.resolution is not None
    assert (
        result.resolution.status
        is LayoutModelAnnotationResolutionStatus.ADMITTED
    )
    assert result.summary["provider_chat_call_count"] == 4
    assert result.summary["read_timeout_seconds"] == 600.0
    assert stat.S_IMODE(result.run_root.stat().st_mode) == 0o700
    assert len(list(result.run_root.glob("replica-*/raw-response.json"))) == 3
    assert stat.S_IMODE((result.run_root / "crop.png").stat().st_mode) == 0o600


def test__workflow__emits_heartbeat_while_inference_is_pending(
    repository_root: Path,
    tmp_path: Path,
    capsys: object,
) -> None:
    workflow = load_workflow(repository_root)
    workflow.HEARTBEAT_INTERVAL_SECONDS = 0.001
    case = review_case()
    selected = scope_slice(case)
    transport = FakeTransport(
        case,
        selected.scope,
        fail_chat=True,
        chat_delay_seconds=0.01,
    )

    workflow.execute_scope_inference(
        case=case,
        selected=selected,
        parent_case_payload={"fixture": True},
        source_manifest={"fixture": True},
        diagnostic_parity_evidence={"matched": True},
        artifact_root=tmp_path / "private-artifacts",
        transport=transport,
    )

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    events = [json.loads(line)["event"] for line in captured.out.splitlines()]
    assert events[0] == "layout_annotation_inference_started"
    assert "layout_annotation_inference_heartbeat" in events
    assert events[-1] == "layout_annotation_inference_finished"


def test__workflow__preflight_failure_records_zero_chat_calls(
    repository_root: Path,
    tmp_path: Path,
) -> None:
    workflow = load_workflow(repository_root)
    case = review_case()
    selected = scope_slice(case)
    transport = FakeTransport(case, selected.scope, runtime_version="0.40.19")

    result = workflow.execute_scope_inference(
        case=case,
        selected=selected,
        parent_case_payload={"fixture": True},
        source_manifest={"fixture": True},
        diagnostic_parity_evidence={"matched": True},
        artifact_root=tmp_path / "private-artifacts",
        transport=transport,
    )

    assert not any(call["path"] == "/api/chat" for call in transport.calls)
    assert result.summary["provider_chat_call_count"] == 0


def test__workflow__stops_after_failed_smoke(
    repository_root: Path,
    tmp_path: Path,
) -> None:
    workflow = load_workflow(repository_root)
    case = review_case()
    selected = scope_slice(case)
    transport = FakeTransport(case, selected.scope, fail_chat=True)

    result = workflow.execute_scope_inference(
        case=case,
        selected=selected,
        parent_case_payload={"fixture": True},
        source_manifest={"fixture": True},
        diagnostic_parity_evidence={"matched": True},
        artifact_root=tmp_path / "private-artifacts",
        transport=transport,
    )

    assert (
        len([call for call in transport.calls if call["path"] == "/api/chat"])
        == 1
    )
    assert result.replica_invocations == ()
    assert result.resolution is None
    assert result.summary["provider_chat_call_count"] == 1
