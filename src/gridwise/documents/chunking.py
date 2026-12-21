"""Structure-aware chunking of Markdown guidance documents.

Chunks follow heading sections, then paragraph boundaries, and never exceed
max_chars. Section paths are kept so retrieved passages can cite their location.
"""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str
    section_path: str


def _split_section(body: str, max_chars: int) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(paragraph[:max_chars])
            paragraph = paragraph[max_chars:]
        if not current:
            current = paragraph
        elif len(current) + len(paragraph) + 2 <= max_chars:
            current = f"{current}\n\n{paragraph}"
        else:
            pieces.append(current)
            current = paragraph
    if current:
        pieces.append(current)
    return pieces


def chunk_markdown(text: str, *, max_chars: int = 1200) -> tuple[Chunk, ...]:
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    headings: list[tuple[int, str]] = []
    body_lines: list[str] = []
    chunks: list[Chunk] = []

    def flush() -> None:
        body = "\n".join(body_lines).strip()
        body_lines.clear()
        if not body:
            return
        section_path = " > ".join(title for _level, title in headings)
        for piece in _split_section(body, max_chars):
            chunks.append(Chunk(index=len(chunks), text=piece, section_path=section_path))

    for line in text.splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            level = len(match.group(1))
            headings = [(lvl, title) for lvl, title in headings if lvl < level]
            headings.append((level, match.group(2)))
        else:
            body_lines.append(line)
    flush()

    return tuple(chunks)
