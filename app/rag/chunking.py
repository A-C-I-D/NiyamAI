"""Page-aware chunking with clause detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

CLAUSE_PATTERNS = [
    re.compile(r"\b(?:clause|regulation|reg\.?|rule)\s*[:\-]?\s*(\d+(?:\.\d+){0,3}(?:\([a-zA-Z0-9]+\))?)", re.I),
    re.compile(r"^\s*(\d{1,2}(?:\.\d{1,3}){1,3})\s+[A-Z]", re.M),
    re.compile(r"^\s*(\d{1,2}(?:\.\d{1,3}){1,3})\s*$", re.M),
]


@dataclass
class TextChunk:
    text: str
    page: int | None
    chunk_index: int
    clause: str | None = None


def detect_clause(text: str) -> str | None:
    for pattern in CLAUSE_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1)
    return None


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]

    # Prefer paragraph boundaries, then sentences, then hard cuts.
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    pieces: list[str] = []
    current = ""
    for block in blocks:
        if len(block) > size:
            if current:
                pieces.append(current)
                current = ""
            sentences = re.split(r"(?<=[.;:])\s+", block)
            buf = ""
            for sentence in sentences:
                if len(buf) + len(sentence) + 1 <= size:
                    buf = (buf + " " + sentence).strip()
                else:
                    if buf:
                        pieces.append(buf)
                    buf = sentence
            if buf:
                pieces.append(buf)
        elif len(current) + len(block) + 2 <= size:
            current = (current + "\n\n" + block).strip()
        else:
            if current:
                pieces.append(current)
            current = block
    if current:
        pieces.append(current)

    # Add overlap between neighbouring pieces (character based, sentence safe).
    if overlap > 0 and len(pieces) > 1:
        overlapped: list[str] = [pieces[0]]
        for prev, nxt in zip(pieces, pieces[1:]):
            tail = prev[-overlap:]
            cut = tail.find(". ")
            if cut != -1:
                tail = tail[cut + 2:]
            overlapped.append((tail + " " + nxt).strip())
        pieces = overlapped
    return pieces


DIRECTIVE_BLOCK = re.compile(r"(:::\s*parameter\s*\n.*?\n\s*:::)", re.S | re.I)
CLAUSE_LINE = re.compile(r"^\s*clause\s*:\s*([^\n]+)", re.M | re.I)


def chunk_pages(pages: list[tuple[int | None, str]], size: int = 900,
                overlap: int = 120) -> list[TextChunk]:
    """Chunk (page_number, text) pairs without ever mixing pages.

    Curated ``:::parameter`` blocks are kept intact and carry their declared
    clause, so retrieval can cite the exact provision instead of a neighbouring
    paragraph.
    """
    chunks: list[TextChunk] = []
    index = 0
    for page, text in pages:
        segments = DIRECTIVE_BLOCK.split(text or "")
        for segment in segments:
            if not segment or not segment.strip():
                continue
            stripped = segment.strip()
            if stripped.lower().startswith(":::parameter"):
                clause_match = CLAUSE_LINE.search(stripped)
                clause = clause_match.group(1).strip() if clause_match else detect_clause(stripped)
                chunks.append(TextChunk(text=stripped, page=page, chunk_index=index, clause=clause))
                index += 1
                continue
            for piece in _split_text(segment, size, overlap):
                clause = detect_clause(piece)
                chunks.append(TextChunk(text=piece, page=page, chunk_index=index, clause=clause))
                index += 1
    return chunks
