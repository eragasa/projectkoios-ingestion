from __future__ import annotations

from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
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
from projectkoios.ingestion.sha256.hash import SHA256Hash

from tests.projectkoios.ingestion.layout.review.layout_review_support import (
    LayoutReviewFixture,
)


def test__LayoutModelResponseParser__maps_crop_geometry_to_parent_page() -> (
    None
):
    _, _, _, case = LayoutReviewFixture().prepared_case()
    render = case.request.render
    block_id = case.block_reviews[0].block_id
    proposal_id = case.proposal_ids[0]
    crop = (10.0, 10.0, 90.0, 50.0)
    scope = LayoutAnnotationModelScope(
        case_id=case.case_id,
        parent_render_id=render.render_id,
        parent_image_width=render.image_width,
        parent_image_height=render.image_height,
        block_ids=(block_id,),
        proposal_ids=(proposal_id,),
        full_page_crop_box_pixels=crop,
        source_crop_box=render.mapping.pixel_box_to_source_box(crop),
        image=ManagedArtifactReference(
            sha256=SHA256Hash("e" * 64),
            byte_length=1_024,
            media_type=ManagedArtifactMediaType.IMAGE_PNG,
        ),
        crop_to_full_page_pixel_matrix=(1.0, 0.0, 0.0, 1.0, 10.0, 10.0),
        full_page_to_crop_pixel_matrix=(
            1.0,
            0.0,
            0.0,
            1.0,
            -10.0,
            -10.0,
        ),
    )
    prompt = LayoutAnnotationModelPrompt.create(case=case, scope=scope)
    request = LayoutAnnotationModelRequest(
        case=case,
        scope=scope,
        resource=LayoutAnnotationModelResource(
            provider_name="fixture-provider",
            model_name="fixture-model",
            model_version="1",
            model_sha256=SHA256Hash("f" * 64),
            runtime_name="fixture-runtime",
            runtime_version="1",
        ),
        prompt=prompt,
        configuration=LayoutAnnotationModelConfiguration(),
        replica_index=0,
    )
    response = CanonicalJsonSerializer.serialize_bytes(
        {
            "schema_version": 2,
            "case_id": case.case_id,
            "scope_id": scope.scope_id,
            "outcome": "correction_proposed",
            "regions": [
                {
                    "kind": "text",
                    "bounding_box_crop_pixels": [10.0, 10.0, 70.0, 30.0],
                    "block_ids": [block_id],
                }
            ],
            "order_edges": [],
            "failures": [],
        }
    )
    invocation = LayoutAnnotationModelInvocationResult(
        request=request,
        status=LayoutAnnotationModelInvocationStatus.COMPLETE,
        request_document_bytes=request.document_bytes(),
        raw_response_bytes=response,
        failure_kind=None,
        failure_code=None,
    )

    result = LayoutModelResponseParser().action(
        request=LayoutModelResponseParsingRequest(invocation=invocation)
    )

    assert result.status is LayoutModelResponseParsingStatus.PARSED
    assert result.candidate is not None
    assert result.candidate.regions[0].bounding_box_pixels == (
        20.0,
        20.0,
        80.0,
        40.0,
    )
