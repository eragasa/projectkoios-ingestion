#!/usr/bin/env python3
"""Run one smoke call and conditional replicas for one Garrigue scope."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from types import ModuleType
from typing import Final

from projectkoios.ingestion.identity import stable_id
from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
from projectkoios.ingestion.layout.annotation.agent.ollama import (
    OllamaLayoutAnnotator,
)
from projectkoios.ingestion.layout.annotation.model.configuration import (
    LayoutAnnotationModelConfiguration,
)
from projectkoios.ingestion.layout.annotation.model.invocation import (
    LayoutAnnotationModelInvocationResult,
    LayoutAnnotationModelInvocationStatus,
)
from projectkoios.ingestion.layout.annotation.model.parsing.actionizer import (
    LayoutModelResponseParser,
)
from projectkoios.ingestion.layout.annotation.model.parsing.request import (
    LayoutModelResponseParsingRequest,
)
from projectkoios.ingestion.layout.annotation.model.parsing.result import (
    LayoutModelResponseParsingResult,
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
from projectkoios.ingestion.layout.annotation.model.resolution.actionizer import (
    LayoutModelAnnotationResolutionActionizer,
)
from projectkoios.ingestion.layout.annotation.model.resolution.policy import (
    LayoutModelAnnotationResolutionPolicy,
)
from projectkoios.ingestion.layout.annotation.model.resolution.request import (
    LayoutModelAnnotationResolutionRequest,
)
from projectkoios.ingestion.layout.annotation.model.resolution.result import (
    LayoutModelAnnotationResolutionResult,
)
from projectkoios.ingestion.layout.annotation.model.resource import (
    LayoutAnnotationModelResource,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.annotation.model.slicer import (
    DeterministicLayoutAnnotationModelScopeSlicer,
    LayoutAnnotationModelScopeSlice,
)
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.sha256.hash import SHA256Hash
from projectkoios.llm.inference.ollama import OllamaTransport

MODEL_NAME: Final = "qwen3.5:9b"
MODEL_VERSION: Final = "9b"
MODEL_DIGEST: Final = (
    "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
)
OLLAMA_VERSION: Final = "0.40.20"
SMOKE_SEED: Final = 196_613
REPLICA_SEEDS: Final = (104_729, 130_363, 155_921)
MAXIMUM_RESPONSE_BYTES: Final = 512_000
OUTPUT_TOKEN_BUDGET: Final = 2_048
READ_TIMEOUT_SECONDS: Final = 600.0
HEARTBEAT_INTERVAL_SECONDS: Final = 15.0
SUPPORT_PATH: Final = Path(__file__).with_name(
    "035.prepare_garrigue_layout_annotation_case.py"
)


@dataclass(frozen=True, slots=True)
class ScopedExecutionResult:
    """Return exact in-memory evidence from one bounded scoped execution."""

    run_root: Path
    scope: LayoutAnnotationModelScope
    prompt: LayoutAnnotationModelPrompt
    smoke_invocation: LayoutAnnotationModelInvocationResult
    smoke_parsing: LayoutModelResponseParsingResult
    replica_invocations: tuple[LayoutAnnotationModelInvocationResult, ...]
    replica_parsing: tuple[LayoutModelResponseParsingResult, ...]
    resolution: LayoutModelAnnotationResolutionResult | None
    summary: dict[str, object]


def load_support() -> ModuleType:
    """Load the retained full-page case-preparation workflow as support."""
    spec = importlib.util.spec_from_file_location(
        "garrigue_full_page_negative_evidence_support", SUPPORT_PATH
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load Garrigue case preparation support")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_private(path: Path, payload: bytes) -> None:
    """Create one append-only owner-readable artifact."""
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    path.chmod(0o600)


def canonical_bytes(value: object) -> bytes:
    """Return canonical JSON bytes with one terminal newline."""
    return CanonicalJsonSerializer.serialize_bytes(value) + b"\n"


def artifact_identity(path: Path) -> dict[str, object]:
    payload = path.read_bytes()
    return {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "byte_length": len(payload),
    }


def persist_invocation(
    *,
    directory: Path,
    invocation: LayoutAnnotationModelInvocationResult,
    parsing: LayoutModelResponseParsingResult,
    elapsed_nanoseconds: int,
) -> None:
    """Persist one invocation, optional raw response, parsing, and timing."""
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    write_private(
        directory / "invocation.json", canonical_bytes(asdict(invocation))
    )
    if invocation.raw_response_bytes is not None:
        write_private(
            directory / "raw-response.json", invocation.raw_response_bytes
        )
    write_private(directory / "parsing.json", canonical_bytes(asdict(parsing)))
    write_private(
        directory / "timing.json",
        canonical_bytes(
            {
                "elapsed_nanoseconds": elapsed_nanoseconds,
                "elapsed_seconds": elapsed_nanoseconds / 1_000_000_000.0,
            }
        ),
    )


def model_request(
    *,
    case: LayoutReviewCase,
    scope: LayoutAnnotationModelScope,
    resource: LayoutAnnotationModelResource,
    prompt: LayoutAnnotationModelPrompt,
    seed: int,
    replica_index: int,
) -> LayoutAnnotationModelRequest:
    return LayoutAnnotationModelRequest(
        case=case,
        scope=scope,
        resource=resource,
        prompt=prompt,
        configuration=LayoutAnnotationModelConfiguration(
            temperature=0.0,
            seed=seed,
            maximum_response_bytes=MAXIMUM_RESPONSE_BYTES,
        ),
        replica_index=replica_index,
    )


def invoke_and_parse(
    *,
    annotator: OllamaLayoutAnnotator,
    request: LayoutAnnotationModelRequest,
    phase: str,
) -> tuple[
    LayoutAnnotationModelInvocationResult,
    LayoutModelResponseParsingResult,
    int,
]:
    started = time.perf_counter_ns()
    stopped = threading.Event()

    def emit_heartbeat() -> None:
        while not stopped.wait(HEARTBEAT_INTERVAL_SECONDS):
            elapsed_seconds = (
                time.perf_counter_ns() - started
            ) / 1_000_000_000.0
            print(
                json.dumps(
                    {
                        "elapsed_seconds": round(elapsed_seconds, 3),
                        "event": "layout_annotation_inference_heartbeat",
                        "phase": phase,
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                ),
                flush=True,
            )

    print(
        json.dumps(
            {
                "event": "layout_annotation_inference_started",
                "phase": phase,
                "timeout_seconds": READ_TIMEOUT_SECONDS,
            },
            separators=(",", ":"),
            sort_keys=True,
        ),
        flush=True,
    )
    heartbeat = threading.Thread(target=emit_heartbeat, daemon=True)
    heartbeat.start()
    try:
        invocation = annotator.action(request=request)
    finally:
        stopped.set()
        heartbeat.join()
    elapsed = time.perf_counter_ns() - started
    print(
        json.dumps(
            {
                "elapsed_seconds": round(elapsed / 1_000_000_000.0, 3),
                "event": "layout_annotation_inference_finished",
                "phase": phase,
                "status": invocation.status,
            },
            separators=(",", ":"),
            sort_keys=True,
        ),
        flush=True,
    )
    parsing = LayoutModelResponseParser().action(
        request=LayoutModelResponseParsingRequest(invocation=invocation)
    )
    return invocation, parsing, elapsed


def provider_chat_was_called(
    invocation: LayoutAnnotationModelInvocationResult,
) -> bool:
    """Return whether provider evidence shows that chat execution began."""
    if invocation.status is LayoutAnnotationModelInvocationStatus.COMPLETE:
        return True
    return invocation.failure_code is not None and (
        invocation.failure_code.startswith("ollama.chat.")
        or invocation.failure_code.startswith("ollama.postflight.")
    )


def execute_scope_inference(
    *,
    case: LayoutReviewCase,
    selected: LayoutAnnotationModelScopeSlice,
    parent_case_payload: object,
    source_manifest: object,
    diagnostic_parity_evidence: object,
    artifact_root: Path,
    transport: OllamaTransport | None = None,
) -> ScopedExecutionResult:
    """Run one smoke call, then exactly three replicas only after parse success."""
    scope = selected.scope
    scope.validate_against(case)
    prompt = LayoutAnnotationModelPrompt.create(case=case, scope=scope)
    resource = LayoutAnnotationModelResource(
        provider_name="ollama",
        model_name=MODEL_NAME,
        model_version=MODEL_VERSION,
        model_sha256=SHA256Hash(MODEL_DIGEST),
        runtime_name="ollama",
        runtime_version=OLLAMA_VERSION,
    )
    run_id = stable_id(
        "garrigue-scoped-layout-annotation-run",
        "1.0",
        case.case_id,
        scope.scope_id,
        resource.resource_id,
        prompt.prompt_id,
        SMOKE_SEED,
        REPLICA_SEEDS,
        OUTPUT_TOKEN_BUDGET,
        READ_TIMEOUT_SECONDS,
    )
    artifact_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    artifact_root.chmod(0o700)
    run_root = artifact_root / run_id
    run_root.mkdir(mode=0o700)
    run_root.chmod(0o700)
    write_private(
        run_root / "parent-review-case.json",
        canonical_bytes(parent_case_payload),
    )
    write_private(run_root / "scope.json", scope.to_json() + b"\n")
    write_private(run_root / "crop.png", selected.image_bytes)
    write_private(
        run_root / "source-manifest.json", canonical_bytes(source_manifest)
    )
    write_private(
        run_root / "diagnostic-parity.json",
        canonical_bytes(diagnostic_parity_evidence),
    )
    write_private(
        run_root / "prompt.json",
        canonical_bytes(
            {
                "prompt_id": prompt.prompt_id,
                "utf8_byte_length": prompt.utf8_byte_length,
                "rendered_sha256": prompt.rendered_sha256,
                "text": prompt.text,
            }
        ),
    )
    annotator = OllamaLayoutAnnotator(
        endpoint="http://127.0.0.1:11434",
        image_byte_resolver=lambda reference: selected.image_bytes,
        transport=transport,
        context_tokens=16_384,
        output_tokens=OUTPUT_TOKEN_BUDGET,
        read_timeout_seconds=READ_TIMEOUT_SECONDS,
    )
    smoke_request = model_request(
        case=case,
        scope=scope,
        resource=resource,
        prompt=prompt,
        seed=SMOKE_SEED,
        replica_index=0,
    )
    smoke_invocation, smoke_parsing, smoke_elapsed = invoke_and_parse(
        annotator=annotator,
        request=smoke_request,
        phase="smoke",
    )
    persist_invocation(
        directory=run_root / "smoke",
        invocation=smoke_invocation,
        parsing=smoke_parsing,
        elapsed_nanoseconds=smoke_elapsed,
    )
    replica_invocations: tuple[LayoutAnnotationModelInvocationResult, ...] = ()
    replica_parsing: tuple[LayoutModelResponseParsingResult, ...] = ()
    resolution: LayoutModelAnnotationResolutionResult | None = None
    if (
        smoke_invocation.status
        is LayoutAnnotationModelInvocationStatus.COMPLETE
        and smoke_parsing.status is LayoutModelResponseParsingStatus.PARSED
    ):
        invocation_values: list[LayoutAnnotationModelInvocationResult] = []
        parsing_values: list[LayoutModelResponseParsingResult] = []
        for replica_index, seed in enumerate(REPLICA_SEEDS):
            request = model_request(
                case=case,
                scope=scope,
                resource=resource,
                prompt=prompt,
                seed=seed,
                replica_index=replica_index,
            )
            invocation, parsing, elapsed = invoke_and_parse(
                annotator=annotator,
                request=request,
                phase=f"replica-{replica_index}",
            )
            invocation_values.append(invocation)
            parsing_values.append(parsing)
            persist_invocation(
                directory=run_root / f"replica-{replica_index}",
                invocation=invocation,
                parsing=parsing,
                elapsed_nanoseconds=elapsed,
            )
        replica_invocations = tuple(invocation_values)
        replica_parsing = tuple(parsing_values)
        resolution = LayoutModelAnnotationResolutionActionizer().action(
            request=LayoutModelAnnotationResolutionRequest(
                case=case,
                policy=LayoutModelAnnotationResolutionPolicy(
                    required_response_count=3,
                    minimum_agreement_count=2,
                ),
                parsing_results=replica_parsing,
            )
        )
        write_private(
            run_root / "resolution.json", canonical_bytes(asdict(resolution))
        )
    summary: dict[str, object] = {
        "contract": "projectkoios.ingestion.garrigue-scoped-layout-annotation-run",
        "version": "1.0",
        "run_id": run_id,
        "case_id": case.case_id,
        "scope_id": scope.scope_id,
        "scope_block_count": len(scope.block_ids),
        "scope_proposal_count": len(scope.proposal_ids),
        "crop_image_artifact_id": scope.image.artifact_id,
        "crop_image_sha256": scope.image.sha256,
        "crop_image_byte_length": scope.image.byte_length,
        "crop_image_width": scope.crop_width,
        "crop_image_height": scope.crop_height,
        "full_page_crop_box_pixels": list(scope.full_page_crop_box_pixels),
        "prompt_id": prompt.prompt_id,
        "prompt_utf8_byte_length": prompt.utf8_byte_length,
        "output_token_budget": OUTPUT_TOKEN_BUDGET,
        "read_timeout_seconds": READ_TIMEOUT_SECONDS,
        "heartbeat_interval_seconds": HEARTBEAT_INTERVAL_SECONDS,
        "resource_id": resource.resource_id,
        "smoke_seed": SMOKE_SEED,
        "smoke_invocation_id": smoke_invocation.invocation_id,
        "smoke_invocation_status": smoke_invocation.status.value,
        "smoke_failure_kind": (
            smoke_invocation.failure_kind.value
            if smoke_invocation.failure_kind is not None
            else None
        ),
        "smoke_failure_code": smoke_invocation.failure_code,
        "smoke_provider_response_sha256": (
            smoke_invocation.provider_response_sha256
        ),
        "smoke_provider_response_byte_length": (
            smoke_invocation.provider_response_byte_length
        ),
        "smoke_assistant_response_sha256": (
            smoke_invocation.assistant_response_sha256
        ),
        "smoke_assistant_response_byte_length": (
            smoke_invocation.assistant_response_byte_length
        ),
        "smoke_parsing_result_id": smoke_parsing.result_id,
        "smoke_parsing_status": smoke_parsing.status.value,
        "smoke_candidate_id": (
            smoke_parsing.candidate.candidate_id
            if smoke_parsing.candidate is not None
            else None
        ),
        "replica_seeds": list(REPLICA_SEEDS),
        "replica_invocation_ids": [
            item.invocation_id for item in replica_invocations
        ],
        "replica_parsing_result_ids": [
            item.result_id for item in replica_parsing
        ],
        "replica_provider_response_byte_lengths": [
            item.provider_response_byte_length for item in replica_invocations
        ],
        "replica_assistant_response_byte_lengths": [
            item.assistant_response_byte_length for item in replica_invocations
        ],
        "replica_candidate_ids": [
            item.candidate.candidate_id if item.candidate is not None else None
            for item in replica_parsing
        ],
        "resolution_id": resolution.result_id
        if resolution is not None
        else None,
        "resolution_status": (
            resolution.status.value if resolution is not None else "not_run"
        ),
        "resolution_candidate_id": (
            resolution.candidate.candidate_id
            if resolution is not None and resolution.candidate is not None
            else None
        ),
        "authority": "model_authored_non_authoritative",
        "human_review_status": "not_performed",
        "weak_label_admission": "not_performed",
        "provider_chat_call_count": sum(
            provider_chat_was_called(item)
            for item in (smoke_invocation, *replica_invocations)
        ),
    }
    summary_path = run_root / "summary.json"
    write_private(summary_path, canonical_bytes(summary))
    artifacts = {
        str(path.relative_to(run_root)): artifact_identity(path)
        for path in sorted(run_root.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "run_id": run_id,
        "artifact_identities": artifacts,
    }
    write_private(
        run_root / "artifact-manifest.json", canonical_bytes(manifest)
    )
    return ScopedExecutionResult(
        run_root=run_root,
        scope=scope,
        prompt=prompt,
        smoke_invocation=smoke_invocation,
        smoke_parsing=smoke_parsing,
        replica_invocations=replica_invocations,
        replica_parsing=replica_parsing,
        resolution=resolution,
        summary=summary,
    )


def main() -> int:
    support = load_support()
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, default=support.DEFAULT_PDF)
    parser.add_argument(
        "--extraction", type=Path, default=support.DEFAULT_EXTRACTION
    )
    parser.add_argument("--image", type=Path, default=support.DEFAULT_IMAGE)
    parser.add_argument("--packet", type=Path, default=support.DEFAULT_PACKET)
    arguments = parser.parse_args()
    prepared = support.prepare_garrigue_case(
        pdf_path=arguments.pdf,
        extraction_path=arguments.extraction,
        image_path=arguments.image,
        packet_path=arguments.packet,
    )
    scopes = DeterministicLayoutAnnotationModelScopeSlicer().slice(
        case=prepared.case,
        full_page_image_bytes=prepared.image_bytes,
    )
    if not scopes:
        raise RuntimeError(
            "no bounded overlap-connected model scopes were derived"
        )
    selected = scopes[0]
    source_manifest = dict(prepared.source_manifest)
    source_manifest["scope_derivation"] = {
        "authority": "projectkoios-ingestion deterministic overlap geometry",
        "derived_scope_count": len(scopes),
        "selected_scope_id": selected.scope.scope_id,
        "selected_scope_index": 0,
        "references_units_used_as_authority": False,
    }
    result = execute_scope_inference(
        case=prepared.case,
        selected=selected,
        parent_case_payload=asdict(prepared.case),
        source_manifest=source_manifest,
        diagnostic_parity_evidence=prepared.diagnostic_parity,
        artifact_root=arguments.artifact_root,
    )
    print(json.dumps(result.summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
