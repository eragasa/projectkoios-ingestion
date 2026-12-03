from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

import pytest
from projectkoios.ingestion.serialization.records import BaseTypedRecord
from projectkoios.ingestion.serialization.typed_values import SerializableValue


@dataclass(frozen=True, slots=True)
class FixtureRecord(BaseTypedRecord):
    CONTRACT_NAME = "fixture-record"
    CONTRACT_VERSION = "1.0"

    name: str
    values: tuple[int, ...]

    def __post_init__(self) -> None:
        if type(self.name) is not str or not self.name:
            raise ValueError("name must be nonempty text")
        if not isinstance(self.values, tuple) or any(
            type(value) is not int for value in self.values
        ):
            raise TypeError("values must be a tuple of integers")

    def _mapping(self) -> Mapping[str, SerializableValue]:
        return {"name": self.name, "values": list(self.values)}

    @classmethod
    def _from_mapping(cls, values: Mapping[str, SerializableValue]) -> Self:
        if set(values) != {"name", "values"}:
            raise ValueError("fixture fields do not match")
        name = values["name"]
        raw_values = values["values"]
        if not isinstance(name, str):
            raise TypeError("name must be text")
        if not isinstance(raw_values, list) or any(
            type(value) is not int for value in raw_values
        ):
            raise TypeError("values must contain integers")
        return cls(name=name, values=tuple(raw_values))


def test__BaseTypedRecord__round_trips_mapping_and_canonical_json() -> None:
    record = FixtureRecord(name="scope", values=(3, 5, 8))

    mapping = record.to_dict()
    wire = record.to_json()

    assert mapping == {"name": "scope", "values": [3, 5, 8]}
    assert wire == b'{"name":"scope","values":[3,5,8]}'
    assert FixtureRecord.from_dict(mapping) == record
    assert FixtureRecord.from_json(wire) == record
    assert FixtureRecord.from_json(wire).to_json() == wire


def test__BaseTypedRecord__rejects_unknown_fields_and_duplicate_json_keys() -> (
    None
):
    with pytest.raises(ValueError, match="fields do not match"):
        FixtureRecord.from_dict({"name": "scope", "values": [], "extra": 1})

    with pytest.raises(ValueError, match="duplicate field"):
        FixtureRecord.from_json(b'{"name":"a","name":"b","values":[]}')
