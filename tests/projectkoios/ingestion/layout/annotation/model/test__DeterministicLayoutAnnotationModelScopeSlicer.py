from __future__ import annotations

import hashlib
import io

from PIL import Image
from projectkoios.ingestion.integrations.layout_parser.actionizer import (
    LayoutParserRegionProposalActionizer,
)
from projectkoios.ingestion.integrations.layout_parser.request import (
    LayoutParserProposalRequest,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.annotation.model.slicer import (
    DeterministicLayoutAnnotationModelScopeSlicer,
    LayoutAnnotationModelScopeSlicerConfiguration,
)
from projectkoios.ingestion.layout.contracts import DeterministicLayoutProcessor
from projectkoios.ingestion.layout.render.evidence import (
    LayoutPageRenderEvidence,
)
from projectkoios.ingestion.layout.render.mapping import LayoutPixelMapping
from projectkoios.ingestion.layout.review.actionizer import (
    DeterministicLayoutReviewActionizer,
)
from projectkoios.ingestion.layout.review.configuration import (
    LayoutReviewConfiguration,
)
from projectkoios.ingestion.layout.review.request import LayoutReviewRequest
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.models import (
    ExtractedBlock,
    ExtractedPage,
    SourceDocument,
    SourceSpan,
)
from projectkoios.ingestion.pdf.models import PYMUPDF_COORDINATE_SYSTEM

from tests.projectkoios.ingestion.layout.review.layout_review_support import (
    LayoutReviewFixture,
)


def case_and_image() -> tuple[LayoutReviewCase, bytes]:
    source = SourceDocument.from_bytes(
        b"scope slicer fixture",
        source_id="fixture:scope-slicer",
        media_type="application/pdf",
        locator="fixture://scope-slicer.pdf",
    )
    source_boxes = (
        (10.0, 10.0, 40.0, 25.0),
        (30.0, 20.0, 60.0, 35.0),
        (10.0, 60.0, 30.0, 70.0),
        (20.0, 65.0, 40.0, 75.0),
        (35.0, 70.0, 50.0, 80.0),
        (70.0, 10.0, 80.0, 20.0),
    )
    blocks = tuple(
        ExtractedBlock.create(
            kind="text",
            source_spans=(
                SourceSpan(
                    source_id=source.source_id,
                    source_blob_id=source.blob_id,
                    page_index=0,
                    source_object_id=f"block:{index}",
                    bounding_box=box,
                ),
            ),
            extraction_method="fixture",
            confidence=1.0,
            text=f"block {index}",
        )
        for index, box in enumerate(source_boxes)
    )
    page = ExtractedPage(
        page_index=0,
        width=100.0,
        height=100.0,
        blocks=blocks,
        coordinate_system=PYMUPDF_COORDINATE_SYSTEM,
    )
    layout = DeterministicLayoutProcessor().analyze_page(source, page)
    output = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(
        output, format="PNG", optimize=False, compress_level=9
    )
    image_bytes = output.getvalue()
    mapping = LayoutPixelMapping.create(
        source_coordinate_system=layout.coordinate_system,
        requested_source_bounding_box=(0.0, 0.0, 100.0, 100.0),
        effective_source_bounding_box=(0.0, 0.0, 100.0, 100.0),
        pixel_to_source_matrix=(0.5, 0.0, 0.0, 0.5, 0.0, 0.0),
        pixel_rounding="fixture-exact",
        page_rotation_degrees=0,
        image_width=200,
        image_height=200,
    )
    render = LayoutPageRenderEvidence.create(
        source_id=layout.source_id,
        source_blob_id=layout.source_blob_id,
        page_index=layout.page_index,
        mapping=mapping,
        image_media_type="image/png",
        image_sha256=hashlib.sha256(image_bytes).hexdigest(),
        renderer_name="fixture-renderer",
        renderer_version="1",
        backend_name="fixture",
        backend_version="1",
        renderer_configuration_id="fixture-renderer:scale-2",
    )
    proposals = LayoutParserRegionProposalActionizer().action(
        request=LayoutParserProposalRequest.create(
            render=render,
            detections=(),
            configuration=LayoutReviewFixture().layout_parser_configuration(),
        )
    )
    case = DeterministicLayoutReviewActionizer().action(
        request=LayoutReviewRequest.create(
            layout=layout,
            render=render,
            proposal_source=proposals.proposal_source,
            proposals=(),
            configuration=LayoutReviewConfiguration(),
        )
    )
    return case, image_bytes


def test__slicer__derives_bounded_overlap_components() -> None:
    case, image_bytes = case_and_image()
    slicer = DeterministicLayoutAnnotationModelScopeSlicer(
        LayoutAnnotationModelScopeSlicerConfiguration(
            minimum_blocks=2,
            maximum_blocks=2,
            padding_pixels=6,
        )
    )

    slices = slicer.slice(case=case, full_page_image_bytes=image_bytes)

    assert len(slices) == 1
    selected = slices[0]
    assert selected.scope.block_ids == tuple(
        block.block_id for block in case.request.layout.input_text_blocks[:2]
    )
    assert selected.scope.proposal_ids == ()
    assert selected.scope.full_page_crop_box_pixels == (
        14.0,
        14.0,
        126.0,
        76.0,
    )
    with Image.open(io.BytesIO(selected.image_bytes)) as crop:
        assert crop.size == (112, 62)
    assert hashlib.sha256(selected.image_bytes).hexdigest() == (
        selected.scope.image.sha256
    )
    selected.scope.validate_against(case)
    assert (
        LayoutAnnotationModelScope.from_json(selected.scope.to_json())
        == selected.scope
    )


def test__slicer__is_byte_deterministic() -> None:
    case, image_bytes = case_and_image()
    slicer = DeterministicLayoutAnnotationModelScopeSlicer(
        LayoutAnnotationModelScopeSlicerConfiguration(maximum_blocks=3)
    )

    first = slicer.slice(case=case, full_page_image_bytes=image_bytes)
    second = slicer.slice(case=case, full_page_image_bytes=image_bytes)

    assert tuple(item.scope.scope_id for item in first) == tuple(
        item.scope.scope_id for item in second
    )
    assert tuple(item.image_bytes for item in first) == tuple(
        item.image_bytes for item in second
    )
