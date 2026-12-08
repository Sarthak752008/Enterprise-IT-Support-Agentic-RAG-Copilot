"""Section-aware and recursive text chunking with metadata preservation."""

from dataclasses import dataclass
import hashlib

from app.rag.parsers import ExtractedSection


@dataclass
class ChunkDraft:
    """Prepared chunk ready for persistence and downstream indexing."""

    page_number: int
    section_title: str
    chunk_index: int
    content: str
    content_hash: str


def _recursive_split(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split text recursively on paragraph, line, sentence, or character boundaries."""
    if len(text) <= chunk_size:
        return [text]

    separators = ["\n\n", "\n", ". ", " "]
    for sep in separators:
        if sep in text:
            parts = text.split(sep)
            chunks: list[str] = []
            current = ""
            for part in parts:
                candidate = f"{current}{sep}{part}" if current else part
                if len(candidate) <= chunk_size:
                    current = candidate
                else:
                    if current:
                        chunks.append(current.strip())
                        overlap_tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
                        current = f"{overlap_tail}{sep}{part}".strip()
                    else:
                        # Single segment exceeds chunk_size; recurse on smaller separators
                        chunks.extend(_hard_slice(part, chunk_size, chunk_overlap))
                        current = ""
            if current:
                chunks.append(current.strip())
            return [c for c in chunks if c]

    return _hard_slice(text, chunk_size, chunk_overlap)


def _hard_slice(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    step = max(1, chunk_size - chunk_overlap)
    return [text[i : i + chunk_size].strip() for i in range(0, len(text), step) if text[i : i + chunk_size].strip()]


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[ChunkDraft]:
    """Chunk extracted sections while preserving page number and section title."""
    drafts: list[ChunkDraft] = []
    idx = 0
    for section in sections:
        pieces = _recursive_split(section.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        for piece in pieces:
            digest = hashlib.sha256(piece.encode("utf-8")).hexdigest()
            drafts.append(
                ChunkDraft(
                    page_number=section.page_number,
                    section_title=section.section_title,
                    chunk_index=idx,
                    content=piece,
                    content_hash=digest,
                )
            )
            idx += 1
    return drafts
