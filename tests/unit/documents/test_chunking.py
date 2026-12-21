from pathlib import Path

import pytest

from gridwise.documents.chunking import chunk_markdown

FIXTURE = Path(__file__).parents[2] / "fixtures" / "doe" / "compressed_air_guidance.md"


def test_chunks_follow_heading_structure() -> None:
    chunks = chunk_markdown(FIXTURE.read_text(encoding="utf-8"))

    assert chunks
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    paths = {chunk.section_path for chunk in chunks}
    assert "Compressed Air Systems: Efficiency Guidance > System assessment" in paths
    assert (
        "Compressed Air Systems: Efficiency Guidance > System assessment > Leak detection" in paths
    )
    assert all(chunk.text.strip() for chunk in chunks)


def test_preamble_before_first_heading_has_empty_path() -> None:
    chunks = chunk_markdown("Intro text.\n\n# Section\n\nBody.\n")

    assert chunks[0].section_path == ""
    assert chunks[1].section_path == "Section"


def test_long_sections_are_split_within_limit() -> None:
    paragraph = "word " * 700  # 3500 characters
    chunks = chunk_markdown(f"# Long\n\n{paragraph}\n", max_chars=1200)

    assert len(chunks) >= 3
    assert all(len(chunk.text) <= 1200 for chunk in chunks)


def test_rejects_invalid_max_chars() -> None:
    with pytest.raises(ValueError):
        chunk_markdown("text", max_chars=0)
