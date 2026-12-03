"""Run three bounded Garrigue page-7 layout-annotation replicas."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.cache import deserialize_extraction_result
from projectkoios.ingestion.identity import stable_id
from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
from projectkoios.ingestion.layout.annotation.agent.ollama import (
    OllamaLayoutAnnotator,
)
from projectkoios.ingestion.layout.annotation.human.evidence import (
    LayoutHumanFinalReviewEvidence,
    LayoutHumanFinalReviewStatus,
)
from projectkoios.ingestion.layout.annotation.model.configuration import (
    LayoutAnnotationModelConfiguration,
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
from projectkoios.ingestion.layout.annotation.model.prompt import (
    LayoutAnnotationModelPrompt,
)
from projectkoios.ingestion.layout.annotation.model.request import (
    LayoutAnnotationModelRequest,
)
from projectkoios.ingestion.layout.annotation.model.resolution.actionizer import (  # noqa: E501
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
    LayoutModelAnnotationResolutionStatus,
)
from projectkoios.ingestion.layout.annotation.model.resource import (
    LayoutAnnotationModelResource,
)
from projectkoios.ingestion.layout.contracts import (
    DeterministicLayoutProcessor,
)
from projectkoios.ingestion.layout.proposal.source import (
    LayoutRegionProposalSource,
)
from projectkoios.ingestion.layout.render.evidence import (
    LayoutPageRenderEvidence,
)
from projectkoios.ingestion.layout.render.mapping import LayoutPixelMapping
from projectkoios.ingestion.layout.review.actionizer import (
    DeterministicLayoutReviewActionizer,
)
from projectkoios.ingestion.layout.review.request import LayoutReviewRequest
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.sha256.hash import SHA256Hash
from projectkoios.llm.inference.ollama import OllamaTransport

PDF_SHA256: Final = (
    "c5f0959d01a3a4f4c564f84d714fa500a3b64d2b50790249dc109b06ac56bd29"
)
EXTRACTION_SHA256: Final = (
    "15982afbc8b47cb685ba545e476f992beb8ed4d7e511d53e85460adede562ca0"
)
IMAGE_SHA256: Final = (
    "2e15e7b44c8905253404488b6810f4bf9d14390ce5f23887f7dff845ee195a9f"
)
PACKET_SHA256: Final = (
    "3f94d4b7e2e106c686394d7d1103d1147d9fe999774b089f37b83d8026b91eae"
)
MODEL_SHA256: Final = (
    "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
)
EXPECTED_LAYOUT_RESULT_ID: Final = (
    "page-layout-result:sha256:"
    "b769bb4178e03b3c6291251705903588bc39319290c0ddd64f0c3bfe150ba202"
)
PAGE_INDEX: Final = 6
IMAGE_WIDTH: Final = 1190
IMAGE_HEIGHT: Final = 1684
EXPECTED_BLOCK_COUNT: Final = 98
REPLICA_SEEDS: Final = (104729, 130363, 155921)
MODEL_NAME: Final = "qwen3.5:9b"
RUNTIME_VERSION: Final = "0.40.16"

DEFAULT_PDF = Path(
    "/Users/eugene/repos/projectkoios-notes/assets/references/"
    "density-functional-theory/Garrigue2018a.v7.pdf"
)
DEFAULT_EXTRACTION = Path(
    "/Users/eugene/repos/projectkoios-notes/.koios/paper-reading-pilot/"
    "Garrigue2018/reading/raw-extraction.json"
)
DEFAULT_IMAGE = Path(
    "/private/tmp/projectkoios-garrigue-v7-layout-review-pilot-overlap-127-v2/"
    "packet/images/garrigue-v7-page-0007-scale-2.png"
)
DEFAULT_PACKET = Path(
    "/private/tmp/projectkoios-garrigue-v7-layout-review-pilot-overlap-127-v2/"
    "packet/packet.json"
)


@dataclass(frozen=True, slots=True)
class PreparedGarrigueCase:
    """Exact Ingestion-owned case plus diagnostic parity evidence."""

    case: LayoutReviewCase
    image_bytes: bytes
    source_manifest: dict[str, object]
    diagnostic_parity: dict[str, object]


@dataclass(frozen=True, slots=True)
class GarrigueReplicaRun:
    """Private run result returned after every artifact is persisted."""

    run_id: str
    run_root: Path
    resolution: LayoutModelAnnotationResolutionResult
    final_review: LayoutHumanFinalReviewEvidence | None
    summary: dict[str, object]


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def exact_bytes(path: Path, expected_sha256: str) -> bytes:
    """Read one regular non-link file and verify its exact SHA-256."""
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
        raise RuntimeError(f"source evidence is not a regular file: {path}")
    content = path.read_bytes()
    actual = sha256_bytes(content)
    if actual != expected_sha256:
        raise RuntimeError(
            f"source evidence SHA-256 differs for {path}: {actual}"
        )
    return content


def png_dimensions(content: bytes) -> tuple[int, int]:
    """Return exact PNG IHDR dimensions without image-library coercion."""
    if (
        len(content) < 24
        or content[:8] != b"\x89PNG\r\n\x1a\n"
        or content[12:16] != b"IHDR"
    ):
        raise RuntimeError("retained render is not a bounded PNG")
    return (
        int.from_bytes(content[16:20], "big"),
        int.from_bytes(content[20:24], "big"),
    )


def prepare_garrigue_case(
    *,
    pdf_path: Path,
    extraction_path: Path,
    image_path: Path,
    packet_path: Path,
) -> PreparedGarrigueCase:
    """Construct the case from Ingestion/source evidence before diagnostics."""
    pdf_bytes = exact_bytes(pdf_path, PDF_SHA256)
    extraction_bytes = exact_bytes(extraction_path, EXTRACTION_SHA256)
    image_bytes = exact_bytes(image_path, IMAGE_SHA256)
    if png_dimensions(image_bytes) != (IMAGE_WIDTH, IMAGE_HEIGHT):
        raise RuntimeError("retained render dimensions differ")

    extraction = deserialize_extraction_result(
        extraction_bytes.decode("utf-8", errors="strict")
    )
    source = extraction.document.source
    if (
        source.content_hash != PDF_SHA256
        or source.byte_length != len(pdf_bytes)
        or source.blob_id != f"blob:sha256:{PDF_SHA256}"
    ):
        raise RuntimeError("extraction source identity differs from PDF bytes")
    page = extraction.document.pages[PAGE_INDEX]
    if (
        page.page_index != PAGE_INDEX
        or page.width != 595.0
        or page.height != 842.0
        or page.rotation_degrees != 0
    ):
        raise RuntimeError("retained extraction page geometry differs")

    layout = DeterministicLayoutProcessor().analyze_page(source, page)
    if (
        layout.result_id != EXPECTED_LAYOUT_RESULT_ID
        or len(layout.input_text_blocks) != EXPECTED_BLOCK_COUNT
    ):
        raise RuntimeError(
            "deterministic layout identity or block count differs"
        )

    mapping = LayoutPixelMapping.create(
        source_coordinate_system=layout.coordinate_system,
        requested_source_bounding_box=(0.0, 0.0, 595.0, 842.0),
        effective_source_bounding_box=(0.0, 0.0, 595.0, 842.0),
        pixel_to_source_matrix=(0.5, 0.0, 0.0, 0.5, 0.0, 0.0),
        pixel_rounding="retained-exact-scale-2",
        page_rotation_degrees=0,
        image_width=IMAGE_WIDTH,
        image_height=IMAGE_HEIGHT,
    )
    render = LayoutPageRenderEvidence.create(
        source_id=source.source_id,
        source_blob_id=source.blob_id,
        page_index=PAGE_INDEX,
        mapping=mapping,
        image_media_type="image/png",
        image_sha256=IMAGE_SHA256,
        renderer_name="retained-pymupdf-page-render",
        renderer_version="1",
        backend_name="pymupdf",
        backend_version="1.28.2",
        renderer_configuration_id="full-page-scale-2",
    )
    proposal_source = LayoutRegionProposalSource.create(
        detector_name="no-region-proposal-baseline",
        detector_version="1",
        resource_identity="ingestion-deterministic-layout-only",
        resource_sha256=None,
        configuration_id="garrigue-v7-page-7-no-proposals-v1",
    )
    review_request = LayoutReviewRequest.create(
        layout=layout,
        render=render,
        proposal_source=proposal_source,
        proposals=(),
    )
    case = DeterministicLayoutReviewActionizer().action(request=review_request)

    packet_bytes = exact_bytes(packet_path, PACKET_SHA256)
    parity = diagnostic_parity(
        packet_bytes=packet_bytes,
        layout_result_id=layout.result_id,
        case=case,
    )
    source_manifest = {
        "contract": "projectkoios.ingestion.garrigue-layout-source-manifest",
        "version": "1.0",
        "pdf": {
            "path": str(pdf_path),
            "sha256": PDF_SHA256,
            "byte_length": len(pdf_bytes),
        },
        "extraction": {
            "path": str(extraction_path),
            "sha256": EXTRACTION_SHA256,
            "byte_length": len(extraction_bytes),
            "manifest_id": extraction.manifest.manifest_id,
        },
        "image": {
            "path": str(image_path),
            "sha256": IMAGE_SHA256,
            "byte_length": len(image_bytes),
            "width": IMAGE_WIDTH,
            "height": IMAGE_HEIGHT,
        },
        "page_index": PAGE_INDEX,
        "incoming_block_count": len(layout.input_text_blocks),
        "layout_result_id": layout.result_id,
        "render_id": render.render_id,
        "case_id": case.case_id,
    }
    return PreparedGarrigueCase(
        case=case,
        image_bytes=image_bytes,
        source_manifest=source_manifest,
        diagnostic_parity=parity,
    )


def diagnostic_parity(
    *,
    packet_bytes: bytes,
    layout_result_id: str,
    case: LayoutReviewCase,
) -> dict[str, object]:
    """Compare the frozen References packet without deriving case authority."""
    packet = json.loads(packet_bytes.decode("utf-8", errors="strict"))
    if not isinstance(packet, dict) or set(packet) != {
        "contract",
        "machine_id",
        "pages",
        "source_id",
        "version",
    }:
        raise RuntimeError("diagnostic packet root differs")
    pages = packet["pages"]
    if not isinstance(pages, list) or len(pages) != 1:
        raise RuntimeError("diagnostic packet page set differs")
    page = pages[0]
    if not isinstance(page, dict):
        raise RuntimeError("diagnostic packet page differs")
    blocks = page.get("blocks")
    image = page.get("image")
    if not isinstance(blocks, list) or not isinstance(image, dict):
        raise RuntimeError("diagnostic packet evidence differs")
    expected_ids = list(case.request.layout.proposed_order)
    observed_ids = [
        block.get("block_id") if isinstance(block, dict) else None
        for block in blocks
    ]
    review_boxes = {
        review.block_id: (
            list(review.block_bounding_box_pixels)
            if review.block_bounding_box_pixels is not None
            else None
        )
        for review in case.block_reviews
    }
    expected_boxes = [review_boxes[block_id] for block_id in expected_ids]
    observed_boxes = [
        block.get("bounding_box_pixels") if isinstance(block, dict) else None
        for block in blocks
    ]
    checks = {
        "source_id": packet.get("source_id") == case.request.layout.source_id,
        "page_index": page.get("page_index") == PAGE_INDEX,
        "layout_result_id": page.get("result_id") == layout_result_id,
        "block_count": len(blocks) == EXPECTED_BLOCK_COUNT,
        "block_ids": observed_ids == expected_ids,
        "block_boxes": observed_boxes == expected_boxes,
        "image_sha256": image.get("sha256") == IMAGE_SHA256,
        "image_width": image.get("width") == IMAGE_WIDTH,
        "image_height": image.get("height") == IMAGE_HEIGHT,
    }
    if not all(checks.values()):
        raise RuntimeError(f"diagnostic packet parity differs: {checks}")
    return {
        "contract": "projectkoios.ingestion.layout-diagnostic-parity",
        "version": "1.0",
        "packet_sha256": PACKET_SHA256,
        "packet_role": "prototype_diagnostic_only",
        "checks": checks,
        "matched": True,
    }


def ensure_private_root(root: Path) -> Path:
    """Create or validate one private external artifact directory."""
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("artifact root must be a non-link directory")
    root.chmod(0o700)
    if stat.S_IMODE(root.stat().st_mode) != 0o700:
        raise RuntimeError("artifact root must have mode 0700")
    return root.resolve(strict=True)


def write_private(path: Path, content: bytes) -> None:
    """Create one immutable private artifact without replacing prior evidence."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.parent.chmod(0o700)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    path.chmod(0o600)


