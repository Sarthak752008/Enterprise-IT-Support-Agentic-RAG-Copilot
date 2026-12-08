"""Reciprocal Rank Fusion (RRF) combining BM25 and Dense retrieval rankings."""

from dataclasses import dataclass

from app.rag.bm25_index import BM25Hit
from app.rag.vectorstore import VectorHit


@dataclass
class FusedCandidate:
    """Merged retrieval candidate with provenance ranks from BM25 and Dense search."""

    chunk_id: str
    document_id: str
    document_title: str
    file_type: str
    version: int
    page_number: int
    section_title: str
    content: str
    bm25_rank: int | None
    dense_rank: int | None
    rrf_score: float
    rrf_rank: int


def rrf_fuse(
    *,
    bm25_hits: list[BM25Hit],
    dense_hits: list[VectorHit],
    k: int = 60,
    bm25_weight: float = 1.0,
    dense_weight: float = 1.0,
    top_n: int = 10,
) -> list[FusedCandidate]:
    """
    Combine BM25 and Dense results using Reciprocal Rank Fusion:
    score(d) = sum(weight / (k + rank_i(d)))
    Deduplicates by chunk_id and preserves rank provenance.
    """
    merged: dict[str, FusedCandidate] = {}

    for hit in bm25_hits:
        contribution = bm25_weight / (k + hit.rank)
        merged[hit.chunk_id] = FusedCandidate(
            chunk_id=hit.chunk_id,
            document_id=hit.document_id,
            document_title=hit.document_title,
            file_type=hit.file_type,
            version=hit.version,
            page_number=hit.page_number,
            section_title=hit.section_title,
            content=hit.content,
            bm25_rank=hit.rank,
            dense_rank=None,
            rrf_score=contribution,
            rrf_rank=0,
        )

    for hit in dense_hits:
        contribution = dense_weight / (k + hit.rank)
        if hit.chunk_id in merged:
            existing = merged[hit.chunk_id]
            existing.dense_rank = hit.rank
            existing.rrf_score += contribution
        else:
            merged[hit.chunk_id] = FusedCandidate(
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                document_title=hit.document_title,
                file_type=hit.file_type,
                version=hit.version,
                page_number=hit.page_number,
                section_title=hit.section_title,
                content=hit.content,
                bm25_rank=None,
                dense_rank=hit.rank,
                rrf_score=contribution,
                rrf_rank=0,
            )

    ranked = sorted(merged.values(), key=lambda c: c.rrf_score, reverse=True)[:top_n]
    for idx, item in enumerate(ranked, start=1):
        item.rrf_rank = idx
    return ranked
