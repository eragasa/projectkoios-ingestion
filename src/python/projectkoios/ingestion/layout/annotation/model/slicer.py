"""Deterministic overlap-connected model-scope slicing."""

from __future__ import annotations

import hashlib
import io
import math
from dataclasses import dataclass

from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.render.mapping import LayoutBoundingBox
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.sha256.hash import SHA256Hash


@dataclass(frozen=True, slots=True)
class LayoutAnnotationModelScopeSlice:
    """Pair one immutable scope identity with its exact derived crop bytes."""

    scope: LayoutAnnotationModelScope
    image_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.scope) is not LayoutAnnotationModelScope:
            raise TypeError("scope must be LayoutAnnotationModelScope")
        if type(self.image_bytes) is not bytes or not self.image_bytes:
            raise ValueError("image_bytes must be nonempty exact bytes")
        if len(self.image_bytes) != self.scope.image.byte_length:
            raise ValueError("crop byte length differs from scope identity")
        if (
            hashlib.sha256(self.image_bytes).hexdigest()
            != self.scope.image.sha256
        ):
            raise ValueError("crop digest differs from scope identity")


@dataclass(frozen=True, slots=True)
class LayoutAnnotationModelScopeSlicerConfiguration:
    """Bound deterministic overlap-component selection and crop padding."""

    minimum_blocks: int = 2
    maximum_blocks: int = 16
    padding_pixels: int = 12

    def __post_init__(self) -> None:
        if type(self.minimum_blocks) is not int or self.minimum_blocks < 2:
            raise ValueError(
                "minimum_blocks must be an integer of at least two"
            )
        if (
            type(self.maximum_blocks) is not int
            or self.maximum_blocks < self.minimum_blocks
            or self.maximum_blocks > 256
        ):
            raise ValueError("maximum_blocks is outside the supported range")
        if (
            type(self.padding_pixels) is not int
            or self.padding_pixels < 0
            or self.padding_pixels > 256
        ):
            raise ValueError("padding_pixels is outside the supported range")


