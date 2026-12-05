from pathlib import Path

import pytest
from projectkoios.ingestion.chunking import LineChunker, TextChunk

_SOURCE_PATH = Path("src/example.py")


def chunks(chunker: LineChunker, text: str) -> list[TextChunk]:
    return list(
        chunker.chunk_text(
            text=text,
            source_path=_SOURCE_PATH,
            source_kind="code_file",
            language="python",
        )
    )


def test__LineChunker__returns_one_exact_short_chunk() -> None:
    values = chunks(
        LineChunker(lines_per_chunk=10, overlap_lines=0),
        "a\nb\nc\n",
    )

    assert len(values) == 1
    value = values[0]
    assert value.chunk_index == 0
    assert value.start_line == 1
    assert value.end_line == 3
    assert value.text == "a\nb\nc\n"
    assert value.source_path == _SOURCE_PATH
    assert value.source_kind == "code_file"
    assert value.language == "python"


def test__LineChunker__splits_and_overlaps_line_windows() -> None:
    values = chunks(
        LineChunker(lines_per_chunk=3, overlap_lines=1),
        "1\n2\n3\n4\n5\n",
    )

    assert [value.chunk_index for value in values] == [0, 1]
    assert [(value.start_line, value.end_line) for value in values] == [
        (1, 3),
        (3, 5),
    ]
    assert [value.text for value in values] == [
        "1\n2\n3\n",
        "3\n4\n5\n",
    ]


def test__LineChunker__returns_no_chunks_for_empty_text() -> None:
    assert chunks(LineChunker(lines_per_chunk=3, overlap_lines=0), "") == []


@pytest.mark.parametrize(
    ("lines_per_chunk", "overlap_lines", "message"),
    (
        (0, 0, "lines_per_chunk must be positive"),
        (10, -1, "overlap_lines must be non-negative"),
        (10, 10, "overlap_lines must be less than lines_per_chunk"),
    ),
)
def test__LineChunker__rejects_invalid_windows(
    lines_per_chunk: int,
    overlap_lines: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        LineChunker(
            lines_per_chunk=lines_per_chunk,
            overlap_lines=overlap_lines,
        )
