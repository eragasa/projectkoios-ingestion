"""Pure derivation of strict model-response parsing evidence."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar, cast

from projectkoios.ingestion.json.error import JsonParseError
from projectkoios.ingestion.json.limits.definition import JsonLimits
from projectkoios.ingestion.json.limits.error import JsonLimitError
from projectkoios.ingestion.json.parser import JsonParser
from projectkoios.ingestion.json.value import JsonValue
from projectkoios.ingestion.layout.annotation.failure import (
    LayoutFailureAnnotation,
)
from projectkoios.ingestion.layout.annotation.kind import (
    LayoutAnnotationOutcome,
    LayoutFailureKind,
)
from projectkoios.ingestion.layout.annotation.model.candidate import (
    LayoutModelAnnotationCandidate,
)
from projectkoios.ingestion.layout.annotation.model.invocation import (
    LayoutAnnotationModelInvocationStatus,
)
from projectkoios.ingestion.layout.annotation.model.limitation import (
    LayoutModelAnnotationLimitation,
    LayoutModelAnnotationLimitationCode,
)
from projectkoios.ingestion.layout.annotation.model.parsing.request import (
    LayoutModelResponseParsingRequest,
)
from projectkoios.ingestion.layout.annotation.model.parsing.status import (
    LayoutModelResponseParsingStatus,
)
from projectkoios.ingestion.layout.annotation.model.scope import (
    LayoutAnnotationModelScope,
)
from projectkoios.ingestion.layout.annotation.order import (
    LayoutReadingOrderAnnotation,
)
from projectkoios.ingestion.layout.annotation.region import (
    LayoutRegionAnnotation,
)
from projectkoios.ingestion.layout.proposal.kind import LayoutRegionKind

EnumT = TypeVar("EnumT", bound=StrEnum)


class LayoutModelResponseSchemaError(ValueError):
    """Signal a closed-schema mismatch without retaining model text."""


@dataclass(frozen=True, slots=True)
class LayoutModelResponseInterpretation:
    """Expected parsing evidence derived from one exact invocation."""

    status: LayoutModelResponseParsingStatus
    candidate: LayoutModelAnnotationCandidate | None
    limitation: LayoutModelAnnotationLimitation | None


class LayoutModelResponseInterpreter:
    """Own strict bounded interpretation of exact raw model response bytes."""

    __slots__ = ()

    @classmethod
    def interpret(
        cls,
        request: LayoutModelResponseParsingRequest,
    ) -> LayoutModelResponseInterpretation:
        """Derive the only valid parsing outcome for one exact invocation."""
        if type(request) is not LayoutModelResponseParsingRequest:
            raise TypeError("request must be LayoutModelResponseParsingRequest")
        invocation = request.invocation
        if (
            invocation.status
            is not LayoutAnnotationModelInvocationStatus.COMPLETE
        ):
            return cls.rejected(
                request,
                LayoutModelAnnotationLimitationCode.INVOCATION_FAILED,
            )
        if invocation.raw_response_bytes is None:
            raise RuntimeError("complete invocation omitted raw response bytes")
        limits = JsonLimits(
            maximum_utf8_bytes=(
                invocation.request.configuration.maximum_response_bytes
            ),
            maximum_container_depth=16,
            maximum_items=200_000,
            maximum_string_bytes=64_000,
            maximum_total_string_bytes=(
                invocation.request.configuration.maximum_response_bytes
            ),
            maximum_number_characters=128,
        )
        try:
            value = JsonParser(limits).parse_bytes(
                invocation.raw_response_bytes
            )
        except JsonParseError, JsonLimitError:
            return cls.rejected(
                request,
                LayoutModelAnnotationLimitationCode.MALFORMED_JSON,
            )
        try:
            candidate = cls.parse_candidate(request, value)
        except LayoutModelResponseSchemaError:
            return cls.rejected(
                request,
                LayoutModelAnnotationLimitationCode.INVALID_SCHEMA,
            )
        except TypeError, ValueError:
            return cls.rejected(
                request,
                LayoutModelAnnotationLimitationCode.INVALID_ANNOTATION,
            )
        return LayoutModelResponseInterpretation(
            status=LayoutModelResponseParsingStatus.PARSED,
            candidate=candidate,
            limitation=None,
        )

    @staticmethod
    def rejected(
        request: LayoutModelResponseParsingRequest,
        code: LayoutModelAnnotationLimitationCode,
    ) -> LayoutModelResponseInterpretation:
        """Derive one invocation-bound rejected interpretation."""
        limitation = LayoutModelAnnotationLimitation(
            case_id=request.invocation.request.case.case_id,
            code=code,
            affected_invocation_ids=(request.invocation.invocation_id,),
        )
        return LayoutModelResponseInterpretation(
            status=LayoutModelResponseParsingStatus.REJECTED,
            candidate=None,
            limitation=limitation,
        )

    @classmethod
    def parse_candidate(
        cls,
        request: LayoutModelResponseParsingRequest,
        value: JsonValue,
    ) -> LayoutModelAnnotationCandidate:
        """Decode one exact closed response object into domain values."""
        root = cls.require_object(
            value,
            {
                "schema_version",
                "outcome",
                "regions",
                "order_edges",
                "failures",
            },
        )
        if (
            type(root["schema_version"]) is not int
            or root["schema_version"] != 3
        ):
            raise LayoutModelResponseSchemaError(
                "schema_version must equal three"
            )
        scope = request.invocation.request.scope
        case = request.invocation.request.case
        outcome = cls.require_enum(root["outcome"], LayoutAnnotationOutcome)
        region_values = cls.require_array(root["regions"], len(scope.block_ids))
        regions = tuple(cls.parse_region(scope, item) for item in region_values)
        edge_values = cls.require_array(
            root["order_edges"],
            len(scope.block_ids) * (len(scope.block_ids) - 1),
        )
        order_edges = tuple(cls.parse_edge(scope, item) for item in edge_values)
        failure_values = cls.require_array(
            root["failures"],
            len(scope.block_ids) + len(scope.proposal_ids),
        )
        failures = tuple(
            cls.parse_failure(scope, item, regions) for item in failure_values
        )
        return LayoutModelAnnotationCandidate(
            case=case,
            outcome=outcome,
            regions=regions,
            order_edges=order_edges,
            failures=failures,
        )

    @staticmethod
    def require_object(
        value: JsonValue,
        exact_fields: set[str],
    ) -> dict[str, JsonValue]:
        """Require one object with exactly the declared field set."""
        if not isinstance(value, dict) or set(value) != exact_fields:
            raise LayoutModelResponseSchemaError(
                "response object fields do not match the schema"
            )
        return value

    @staticmethod
    def require_array(value: JsonValue, maximum: int) -> list[JsonValue]:
        """Require one bounded JSON array."""
        if not isinstance(value, list) or len(value) > maximum:
            raise LayoutModelResponseSchemaError(
                "response array is invalid or exceeds its limit"
            )
        return value

    @staticmethod
    def require_indexes(
        value: JsonValue,
        *,
        maximum_exclusive: int,
        name: str,
    ) -> tuple[int, ...]:
        """Require one unique bounded array of scope-local indexes."""
        if not isinstance(value, list) or len(value) > maximum_exclusive:
            raise LayoutModelResponseSchemaError(
                f"{name} exceeds its scope bound"
            )
        if any(type(index) is not int for index in value):
            raise LayoutModelResponseSchemaError(
                f"{name} must contain integers"
            )
        indexes = tuple(cast(list[int], value))
        if len(set(indexes)) != len(indexes):
            raise LayoutModelResponseSchemaError(
                f"{name} must contain unique indexes"
            )
        if any(index < 0 or index >= maximum_exclusive for index in indexes):
            raise LayoutModelResponseSchemaError(
                f"{name} contains an out-of-range index"
            )
        return indexes

    @staticmethod
    def require_enum(value: JsonValue, kind: type[EnumT]) -> EnumT:
        """Require one exact member of a closed string enumeration."""
        if not isinstance(value, str):
            raise LayoutModelResponseSchemaError("enum value must be text")
        try:
            return kind(value)
        except ValueError as error:
            raise LayoutModelResponseSchemaError(
                "enum value is outside the closed vocabulary"
            ) from error

    @classmethod
    def parse_region(
        cls,
        scope: LayoutAnnotationModelScope,
        value: JsonValue,
    ) -> LayoutRegionAnnotation:
        """Parse and map one crop-local region annotation."""
        item = cls.require_object(
            value,
            {"kind", "bounding_box_crop_pixels", "block_indexes"},
        )
        raw_box = item["bounding_box_crop_pixels"]
        if (
            not isinstance(raw_box, list)
            or len(raw_box) != 4
            or any(
                isinstance(coordinate, bool)
                or not isinstance(coordinate, int | float)
                for coordinate in raw_box
            )
        ):
            raise LayoutModelResponseSchemaError(
                "bounding_box_crop_pixels must contain four numbers"
            )
        box = cast(list[int | float], raw_box)
        block_indexes = cls.require_indexes(
            item["block_indexes"],
            maximum_exclusive=len(scope.block_ids),
            name="block_indexes",
        )
        block_ids = tuple(
            sorted(scope.block_ids[index] for index in block_indexes)
        )
        full_page_box = scope.crop_box_to_full_page_box(
            (
                float(box[0]),
                float(box[1]),
                float(box[2]),
                float(box[3]),
            )
        )
        return LayoutRegionAnnotation.create(
            case_id=scope.case_id,
            kind=cls.require_enum(item["kind"], LayoutRegionKind),
            bounding_box_pixels=full_page_box,
            block_ids=block_ids,
        )

    @classmethod
    def parse_edge(
        cls,
        scope: LayoutAnnotationModelScope,
        value: JsonValue,
    ) -> LayoutReadingOrderAnnotation:
        """Parse one directed reading-order edge."""
        item = cls.require_object(
            value,
            {"before_block_index", "after_block_index"},
        )
        before_indexes = cls.require_indexes(
            [item["before_block_index"]],
            maximum_exclusive=len(scope.block_ids),
            name="before_block_index",
        )
        after_indexes = cls.require_indexes(
            [item["after_block_index"]],
            maximum_exclusive=len(scope.block_ids),
            name="after_block_index",
        )
        before_index = before_indexes[0]
        after_index = after_indexes[0]
        if before_index == after_index:
            raise LayoutModelResponseSchemaError(
                "reading-order edge endpoints must differ"
            )
        return LayoutReadingOrderAnnotation.create(
            case_id=scope.case_id,
            before_block_id=scope.block_ids[before_index],
            after_block_id=scope.block_ids[after_index],
        )

    @classmethod
    def parse_failure(
        cls,
        scope: LayoutAnnotationModelScope,
        value: JsonValue,
        regions: tuple[LayoutRegionAnnotation, ...],
    ) -> LayoutFailureAnnotation:
        """Parse one failure and resolve bounded region indexes."""
        item = cls.require_object(
            value,
            {
                "kind",
                "block_indexes",
                "proposal_indexes",
                "region_indexes",
            },
        )
        block_indexes = cls.require_indexes(
            item["block_indexes"],
            maximum_exclusive=len(scope.block_ids),
            name="block_indexes",
        )
        proposal_indexes = cls.require_indexes(
            item["proposal_indexes"],
            maximum_exclusive=len(scope.proposal_ids),
            name="proposal_indexes",
        )
        region_indexes = cls.require_indexes(
            item["region_indexes"],
            maximum_exclusive=len(regions),
            name="region_indexes",
        )
        block_ids = tuple(
            sorted(scope.block_ids[index] for index in block_indexes)
        )
        proposal_ids = tuple(
            sorted(scope.proposal_ids[index] for index in proposal_indexes)
        )
        return LayoutFailureAnnotation.create(
            case_id=scope.case_id,
            kind=cls.require_enum(item["kind"], LayoutFailureKind),
            block_ids=block_ids,
            proposal_ids=proposal_ids,
            region_annotation_ids=tuple(
                sorted(
                    regions[index].region_annotation_id
                    for index in region_indexes
                )
            ),
        )
