"""Generic JSON actions for mappings of typed Ingestion values."""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from projectkoios.ingestion.json.canonical import CanonicalJsonSerializer
from projectkoios.ingestion.json.limits.definition import JsonLimits
from projectkoios.ingestion.json.parser import JsonParser

from .contracts import JsonDeserializer, JsonSerializer
from .typed_values import SerializableValue

MAXIMUM_TYPED_JSON_BYTES = 2_000_000


class TypedJsonMappingSerializer(
    JsonSerializer[Mapping[str, SerializableValue], bytes]
):
    """Serialize one typed mapping to canonical JSON bytes."""

    __slots__ = ()

    def serialize(self, record: Mapping[str, SerializableValue]) -> bytes:
        """Serialize a typed mapping to canonical UTF-8 JSON bytes."""
        if not isinstance(record, Mapping):
            raise TypeError("record must be a mapping")
        return CanonicalJsonSerializer.serialize_bytes(dict(record))


class TypedJsonMappingDeserializer(
    JsonDeserializer[Mapping[str, SerializableValue], bytes]
):
    """Deserialize bounded canonical JSON bytes to one typed mapping."""

    __slots__ = ()

    def deserialize(self, wire: bytes) -> Mapping[str, SerializableValue]:
        """Deserialize exact UTF-8 JSON bytes without domain defaults."""
        if type(wire) is not bytes:
            raise TypeError("wire must be bytes")
        value = JsonParser(
            JsonLimits(
                maximum_utf8_bytes=MAXIMUM_TYPED_JSON_BYTES,
                maximum_container_depth=32,
                maximum_items=100_000,
                maximum_string_bytes=MAXIMUM_TYPED_JSON_BYTES,
                maximum_total_string_bytes=MAXIMUM_TYPED_JSON_BYTES,
                maximum_number_characters=128,
            )
        ).parse_bytes(wire)
        if not isinstance(value, Mapping):
            raise TypeError("JSON bytes must decode to a mapping")
        return cast(Mapping[str, SerializableValue], value)
