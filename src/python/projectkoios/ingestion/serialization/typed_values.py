"""Typed values supported by Ingestion canonical record boundaries."""

from __future__ import annotations

from collections.abc import Mapping

type SerializableScalar = None | bool | int | float | str
type SerializableValue = (
    SerializableScalar
    | list[SerializableValue]
    | tuple[SerializableValue, ...]
    | Mapping[str, SerializableValue]
)
