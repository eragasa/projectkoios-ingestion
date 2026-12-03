"""Generic serialization and deserialization action contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

RecordT = TypeVar("RecordT")
WireT = TypeVar("WireT")


class Serializer(ABC, Generic[RecordT, WireT]):  # noqa: UP046
    """Transform one domain record into a wire representation."""

    __slots__ = ()

    @abstractmethod
    def serialize(self, record: RecordT) -> WireT:
        """Serialize one record."""


class Deserializer(ABC, Generic[RecordT, WireT]):  # noqa: UP046
    """Transform one wire representation into a domain record."""

    __slots__ = ()

    @abstractmethod
    def deserialize(self, wire: WireT) -> RecordT:
        """Deserialize one wire value."""


class JsonSerializer(Serializer[RecordT, WireT], ABC):
    """Mark a serializer whose wire contract is JSON."""

    __slots__ = ()


class JsonDeserializer(Deserializer[RecordT, WireT], ABC):
    """Mark a deserializer whose wire contract is JSON."""

    __slots__ = ()