class DeterministicLayoutAnnotationModelScopeSlicer:
    """Derive bounded scopes solely from Ingestion-owned overlap geometry."""

    __slots__ = ("_configuration",)

    def __init__(
        self,
        configuration: LayoutAnnotationModelScopeSlicerConfiguration
        | None = None,
    ) -> None:
        self._configuration = (
            configuration or LayoutAnnotationModelScopeSlicerConfiguration()
        )

    def slice(
        self,
        *,
        case: LayoutReviewCase,
        full_page_image_bytes: bytes,
    ) -> tuple[LayoutAnnotationModelScopeSlice, ...]:
        """Return bounded overlap-connected scopes in canonical order."""
        if type(case) is not LayoutReviewCase:
            raise TypeError("case must be LayoutReviewCase")
        if (
            type(full_page_image_bytes) is not bytes
            or not full_page_image_bytes
        ):
            raise ValueError("full_page_image_bytes must be nonempty bytes")
        render = case.request.render
        if (
            hashlib.sha256(full_page_image_bytes).hexdigest()
            != render.image_sha256
        ):
            raise ValueError(
                "full-page image digest differs from parent render"
            )
        image = self.load_image(full_page_image_bytes)
        if image.size != (render.image_width, render.image_height):
            raise ValueError(
                "full-page image dimensions differ from parent render"
            )
        review_by_id = {
            review.block_id: review for review in case.block_reviews
        }
        ordered_ids = tuple(
            block.block_id for block in case.request.layout.input_text_blocks
        )
        boxes = {
            block_id: review_by_id[block_id].block_bounding_box_pixels
            for block_id in ordered_ids
        }
        if any(box is None for box in boxes.values()):
            raise ValueError("parent case contains unmapped block geometry")
        components = self.overlap_components(
            ordered_ids,
            {
                block_id: box
                for block_id, box in boxes.items()
                if box is not None
            },
        )
        bounded = tuple(
            component
            for component in components
            if self._configuration.minimum_blocks
            <= len(component)
            <= self._configuration.maximum_blocks
        )
        slices = tuple(
            self.build_slice(
                case=case,
                image=image,
                component=component,
                boxes={
                    block_id: box
                    for block_id, box in boxes.items()
                    if box is not None
                },
            )
            for component in bounded
        )
        return tuple(
            sorted(
                slices,
                key=lambda item: (
                    len(item.scope.block_ids),
                    item.scope.full_page_crop_box_pixels[1],
                    item.scope.full_page_crop_box_pixels[0],
                    item.scope.block_ids,
                ),
            )
        )

    @staticmethod
    def load_image(image_bytes: bytes):  # type: ignore[no-untyped-def]
        try:
            from PIL import Image
        except ImportError as error:
            raise RuntimeError(
                "Pillow is required for deterministic scope cropping"
            ) from error
        image = Image.open(io.BytesIO(image_bytes))
        image.load()
        if image.format != "PNG":
            raise ValueError("scope slicer requires an exact PNG parent image")
        return image

    @classmethod
    def overlap_components(
        cls,
        ordered_ids: tuple[str, ...],
        boxes: dict[str, LayoutBoundingBox],
    ) -> tuple[tuple[str, ...], ...]:
        adjacent = {block_id: set[str]() for block_id in ordered_ids}
        for index, left_id in enumerate(ordered_ids):
            for right_id in ordered_ids[index + 1 :]:
                if cls.positive_overlap(boxes[left_id], boxes[right_id]):
                    adjacent[left_id].add(right_id)
                    adjacent[right_id].add(left_id)
        seen: set[str] = set()
        components: list[tuple[str, ...]] = []
        order = {block_id: index for index, block_id in enumerate(ordered_ids)}
        for block_id in ordered_ids:
            if block_id in seen:
                continue
            pending = [block_id]
            seen.add(block_id)
            component: list[str] = []
            while pending:
                current = pending.pop()
                component.append(current)
                for neighbor in sorted(
                    adjacent[current], key=order.__getitem__, reverse=True
                ):
                    if neighbor not in seen:
                        seen.add(neighbor)
                        pending.append(neighbor)
            components.append(tuple(sorted(component, key=order.__getitem__)))
        return tuple(components)

    @staticmethod
    def positive_overlap(
        left: LayoutBoundingBox,
        right: LayoutBoundingBox,
    ) -> bool:
        return min(left[2], right[2]) > max(left[0], right[0]) and min(
            left[3], right[3]
        ) > max(left[1], right[1])

    def build_slice(
        self,
        *,
        case: LayoutReviewCase,
        image,  # type: ignore[no-untyped-def]
        component: tuple[str, ...],
        boxes: dict[str, LayoutBoundingBox],
    ) -> LayoutAnnotationModelScopeSlice:
        selected_boxes = tuple(boxes[block_id] for block_id in component)
        crop = self.integer_crop(
            boxes=selected_boxes,
            image_width=case.request.render.image_width,
            image_height=case.request.render.image_height,
        )
        proposal_ids = tuple(
            proposal.proposal_id
            for proposal in case.request.proposals
            if self.box_inside(proposal.bounding_box_pixels, crop)
            and any(
                self.positive_overlap(proposal.bounding_box_pixels, box)
                for box in selected_boxes
            )
        )
        crop_image = image.crop(tuple(int(value) for value in crop))
        clean_image = crop_image.copy()
        clean_image.info.clear()
        output = io.BytesIO()
        clean_image.save(
            output,
            format="PNG",
            optimize=False,
            compress_level=9,
        )
        crop_bytes = output.getvalue()
        reference = ManagedArtifactReference(
            sha256=SHA256Hash(hashlib.sha256(crop_bytes).hexdigest()),
            byte_length=len(crop_bytes),
            media_type=ManagedArtifactMediaType.IMAGE_PNG,
        )
        source_crop = case.request.render.mapping.pixel_box_to_source_box(crop)
        render = case.request.render
        scope = LayoutAnnotationModelScope(
            case_id=case.case_id,
            parent_render_id=render.render_id,
            parent_image_width=render.image_width,
            parent_image_height=render.image_height,
            block_ids=component,
            proposal_ids=proposal_ids,
            full_page_crop_box_pixels=crop,
            source_crop_box=source_crop,
            image=reference,
            crop_to_full_page_pixel_matrix=(
                1.0,
                0.0,
                0.0,
                1.0,
                crop[0],
                crop[1],
            ),
            full_page_to_crop_pixel_matrix=(
                1.0,
                0.0,
                0.0,
                1.0,
                -crop[0],
                -crop[1],
            ),
        )
        scope.validate_against(case)
        return LayoutAnnotationModelScopeSlice(
            scope=scope,
            image_bytes=crop_bytes,
        )

    def integer_crop(
        self,
        *,
        boxes: tuple[LayoutBoundingBox, ...],
        image_width: int,
        image_height: int,
    ) -> LayoutBoundingBox:
        padding = self._configuration.padding_pixels
        return (
            float(max(0, math.floor(min(box[0] for box in boxes)) - padding)),
            float(max(0, math.floor(min(box[1] for box in boxes)) - padding)),
            float(
                min(
                    image_width,
                    math.ceil(max(box[2] for box in boxes)) + padding,
                )
            ),
            float(
                min(
                    image_height,
                    math.ceil(max(box[3] for box in boxes)) + padding,
                )
            ),
        )

    @staticmethod
    def box_inside(
        box: LayoutBoundingBox,
        container: LayoutBoundingBox,
    ) -> bool:
        return (
            container[0] <= box[0]
            and container[1] <= box[1]
            and box[2] <= container[2]
            and box[3] <= container[3]
        )
