from __future__ import annotations

import hashlib
import importlib.util
import json
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

import pytest
from projectkoios.ingestion.integrations.layout_parser.actionizer import (
    LayoutParserRegionProposalActionizer,
)
from projectkoios.ingestion.integrations.layout_parser.detection import (
    LayoutParserDetection,
)
from projectkoios.ingestion.integrations.layout_parser.request import (
    LayoutParserProposalRequest,
)
from projectkoios.ingestion.layout.annotation.human.evidence import (
    LayoutHumanFinalReviewStatus,
)
from projectkoios.ingestion.layout.annotation.model.resolution.result import (
    LayoutModelAnnotationResolutionStatus,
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
from projectkoios.llm.inference.ollama import (
    OllamaHttpResponse,
    OllamaTransport,
)

from tests.projectkoios.ingestion.layout.review.layout_review_support import (
    LayoutReviewFixture,
)

_IMAGE = b"workflow-layout-page-image"


def load_workflow(repository_root: Path) -> ModuleType:
    path = (
        repository_root
        / "workflows/035.run_garrigue_layout_annotation_replicas.py"
    )
    spec = importlib.util.spec_from_file_location(
        "garrigue_layout_annotation_replica_workflow", path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load Garrigue annotation workflow")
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


def response_content(case: LayoutReviewCase) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "case_id": case.case_id,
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
        self.calls.append({"path": path, "body": body})
        if path == "/api/version":
            value = {"version": "0.40.16"}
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
            value = {
                "model": "qwen3.5:9b",
                "created_at": "2026-12-03T00:00:00Z",
                "message": {
                    "role": "assistant",
                    "content": response_content(self.case),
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


def test__replica_workflow__runs_exactly_three_distinct_seeded_invocations(
    repository_root: Path,
    tmp_path: Path,
) -> None:
    workflow = load_workflow(repository_root)
    case = review_case()
    transport = FakeTransport(case)
    root = tmp_path / "private-artifacts"

    result = workflow.execute_replicas(
        case=case,
        image_bytes=_IMAGE,
        source_manifest={"fixture": True},
        diagnostic_parity_evidence={"matched": True},
        artifact_root=root,
        transport=transport,
    )

    chat_calls = [
        call for call in transport.calls if call["path"] == "/api/chat"
    ]
    assert len(chat_calls) == 3
    assert [
        json.loads(call["body"])["options"]["seed"] for call in chat_calls
    ] == [
        104729,
        130363,
        155921,
    ]
    assert (
        result.resolution.status
        is LayoutModelAnnotationResolutionStatus.ADMITTED
    )
    assert result.final_review is not None
    assert (
        result.final_review.status
        is LayoutHumanFinalReviewStatus.NOT_HUMAN_REVIEWED
    )
    assert result.summary["authority"] == "model_authored_non_authoritative"
    assert result.summary["admission"] == "automated_unreviewed"
    assert stat.S_IMODE(result.run_root.stat().st_mode) == 0o700
    assert len(list(result.run_root.glob("replica-*/invocation.json"))) == 3
    assert len(list(result.run_root.glob("replica-*/raw-response.json"))) == 3
    assert all(
        stat.S_IMODE(path.stat().st_mode) == 0o600
        for path in result.run_root.rglob("*")
        if path.is_file()
    )


def test__replica_workflow__rejects_seed_set_before_provider_call(
    repository_root: Path,
    tmp_path: Path,
) -> None:
    workflow = load_workflow(repository_root)
    case = review_case()
    transport = FakeTransport(case)

    with pytest.raises(ValueError, match="three distinct replica seeds"):
        workflow.execute_replicas(
            case=case,
            image_bytes=_IMAGE,
            source_manifest={"fixture": True},
            diagnostic_parity_evidence={"matched": True},
            artifact_root=tmp_path / "private-artifacts",
            transport=transport,
            seeds=(1, 1, 2),
        )

    assert transport.calls == []
