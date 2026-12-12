"""Query normalization, code-preserving tokenization, and ACL-scoped BM25 retrieval."""

from dataclasses import dataclass
import re

from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk, DocumentStatus


def normalize_query(query: str) -> str:
    """Normalize whitespace while preserving error codes, versions, IPs, and quoted terms."""
    cleaned = re.sub(r"\s+", " ", query).strip()
    return cleaned


def tokenize_text(text: str) -> list[str]:
    """
    Tokenize text preserving exact error codes (ERR_VPN_401), IPs (10.0.1.5),
    and version numbers (3.11.9) alongside lowercase word tokens.
    """
    raw_tokens = re.findall(r"[A-Za-z0-9_./:-]+", text)
    tokens: list[str] = []
    for tok in raw_tokens:
        stripped = tok.strip(".,:;!?\"'()[]{}")
        if not stripped:
            continue
        lower = stripped.lower()
        tokens.append(lower)
        # Also emit sub-tokens for underscore/slash/hyphen compounds so both exact and partial match
        if "_" in lower or "/" in lower or "-" in lower:
            for part in re.split(r"[_/-]+", lower):
                if part and part != lower:
                    tokens.append(part)
    return tokens


@dataclass
class BM25Hit:
    """Ranked BM25 retrieval hit."""

    chunk_id: str
    document_id: str
    document_title: str
    file_type: str
    version: int
    page_number: int
    section_title: str
    content: str
    score: float
    rank: int


class BM25Retriever:
    """ACL-scoped BM25 retriever backed by persisted DocumentChunk records."""

    def query(
        self,
        *,
        db: Session,
        query: str,
        organization_id: str,
        user_role: str,
        top_k: int = 10,
        conversation_id: str | None = None,
    ) -> list[BM25Hit]:
        rows = (
            db.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(
                Document.organization_id == organization_id,
                Document.status.in_([DocumentStatus.INDEXED, DocumentStatus.AWAITING_INDEXING]),
            )
            .all()
        )

        authorized_rows: list[tuple[DocumentChunk, Document]] = [
            (chunk, doc)
            for chunk, doc in rows
            if user_role in (doc.allowed_roles or [])
            and (doc.conversation_id is None or (conversation_id is not None and doc.conversation_id == conversation_id))
        ]
        if not authorized_rows:
            return []

        corpus_tokens = [
            tokenize_text(f"{doc.title} {chunk.section_title} {chunk.content}")
            for chunk, doc in authorized_rows
        ]
        query_tokens = tokenize_text(query)
        if not query_tokens:
            return []

        bm25 = BM25Okapi(corpus_tokens)
        scores = bm25.get_scores(query_tokens)

        scored_indices = sorted(
            range(len(authorized_rows)),
            key=lambda i: float(scores[i]),
            reverse=True,
        )

        hits: list[BM25Hit] = []
        for rank_idx, idx in enumerate(scored_indices, start=1):
            score = float(scores[idx])
            if score <= 0.0 and len(hits) > 0:
                break
            chunk, doc = authorized_rows[idx]
            hits.append(
                BM25Hit(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    document_title=doc.title,
                    file_type=doc.file_type,
                    version=doc.version,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    content=chunk.content,
                    score=score,
                    rank=rank_idx,
                )
            )
            if len(hits) >= top_k:
                break
        return hits
