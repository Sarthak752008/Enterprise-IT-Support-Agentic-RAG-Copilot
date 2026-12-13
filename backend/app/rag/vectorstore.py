"""Vector store abstraction with persistent ChromaDB and optional Pinecone adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings


class VectorDimensionMismatchError(RuntimeError):
    """Raised when an existing vector index dimension does not match the active embedder."""


@dataclass
class VectorRecord:
    """Chunk payload stored in the vector index."""

    chunk_id: str
    document_id: str
    organization_id: str
    document_title: str
    file_type: str
    version: int
    page_number: int
    section_title: str
    allowed_roles: list[str]
    content: str
    embedding: list[float]


@dataclass
class VectorHit:
    """Retrieved candidate from dense vector search (never exposes raw vectors)."""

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


class VectorStore(ABC):
    """Interface for dense vector storage with strict org + ACL pre-filtering."""

    @abstractmethod
    def upsert(self, records: list[VectorRecord]) -> None:
        """Upsert chunk embeddings with metadata."""

    @abstractmethod
    def delete_document(self, *, document_id: str, organization_id: str) -> None:
        """Delete all vector entries belonging to a document."""

    @abstractmethod
    def query(
        self,
        *,
        query_embedding: list[float],
        organization_id: str,
        user_role: str,
        top_k: int = 10,
    ) -> list[VectorHit]:
        """Return top-k ACL-filtered vector hits."""


class ChromaVectorStore(VectorStore):
    """Persistent local ChromaDB vector store adapter."""

    def __init__(self, persist_dir: str | None = None, collection_name: str = "it_copilot_kb") -> None:
        import chromadb

        settings = get_settings()
        target_dir = Path(persist_dir or settings.chroma_persist_dir).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(target_dir))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def _check_dimension(self, expected_dim: int) -> None:
        existing_dim = self._collection.metadata.get("embedding_dimension") if self._collection.metadata else None
        if existing_dim is not None and int(existing_dim) != expected_dim:
            raise VectorDimensionMismatchError(
                f"Vector index dimension mismatch: existing index uses {existing_dim}, "
                f"but active embedding model outputs {expected_dim}. "
                "Existing index was NOT deleted. Run an explicit reindex migration to switch models."
            )
        # Also inspect stored embedding if collection already has records
        if self._collection.count() > 0:
            sample = self._collection.peek(limit=1)
            embeddings = sample.get("embeddings")
            if embeddings is not None and len(embeddings) > 0:
                stored_dim = len(embeddings[0])
                if stored_dim != expected_dim:
                    raise VectorDimensionMismatchError(
                        f"Vector index dimension mismatch: stored vectors have dimension {stored_dim}, "
                        f"but active embedding model outputs {expected_dim}. "
                        "Existing index was NOT deleted. Run an explicit reindex migration to switch models."
                    )

    @staticmethod
    def _role_flags(allowed_roles: list[str]) -> dict[str, bool]:
        role_set = set(allowed_roles)
        return {
            "role_employee": "employee" in role_set,
            "role_support_agent": "support_agent" in role_set,
            "role_admin": "admin" in role_set,
        }

    def upsert(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        self._check_dimension(len(records[0].embedding))

        ids = [r.chunk_id for r in records]
        embeddings = [r.embedding for r in records]
        documents = [r.content for r in records]
        metadatas: list[dict[str, Any]] = []
        for r in records:
            meta: dict[str, Any] = {
                "document_id": r.document_id,
                "organization_id": r.organization_id,
                "document_title": r.document_title,
                "file_type": r.file_type,
                "version": r.version,
                "page_number": r.page_number,
                "section_title": r.section_title,
                **self._role_flags(r.allowed_roles),
            }
            metadatas.append(meta)

        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,  # type: ignore[arg-type]
            documents=documents,
            metadatas=metadatas,  # type: ignore[arg-type]
        )

    def delete_document(self, *, document_id: str, organization_id: str) -> None:
        self._collection.delete(
            where={
                "$and": [
                    {"document_id": {"$eq": document_id}},
                    {"organization_id": {"$eq": organization_id}},
                ]
            }
        )

    def query(
        self,
        *,
        query_embedding: list[float],
        organization_id: str,
        user_role: str,
        top_k: int = 10,
    ) -> list[VectorHit]:
        count = self._collection.count()
        if count == 0:
            return []
        self._check_dimension(len(query_embedding))

        role_key = f"role_{user_role}"
        where_filter: dict[str, Any] = {
            "$and": [
                {"organization_id": {"$eq": organization_id}},
                {role_key: {"$eq": True}},
            ]
        }

        res = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, count),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        distances = (res.get("distances") or [[]])[0]

        hits: list[VectorHit] = []
        for idx, chunk_id in enumerate(ids, start=1):
            meta = metas[idx - 1] or {}
            dist = float(distances[idx - 1]) if idx - 1 < len(distances) else 1.0
            similarity = max(0.0, 1.0 - dist)
            hits.append(
                VectorHit(
                    chunk_id=chunk_id,
                    document_id=str(meta.get("document_id", "")),
                    document_title=str(meta.get("document_title", "")),
                    file_type=str(meta.get("file_type", "")),
                    version=int(meta.get("version", 1)),
                    page_number=int(meta.get("page_number", 1)),
                    section_title=str(meta.get("section_title", "General")),
                    content=str(docs[idx - 1] or ""),
                    score=similarity,
                    rank=idx,
                )
            )
        return hits


class PineconeVectorStore(VectorStore):
    """Hosted Pinecone adapter gated by PINECONE_API_KEY configuration."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.pinecone_api_key:
            raise RuntimeError(
                "VECTOR_STORE_BACKEND is set to 'pinecone' but PINECONE_API_KEY is not configured."
            )
        from pinecone import Pinecone

        pc = Pinecone(api_key=settings.pinecone_api_key)
        self._index = pc.Index(settings.pinecone_index_name)

    def upsert(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        stats = self._index.describe_index_stats()
        index_dim = getattr(stats, "dimension", None)
        if index_dim is not None and int(index_dim) != len(records[0].embedding):
            raise VectorDimensionMismatchError(
                f"Pinecone index dimension mismatch: index={index_dim}, embedder={len(records[0].embedding)}. "
                "Existing index was NOT deleted."
            )
        vectors = [
            {
                "id": r.chunk_id,
                "values": r.embedding,
                "metadata": {
                    "document_id": r.document_id,
                    "organization_id": r.organization_id,
                    "document_title": r.document_title,
                    "file_type": r.file_type,
                    "version": r.version,
                    "page_number": r.page_number,
                    "section_title": r.section_title,
                    "allowed_roles": r.allowed_roles,
                    "content": r.content,
                },
            }
            for r in records
        ]
        self._index.upsert(vectors=vectors)

    def delete_document(self, *, document_id: str, organization_id: str) -> None:
        self._index.delete(
            filter={"document_id": {"$eq": document_id}, "organization_id": {"$eq": organization_id}}
        )

    def query(
        self,
        *,
        query_embedding: list[float],
        organization_id: str,
        user_role: str,
        top_k: int = 10,
    ) -> list[VectorHit]:
        res = self._index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            filter={
                "organization_id": {"$eq": organization_id},
                "allowed_roles": {"$in": [user_role]},
            },
        )
        hits: list[VectorHit] = []
        for idx, match in enumerate(getattr(res, "matches", []) or [], start=1):
            meta = match.metadata or {}
            hits.append(
                VectorHit(
                    chunk_id=str(match.id),
                    document_id=str(meta.get("document_id", "")),
                    document_title=str(meta.get("document_title", "")),
                    file_type=str(meta.get("file_type", "")),
                    version=int(meta.get("version", 1)),
                    page_number=int(meta.get("page_number", 1)),
                    section_title=str(meta.get("section_title", "General")),
                    content=str(meta.get("content", "")),
                    score=float(match.score or 0.0),
                    rank=idx,
                )
            )
        return hits


def build_vector_store() -> VectorStore:
    """Factory returning the configured VectorStore backend."""
    settings = get_settings()
    if settings.vector_store_backend.lower() == "pinecone":
        return PineconeVectorStore()
    return ChromaVectorStore()
