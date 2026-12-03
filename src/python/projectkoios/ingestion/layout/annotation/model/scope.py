"""Serializable bounded model view over one parent layout-review case."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar, cast

from projectkoios.ingestion.artifact.managed.media.type import (
    ManagedArtifactMediaType,
)
from projectkoios.ingestion.artifact.managed.reference import (
    ManagedArtifactReference,
)
from projectkoios.ingestion.identity import stable_id
from projectkoios.ingestion.layout.render.mapping import (
    LayoutAffineMatrix,
    LayoutBoundingBox,
)
from projectkoios.ingestion.layout.review.result import LayoutReviewCase
from projectkoios.ingestion.layout.validation.value import LayoutValueValidation
from projectkoios.ingestion.serialization.records import SemanticTypedRecord
from projectkoios.ingestion.serialization.typed_values import SerializableValue
from projectkoios.ingestion.sha256.hash import SHA256Hash


@dataclass(frozen=True, slots=True)
class LayoutAnnotationModelScope(SemanticTypedRecord):
    """Bind a crop-local model view to one exact parent-case identity."""

    CONTRACT_NAME: ClassVar[str] = "layout-annotation-model-scope"
    CONTRACT_VERSION: ClassVar[str] = "1.0"

    case_id: str
    parent_render_id: str
    parent_image_width: int
    parent_image_height: int
    block_ids: tuple[str, ...]
    proposal_ids: tuple[str, ...]
    full_page_crop_box_pixels: LayoutBoundingBox
    source_crop_box: LayoutBoundingBox
    image: ManagedArtifactReference
    crop_to_full_page_pixel_matrix: LayoutAffineMatrix
    full_page_to_crop_pixel_matrix: LayoutAffineMatrix
    scope_id: str = field(init=False)

    def __post_init__(self) -> None:
        case_id = LayoutValueValidation.require_text("case_id", self.case_id)
        render_id = LayoutValueValidation.require_text(
            "parent_render_id", self.parent_render_id
        )
        width = LayoutValueValidation.require_positive_integer(
            "parent_image_width", self.parent_image_width
        )
        height = LayoutValueValidation.require_positive_integer(
            "parent_image_height", self.parent_image_height
        )
        block_ids = self.identity_subset("block_ids", self.block_ids, False)
        proposal_ids = self.identity_subset(
            "proposal_ids", self.proposal_ids, True
        )
        crop = LayoutValueValidation.require_box(
            "full_page_crop_box_pixels", self.full_page_crop_box_pixels
        )
        if any(not float(value).is_integer() for value in crop):
            raise ValueError("full-page crop edges must be exact integers")
        if (
            crop[0] < 0.0
            or crop[1] < 0.0
            or crop[2] > width
            or crop[3] > height
        ):
            raise ValueError("full-page crop exceeds the parent render")
        source_crop = LayoutValueValidation.require_box(
            "source_crop_box", self.source_crop_box
        )
        if type(self.image) is not ManagedArtifactReference:
            raise TypeError("image must be ManagedArtifactReference")
        crop_to_full = (1.0, 0.0, 0.0, 1.0, crop[0], crop[1])
        full_to_crop = (1.0, 0.0, 0.0, 1.0, -crop[0], -crop[1])
        if self.crop_to_full_page_pixel_matrix != crop_to_full:
            raise ValueError("crop-to-full-page mapping differs from crop")
        if self.full_page_to_crop_pixel_matrix != full_to_crop:
            raise ValueError("full-page-to-crop mapping differs from crop")
        object.__setattr__(self, "case_id", case_id)
        object.__setattr__(self, "parent_render_id", render_id)
        object.__setattr__(self, "parent_image_width", width)
        object.__setattr__(self, "parent_image_height", height)
        object.__setattr__(self, "block_ids", block_ids)
        object.__setattr__(self, "proposal_ids", proposal_ids)
        object.__setattr__(self, "full_page_crop_box_pixels", crop)
        object.__setattr__(self, "source_crop_box", source_crop)
        object.__setattr__(
            self,
            "scope_id",
            stable_id(
                self.CONTRACT_NAME,
                self.CONTRACT_VERSION,
                case_id,
                render_id,
                width,
                height,
                block_ids,
                proposal_ids,
                crop,
                source_crop,
                self.image.artifact_id,
                self.crop_to_full_page_pixel_matrix,
                self.full_page_to_crop_pixel_matrix,
            ),
        )

    @staticmethod
    def identity_subset(
        name: str,
        value: object,
        allow_empty: bool,
    ) -> tuple[str, ...]:
        if not isinstance(value, tuple) or any(
            not isinstance(item, str) or not item for item in value
        ):
            raise TypeError(f"{name} must be a tuple of nonempty strings")
        if not allow_empty and not value:
            raise ValueError(f"{name} must not be empty")
        if len(set(value)) != len(value):
            raise ValueError(f"{name} must not contain duplicates")
        return cast(tuple[str, ...], value)

    @property
    def crop_width(self) -> int:
        return int(
            self.full_page_crop_box_pixels[2]
            - self.full_page_crop_box_pixels[0]
        )

    @property
    def crop_height(self) -> int:
        return int(
            self.full_page_crop_box_pixels[3]
            - self.full_page_crop_box_pixels[1]
        )

    def validate_against(self, case: LayoutReviewCase) -> None:
        """Validate this locator-free scope against its exact parent case."""
        if type(case) is not LayoutReviewCase:
            raise TypeError("case must be LayoutReviewCase")
        render = case.request.render
        if (
            self.case_id != case.case_id
            or self.parent_render_id != render.render_id
            or self.parent_image_width != render.image_width
            or self.parent_image_height != render.image_height
        ):
            raise ValueError(
                "scope parent identity differs from the review case"
            )
        if self.image.media_type.value != render.image_media_type:
            raise ValueError(
                "scope image media type differs from parent render"
            )
        if self.source_crop_box != render.mapping.pixel_box_to_source_box(
            self.full_page_crop_box_pixels
        ):
            raise ValueError("scope source crop differs from parent mapping")
        available_blocks = tuple(
            block.block_id for block in case.request.layout.input_text_blocks
        )
        expected_blocks = tuple(
            block_id
            for block_id in available_blocks
            if block_id in set(self.block_ids)
        )
        if expected_blocks != self.block_ids:
            raise ValueError("scope blocks are not a parent-ordered subset")
        review_by_id = {
            review.block_id: review for review in case.block_reviews
        }
        for block_id in self.block_ids:
            box = review_by_id[block_id].block_bounding_box_pixels
            if box is None or not self.contains_full_page_box(box):
                raise ValueError("scoped block geometry exceeds the crop")
        available_proposals = tuple(
            proposal.proposal_id for proposal in case.request.proposals
        )
        expected_proposals = tuple(
            proposal_id
            for proposal_id in available_proposals
            if proposal_id in set(self.proposal_ids)
        )
        if expected_proposals != self.proposal_ids:
            raise ValueError("scope proposals are not a parent-ordered subset")
        proposal_by_id = {
            proposal.proposal_id: proposal
            for proposal in case.request.proposals
        }
        if any(
            not self.contains_full_page_box(
                proposal_by_id[proposal_id].bounding_box_pixels
            )
            for proposal_id in self.proposal_ids
        ):
            raise ValueError("scoped proposal geometry exceeds the crop")

    def contains_full_page_box(self, box: LayoutBoundingBox) -> bool:
        value = LayoutValueValidation.require_box("full_page_box", box)
        crop = self.full_page_crop_box_pixels
        return (
            crop[0] <= value[0]
            and crop[1] <= value[1]
            and value[2] <= crop[2]
            and value[3] <= crop[3]
        )

    def full_page_box_to_crop_box(
        self, box: LayoutBoundingBox
    ) -> LayoutBoundingBox:
        value = LayoutValueValidation.require_box("full_page_box", box)
        if not self.contains_full_page_box(value):
            raise ValueError("full-page box exceeds the scope crop")
        x0 = self.full_page_crop_box_pixels[0]
        y0 = self.full_page_crop_box_pixels[1]
        return (value[0] - x0, value[1] - y0, value[2] - x0, value[3] - y0)

    def crop_box_to_full_page_box(
        self, box: LayoutBoundingBox
    ) -> LayoutBoundingBox:
        value = LayoutValueValidation.require_box("crop_box", box)
        if (
            value[0] < 0.0
            or value[1] < 0.0
            or value[2] > self.crop_width
            or value[3] > self.crop_height
        ):
            raise ValueError("crop box exceeds the scoped image")
        x0 = self.full_page_crop_box_pixels[0]
        y0 = self.full_page_crop_box_pixels[1]
        return (value[0] + x0, value[1] + y0, value[2] + x0, value[3] + y0)

    def mapping(self) -> Mapping[str, SerializableValue]:
        return {
            "contract_name": self.CONTRACT_NAME,
            "contract_version": self.CONTRACT_VERSION,
            "scope_id": self.scope_id,
            "case_id": self.case_id,
            "parent_render_id": self.parent_render_id,
            "parent_image_width": self.parent_image_width,
            "parent_image_height": self.parent_image_height,
            "block_ids": list(self.block_ids),
            "proposal_ids": list(self.proposal_ids),
            "full_page_crop_box_pixels": list(self.full_page_crop_box_pixels),
            "source_crop_box": list(self.source_crop_box),
            "image": {
                "sha256": self.image.sha256,
                "byte_length": self.image.byte_length,
                "media_type": self.image.media_type.value,
                "artifact_id": self.image.artifact_id,
            },
            "crop_to_full_page_pixel_matrix": list(
                self.crop_to_full_page_pixel_matrix
            ),
            "full_page_to_crop_pixel_matrix": list(
                self.full_page_to_crop_pixel_matrix
            ),
        }

    @classmethod
    def from_mapping_values(
        cls, values: Mapping[str, SerializableValue]
    ) -> LayoutAnnotationModelScope:
        expected = {
            "contract_name",
            "contract_version",
            "scope_id",
            "case_id",
            "parent_render_id",
            "parent_image_width",
            "parent_image_height",
            "block_ids",
            "proposal_ids",
            "full_page_crop_box_pixels",
            "source_crop_box",
            "image",
            "crop_to_full_page_pixel_matrix",
            "full_page_to_crop_pixel_matrix",
        }
        if set(values) != expected:
            raise ValueError("layout model scope fields do not match")
        if values["contract_name"] != cls.CONTRACT_NAME:
            raise ValueError("layout model scope contract name does not match")
        if values["contract_version"] != cls.CONTRACT_VERSION:
            raise ValueError("unsupported layout model scope contract version")
        image_value = values["image"]
        if not isinstance(image_value, dict) or set(image_value) != {
            "sha256",
            "byte_length",
            "media_type",
            "artifact_id",
        }:
            raise ValueError("layout model scope image fields do not match")
        media_type = image_value["media_type"]
        if not isinstance(media_type, str):
            raise TypeError("image media_type must be a string")
        image = ManagedArtifactReference(
            sha256=SHA256Hash(cast(str, image_value["sha256"])),
            byte_length=cast(int, image_value["byte_length"]),
            media_type=ManagedArtifactMediaType(media_type),
        )
        if image.artifact_id != image_value["artifact_id"]:
            raise ValueError("layout model scope image identity does not match")
        scope = cls(
            case_id=cast(str, values["case_id"]),
            parent_render_id=cast(str, values["parent_render_id"]),
            parent_image_width=cast(int, values["parent_image_width"]),
            parent_image_height=cast(int, values["parent_image_height"]),
            block_ids=cls.tuple_of_strings("block_ids", values["block_ids"]),
            proposal_ids=cls.tuple_of_strings(
                "proposal_ids", values["proposal_ids"]
            ),
            full_page_crop_box_pixels=cast(
                LayoutBoundingBox,
                cls.number_tuple(
                    "full_page_crop_box_pixels",
                    values["full_page_crop_box_pixels"],
                ),
            ),
            source_crop_box=cast(
                LayoutBoundingBox,
                cls.number_tuple("source_crop_box", values["source_crop_box"]),
            ),
            image=image,
            crop_to_full_page_pixel_matrix=cast(
                LayoutAffineMatrix,
                cls.number_tuple(
                    "crop_to_full_page_pixel_matrix",
                    values["crop_to_full_page_pixel_matrix"],
                    length=6,
                ),
            ),
            full_page_to_crop_pixel_matrix=cast(
                LayoutAffineMatrix,
                cls.number_tuple(
                    "full_page_to_crop_pixel_matrix",
                    values["full_page_to_crop_pixel_matrix"],
                    length=6,
                ),
            ),
        )
        if scope.scope_id != values["scope_id"]:
            raise ValueError("layout model scope identity does not match")
        return scope

    @staticmethod
    def tuple_of_strings(
        name: str, value: SerializableValue
    ) -> tuple[str, ...]:
        if not isinstance(value, list) or any(
            not isinstance(item, str) for item in value
        ):
            raise TypeError(f"{name} must be an array of strings")
        return tuple(cast(list[str], value))

    @staticmethod
    def number_tuple(
        name: str,
        value: SerializableValue,
        *,
        length: int = 4,
    ) -> tuple[float, ...]:
        if (
            not isinstance(value, list)
            or len(value) != length
            or any(
                isinstance(item, bool) or not isinstance(item, int | float)
                for item in value
            )
        ):
            raise TypeError(f"{name} must contain exactly {length} numbers")
        return tuple(float(item) for item in cast(list[int | float], value))
