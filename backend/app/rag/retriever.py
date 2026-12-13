"""Hybrid RAG retriever: BM25 + Dense + Reciprocal Rank Fusion + optional CrossEncoder."""

from dataclasses import dataclass, field
import time

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.rag.bm25_index import BM25Hit, BM25Retriever, normalize_query
from app.rag.embeddings import EmbeddingLoadError, EmbeddingProvider, get_default_embedding_provider
from app.rag.fusion import FusedCandidate, rrf_fuse
from app.rag.reranker import CrossEncoderReranker, get_default_reranker
from app.rag.vectorstore import VectorHit, VectorStore, build_vector_store


@dataclass
class RetrievedChunk:
    """Final access-filtered chunk returned by HybridRetriever (no raw vectors)."""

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
    rrf_rank: int
    rrf_score: float


@dataclass
class RetrievalDiagnostics:
    """Detailed stage candidates for support/admin retrieval diagnostics."""

    bm25_candidates: list[BM25Hit] = field(default_factory=list)
    dense_candidates: list[VectorHit] = field(default_factory=list)
    rrf_candidates: list[FusedCandidate] = field(default_factory=list)


@dataclass
class RetrievalResult:
    """Typed output from HybridRetriever."""

    question: str
    normalized_query: str
    chunks: list[RetrievedChunk]
    retrieval_route: str
    reranker_used: bool
    rerank_fallback_reason: str | None
    timings_ms: dict[str, float]
    diagnostics: RetrievalDiagnostics


class HybridRetriever:
    """Orchestrates ACL-scoped BM25, Dense vector search, RRF, and CrossEncoder reranking."""

    def __init__(
        self,
        *,
        embedder: EmbeddingProvider | None = None,
        vector_store: VectorStore | None = None,
        bm25_retriever: BM25Retriever | None = None,
        reranker: CrossEncoderReranker | None = None,
    ) -> None:
        self.embedder = embedder or get_default_embedding_provider()
        self.vector_store = vector_store or build_vector_store()
        self.bm25_retriever = bm25_retriever or BM25Retriever()
        self.reranker = reranker or get_default_reranker()

    def retrieve(
        self,
        *,
        db: Session,
        question: str,
        organization_id: str,
        user_role: str,
        top_k: int | None = None,
        candidate_pool: int | None = None,
        mode: str = "hybrid",
        conversation_id: str | None = None,
    ) -> RetrievalResult:
        settings = get_settings()
        final_top_k = top_k or settings.retrieval_top_k
        pool_size = candidate_pool or settings.retrieval_candidate_pool
        norm_query = normalize_query(question)
        timings: dict[str, float] = {}

        t0 = time.perf_counter()
        bm25_hits: list[BM25Hit] = []
        if mode in ("hybrid", "bm25"):
            t_bm25 = time.perf_counter()
            bm25_hits = self.bm25_retriever.query(
                db=db,
                query=norm_query,
                organization_id=organization_id,
                user_role=user_role,
                top_k=pool_size,
                conversation_id=conversation_id,
            )
            timings["bm25_ms"] = round((time.perf_counter() - t_bm25) * 1000, 2)

        dense_hits: list[VectorHit] = []
        if mode in ("hybrid", "dense"):
            t_dense = time.perf_counter()
            try:
                q_vec = self.embedder.embed_query(norm_query)
            except EmbeddingLoadError:
                if mode == "dense":
                    raise
            else:
                dense_hits = self.vector_store.query(
                    query_embedding=q_vec,
                    organization_id=organization_id,
                    user_role=user_role,
                    top_k=pool_size,
                )
            if dense_hits:
                from app.models.document import Document

                hit_doc_ids = list({h.document_id for h in dense_hits})
                allowed_doc_ids = {
                    row[0]
                    for row in db.query(Document.id, Document.conversation_id)
                    .filter(Document.id.in_(hit_doc_ids))
                    .all()
                    if row[1] is None or (conversation_id is not None and row[1] == conversation_id)
                }
                dense_hits = [h for h in dense_hits if h.document_id in allowed_doc_ids]
            timings["dense_ms"] = round((time.perf_counter() - t_dense) * 1000, 2)

        t_rrf = time.perf_counter()
        fused = rrf_fuse(
            bm25_hits=bm25_hits,
            dense_hits=dense_hits,
            k=settings.rrf_k,
            top_n=pool_size,
        )
        timings["rrf_ms"] = round((time.perf_counter() - t_rrf) * 1000, 2)

        t_rerank = time.perf_counter()
        if mode == "hybrid":
            rerank_out = self.reranker.rerank(
                query=norm_query,
                candidates=fused,
                top_k=final_top_k,
            )
        else:
            rerank_out = self.reranker.rerank(
                query=norm_query,
                candidates=fused,
                top_k=final_top_k,
            ) if False else type(
                "_NoRerank",
                (),
                {
                    "candidates": fused[:final_top_k],
                    "reranker_used": False,
                    "fallback_reason": f"Reranker skipped in '{mode}' evaluation mode",
                },
            )()
        timings["rerank_ms"] = round((time.perf_counter() - t_rerank) * 1000, 2)
        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        chunks = [
            RetrievedChunk(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_title=c.document_title,
                file_type=c.file_type,
                version=c.version,
                page_number=c.page_number,
                section_title=c.section_title,
                content=c.content,
                bm25_rank=c.bm25_rank,
                dense_rank=c.dense_rank,
                rrf_rank=c.rrf_rank,
                rrf_score=round(c.rrf_score, 6),
            )
            for c in rerank_out.candidates
        ]

        return RetrievalResult(
            question=question,
            normalized_query=norm_query,
            chunks=chunks,
            retrieval_route=mode,
            reranker_used=rerank_out.reranker_used,
            rerank_fallback_reason=rerank_out.fallback_reason,
            timings_ms=timings,
            diagnostics=RetrievalDiagnostics(
                bm25_candidates=bm25_hits,
                dense_candidates=dense_hits,
                rrf_candidates=fused,
            ),
        )