def canonical_bytes(value: object) -> bytes:
    return CanonicalJsonSerializer.serialize_bytes(value) + b"\n"


def execute_replicas(
    *,
    case: LayoutReviewCase,
    image_bytes: bytes,
    source_manifest: dict[str, object],
    diagnostic_parity_evidence: dict[str, object],
    artifact_root: Path,
    endpoint: str = "http://127.0.0.1:11434",
    transport: OllamaTransport | None = None,
    seeds: tuple[int, int, int] = REPLICA_SEEDS,
) -> GarrigueReplicaRun:
    """Execute exactly three invocations, then parse and resolve once."""
    if len(seeds) != 3 or len(set(seeds)) != 3:
        raise ValueError("exactly three distinct replica seeds are required")
    if sha256_bytes(image_bytes) != case.request.render.image_sha256:
        raise ValueError("image bytes differ from the review case")
    root = ensure_private_root(artifact_root)
    resource = LayoutAnnotationModelResource(
        provider_name="ollama",
        model_name=MODEL_NAME,
        model_version="qwen3.5-9b",
        model_sha256=SHA256Hash(MODEL_SHA256),
        runtime_name="ollama",
        runtime_version=RUNTIME_VERSION,
    )
    prompt = LayoutAnnotationModelPrompt.create(case=case)
    run_id = stable_id(
        "garrigue-layout-annotation-replica-run",
        "1.0",
        case.case_id,
        resource.resource_id,
        prompt.prompt_id,
        seeds,
    )
    run_root = root / run_id
    run_root.mkdir(mode=0o700)
    write_private(
        run_root / "source-manifest.json", canonical_bytes(source_manifest)
    )
    write_private(run_root / "review-case.json", canonical_bytes(case))
    write_private(
        run_root / "diagnostic-parity.json",
        canonical_bytes(diagnostic_parity_evidence),
    )

    image_reference = ManagedArtifactReference(
        sha256=SHA256Hash(case.request.render.image_sha256),
        byte_length=len(image_bytes),
        media_type=ManagedArtifactMediaType.IMAGE_PNG,
    )
    annotator = OllamaLayoutAnnotator(
        endpoint=endpoint,
        image_byte_resolver=lambda reference: (
            image_bytes if reference == image_reference else None
        ),
        transport=transport,
        context_tokens=32_768,
        output_tokens=8_192,
        read_timeout_seconds=300.0,
    )
    parser = LayoutModelResponseParser()
    parsing_results: list[LayoutModelResponseParsingResult] = []
    for replica_index, seed in enumerate(seeds):
        request = LayoutAnnotationModelRequest(
            case=case,
            resource=resource,
            image=image_reference,
            prompt=prompt,
            configuration=LayoutAnnotationModelConfiguration(
                temperature=0.0,
                seed=seed,
                maximum_response_bytes=256_000,
            ),
            replica_index=replica_index,
        )
        invocation = annotator.action(request=request)
        replica_root = run_root / f"replica-{replica_index}"
        write_private(
            replica_root / "invocation.json", canonical_bytes(invocation)
        )
        if invocation.raw_response_bytes is not None:
            write_private(
                replica_root / "raw-response.json",
                invocation.raw_response_bytes,
            )
        parsing = parser.action(
            request=LayoutModelResponseParsingRequest(invocation=invocation)
        )
        write_private(replica_root / "parsing.json", canonical_bytes(parsing))
        parsing_results.append(parsing)

    resolution = LayoutModelAnnotationResolutionActionizer().action(
        request=LayoutModelAnnotationResolutionRequest(
            case=case,
            policy=LayoutModelAnnotationResolutionPolicy(),
            parsing_results=tuple(parsing_results),
        )
    )
    write_private(run_root / "resolution.json", canonical_bytes(resolution))
    final_review = None
    if resolution.status is LayoutModelAnnotationResolutionStatus.ADMITTED:
        final_review = LayoutHumanFinalReviewEvidence(
            resolution=resolution,
            status=LayoutHumanFinalReviewStatus.NOT_HUMAN_REVIEWED,
        )
        write_private(
            run_root / "human-review.json", canonical_bytes(final_review)
        )

    artifact_identities = {
        str(path.relative_to(run_root)): {
            "sha256": sha256_bytes(path.read_bytes()),
            "byte_length": path.stat().st_size,
        }
        for path in sorted(run_root.rglob("*"))
        if path.is_file()
    }
    summary: dict[str, object] = {
        "contract": "projectkoios.ingestion.garrigue-layout-annotation-run",
        "version": "1.0",
        "run_id": run_id,
        "case_id": case.case_id,
        "layout_result_id": case.layout_result_id,
        "render_id": case.request.render.render_id,
        "resource_id": resource.resource_id,
        "prompt_id": prompt.prompt_id,
        "replica_seeds": list(seeds),
        "invocation_ids": [result.invocation_id for result in parsing_results],
        "parsing_result_ids": [result.result_id for result in parsing_results],
        "parsing_statuses": [result.status.value for result in parsing_results],
        "candidate_ids": [
            None if result.candidate is None else result.candidate.candidate_id
            for result in parsing_results
        ],
        "resolution_id": resolution.result_id,
        "resolution_status": resolution.status.value,
        "resolution_candidate_id": (
            None
            if resolution.candidate is None
            else resolution.candidate.candidate_id
        ),
        "human_review_id": (
            None if final_review is None else final_review.review_id
        ),
        "human_review_status": (
            "not_applicable_unresolved"
            if final_review is None
            else final_review.status.value
        ),
        "authority": "model_authored_non_authoritative",
        "admission": (
            "automated_unreviewed"
            if resolution.status
            is LayoutModelAnnotationResolutionStatus.ADMITTED
            else "not_admitted_unresolved"
        ),
        "artifact_identities": artifact_identities,
    }
    write_private(run_root / "summary.json", canonical_bytes(summary))
    return GarrigueReplicaRun(
        run_id=run_id,
        run_root=run_root,
        resolution=resolution,
        final_review=final_review,
        summary=summary,
    )


def run(arguments: argparse.Namespace) -> GarrigueReplicaRun:
    prepared = prepare_garrigue_case(
        pdf_path=arguments.pdf,
        extraction_path=arguments.extraction,
        image_path=arguments.image,
        packet_path=arguments.packet,
    )
    return execute_replicas(
        case=prepared.case,
        image_bytes=prepared.image_bytes,
        source_manifest=prepared.source_manifest,
        diagnostic_parity_evidence=prepared.diagnostic_parity,
        artifact_root=arguments.artifact_root,
        endpoint=arguments.endpoint,
    )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--artifact-root", type=Path, required=True)
    value.add_argument("--pdf", type=Path, default=DEFAULT_PDF)
    value.add_argument("--extraction", type=Path, default=DEFAULT_EXTRACTION)
    value.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    value.add_argument("--packet", type=Path, default=DEFAULT_PACKET)
    value.add_argument("--endpoint", default="http://127.0.0.1:11434")
    return value


def main() -> int:
    result = run(parser().parse_args())
    print(CanonicalJsonSerializer.serialize_text(result.summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
