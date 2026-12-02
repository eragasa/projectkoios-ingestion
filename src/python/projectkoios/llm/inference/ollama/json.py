"""Strict bounded JSON handling for untrusted Ollama responses."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class OllamaJsonLimits:
    """Hard parser bounds independent of application response schemas."""

    maximum_depth: int = 32
    maximum_items: int = 100_000
    maximum_string_bytes: int = 4_000_000
    maximum_total_string_bytes: int = 16_000_000
    maximum_number_characters: int = 128

    def __post_init__(self) -> None:
        maxima = {
            "maximum_depth": 64,
            "maximum_items": 1_000_000,
            "maximum_string_bytes": 16_000_000,
            "maximum_total_string_bytes": 32_000_000,
            "maximum_number_characters": 1_024,
        }
        for name, maximum in maxima.items():
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= maximum
            ):
                raise ValueError(f"{name} is outside its supported bound")
        if self.maximum_total_string_bytes < self.maximum_string_bytes:
            raise ValueError(
                "maximum_total_string_bytes cannot be smaller than "
                "maximum_string_bytes"
            )


_DEFAULT_JSON_LIMITS = OllamaJsonLimits()


class OllamaJsonError(ValueError):
    """Typed strict-JSON failure with a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_untrusted_text(
    *,
    context: str,
    value: str,
    maximum_bytes: int,
    allow_line_controls: bool,
) -> int:
    """Validate bounded UTF-8 text and return its byte length."""
    if not isinstance(value, str):
        raise OllamaJsonError(
            f"{context}.text_type", f"{context} text must be a string"
        )
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise OllamaJsonError(
            f"{context}.invalid_unicode", f"{context} contains invalid Unicode"
        ) from error
    if len(encoded) > maximum_bytes:
        raise OllamaJsonError(
            f"{context}.text_bytes", f"{context} text exceeds its byte limit"
        )
    allowed = {"\t", "\n", "\r"} if allow_line_controls else set()
    if any(
        (ord(character) < 32 and character not in allowed)
        or 127 <= ord(character) <= 159
        for character in value
    ):
        raise OllamaJsonError(
            f"{context}.control_character",
            f"{context} contains a forbidden control character",
        )
    return len(encoded)


def parse_strict_json_object(
    payload: bytes | str,
    *,
    context: str,
    limits: OllamaJsonLimits = _DEFAULT_JSON_LIMITS,
) -> dict[str, Any]:
    """Parse one duplicate-free, finite, bounded UTF-8 JSON object."""

    def issue(code: str, message: str) -> OllamaJsonError:
        return OllamaJsonError(f"{context}.{code}", f"{context} {message}")

    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise issue(
                    "duplicate_field", "contains a duplicate JSON field"
                )
            result[key] = value
        return result

    def parse_constant(value: str) -> object:
        raise issue(
            "non_rfc_constant", f"contains forbidden JSON constant {value}"
        )

    def parse_integer(value: str) -> int:
        if len(value.lstrip("-")) > limits.maximum_number_characters:
            raise issue("integer_limit", "contains an oversized integer")
        return int(value)

    def parse_float(value: str) -> float:
        if len(value) > limits.maximum_number_characters:
            raise issue("number_limit", "contains an oversized number")
        parsed = float(value)
        if not math.isfinite(parsed):
            raise issue("non_finite_number", "contains a non-finite number")
        return parsed

    try:
        if isinstance(payload, bytes):
            text = payload.decode("utf-8", errors="strict")
        elif isinstance(payload, str):
            payload.encode("utf-8", errors="strict")
            text = payload
        else:
            raise TypeError("JSON payload must be bytes or text")
        _validate_lexical_bounds(text, context=context, limits=limits)
        value = json.loads(
            text,
            object_pairs_hook=object_pairs,
            parse_constant=parse_constant,
            parse_int=parse_integer,
            parse_float=parse_float,
        )
        _validate_tree(value, context=context, limits=limits)
    except OllamaJsonError:
        raise
    except (
        UnicodeError,
        json.JSONDecodeError,
        RecursionError,
        TypeError,
        ValueError,
        OverflowError,
    ) as error:
        raise issue(
            "invalid_json", "is not valid bounded UTF-8 JSON"
        ) from error
    if not isinstance(value, dict):
        raise issue("not_object", "must be a JSON object")
    return value


def canonical_json_bytes(value: object) -> bytes:
    """Serialize supported JSON material deterministically."""
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _validate_lexical_bounds(
    text: str, *, context: str, limits: OllamaJsonLimits
) -> None:
    depth = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > limits.maximum_depth:
                raise OllamaJsonError(
                    f"{context}.depth_limit",
                    f"{context} exceeds the JSON depth limit",
                )
        elif character in "]}":
            depth -= 1
            if depth < 0:
                raise OllamaJsonError(
                    f"{context}.unbalanced_json",
                    f"{context} has unbalanced JSON containers",
                )
    if depth != 0 or in_string:
        raise OllamaJsonError(
            f"{context}.unbalanced_json",
            f"{context} has unbalanced JSON containers",
        )


def _validate_tree(
    value: object, *, context: str, limits: OllamaJsonLimits
) -> None:
    stack: list[tuple[object, int]] = [(value, 1)]
    item_count = 0
    total_string_bytes = 0
    while stack:
        item, depth = stack.pop()
        item_count += 1
        if item_count > limits.maximum_items:
            raise OllamaJsonError(
                f"{context}.item_limit",
                f"{context} exceeds the JSON item limit",
            )
        if depth > limits.maximum_depth:
            raise OllamaJsonError(
                f"{context}.depth_limit",
                f"{context} exceeds the JSON depth limit",
            )
        if isinstance(item, str):
            total_string_bytes += validate_untrusted_text(
                context=context,
                value=item,
                maximum_bytes=limits.maximum_string_bytes,
                allow_line_controls=True,
            )
            if total_string_bytes > limits.maximum_total_string_bytes:
                raise OllamaJsonError(
                    f"{context}.text_limit",
                    f"{context} exceeds the JSON text limit",
                )
        elif isinstance(item, dict):
            for key, child in item.items():
                stack.append((key, depth + 1))
                stack.append((child, depth + 1))
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
        elif item is None or type(item) in (bool, int, float):
            if isinstance(item, float) and not math.isfinite(item):
                raise OllamaJsonError(
                    f"{context}.non_finite_number",
                    f"{context} contains a non-finite number",
                )
        else:
            raise OllamaJsonError(
                f"{context}.unsupported_value",
                f"{context} contains an unsupported JSON value",
            )
