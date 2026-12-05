from __future__ import annotations

from dataclasses import replace

import pytest
from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.layout.annotation.model.prompt import (
    LayoutAnnotationModelPrompt,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.sha256.hash import SHA256Hash

from tests.projectkoios.ingestion.layout.review.layout_review_support import (
    LayoutReviewFixture,
)


def model_scope() -> LayoutAnnotationModelScope:
    _, _, _, case = LayoutReviewFixture().prepared_case()
    render = case.request.render
    block = case.block_reviews[0]
    assert block.block_bounding_box_pixels is not None
    crop = (10.0, 10.0, 90.0, 50.0)
    return LayoutAnnotationModelScope(
        case_id=case.case_id,
        parent_render_id=render.render_id,
        parent_image_width=render.image_width,
        parent_image_height=render.image_height,
        block_ids=(block.block_id,),
        proposal_ids=(case.proposal_ids[0],),
        full_page_crop_box_pixels=crop,
        source_crop_box=render.mapping.pixel_box_to_source_box(crop),
        image=ManagedArtifactReference(
            sha256=SHA256Hash("c" * 64),
            byte_length=512,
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


def test__LayoutAnnotationModelScope__round_trips_exact_json() -> None:
    scope = model_scope()

    wire = scope.to_json()
    restored = LayoutAnnotationModelScope.from_json(wire)

    assert restored == scope
    assert restored.to_dict() == scope.to_dict()
    assert restored.to_json() == wire
    assert restored.scope_id == scope.scope_id


def test__LayoutAnnotationModelScope__bounds_indexed_response_schema() -> None:
    scope = model_scope()
    schema = LayoutAnnotationModelPrompt.response_schema(scope)
    properties = schema["properties"]
    assert isinstance(properties, dict)

    assert properties["regions"]["maxItems"] == 1
    assert properties["order_edges"]["maxItems"] == 0
    assert properties["failures"]["maxItems"] == 2
    region_properties = properties["regions"]["items"]["properties"]
    assert region_properties["block_indexes"]["maxItems"] == 1
    failure_properties = properties["failures"]["items"]["properties"]
    assert failure_properties["proposal_indexes"]["maxItems"] == 1
    assert failure_properties["region_indexes"]["maxItems"] == 1


def test__LayoutAnnotationModelPrompt__states_delta_outcome_invariants() -> (
    None
):
    _, _, _, case = LayoutReviewFixture().prepared_case()
    prompt = LayoutAnnotationModelPrompt.create(case=case, scope=model_scope())

    assert prompt.prompt_version == "layout-annotation-indexed-scope-v4"
    assert "Emit corrections only" in prompt.text
    assert (
        "no_failure_observed: regions, order_edges, and failures must all be "
        "empty."
    ) in prompt.text
    assert (
        "correction_proposed: regions or order_edges must contain a correction."
        in prompt.text
    )
    assert (
        "failure_observed: failures must contain at least one failure "
        "annotation."
    ) in prompt.text


def test__LayoutAnnotationModelScope__maps_crop_and_full_page_boxes() -> None:
    scope = model_scope()

    assert scope.full_page_box_to_crop_box((20.0, 20.0, 40.0, 30.0)) == (
        10.0,
        10.0,
        30.0,
        20.0,
    )
    assert scope.crop_box_to_full_page_box((10.0, 10.0, 30.0, 20.0)) == (
        20.0,
        20.0,
        40.0,
        30.0,
    )


def test__LayoutAnnotationModelScope__rejects_identity_and_mapping_drift() -> (
    None
):
    scope = model_scope()
    value = dict(scope.to_dict())
    value["scope_id"] = "layout-annotation-model-scope:sha256:" + "0" * 64

    with pytest.raises(ValueError, match="identity does not match"):
        LayoutAnnotationModelScope.from_dict(value)
    with pytest.raises(ValueError, match="mapping differs from crop"):
        replace(
            scope,
            crop_to_full_page_pixel_matrix=(
                1.0,
                0.0,
                0.0,
                1.0,
                0.0,
                0.0,
            ),
        )
