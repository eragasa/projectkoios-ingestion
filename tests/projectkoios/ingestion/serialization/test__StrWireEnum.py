from __future__ import annotations

from enum import auto

import pytest
from projectkoios.ingestion.serialization.enums import StrWireEnum


class FixtureStatus(StrWireEnum):
    READY = "ready"
    COMPLETE = "complete"


def test__StrWireEnum__round_trips_exact_builtin_string_labels() -> None:
    assert FixtureStatus.READY.to_wire() == "ready"
    assert type(FixtureStatus.READY.to_wire()) is str
    assert FixtureStatus.from_wire("complete") is FixtureStatus.COMPLETE


def test__StrWireEnum__rejects_non_strings_and_unknown_labels() -> None:
    with pytest.raises(TypeError, match="built-in string"):
        FixtureStatus.from_wire(1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="unsupported FixtureStatus"):
        FixtureStatus.from_wire("unknown")

    with pytest.raises(TypeError, match="member values"):

        class InvalidStatus(StrWireEnum):
            VALUE = auto()
