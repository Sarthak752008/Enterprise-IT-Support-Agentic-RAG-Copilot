"""Vector index adapter connecting M3 ingestion to M4 Chroma/Pinecone vector stores."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.embeddings import EmbeddingLoadError, EmbeddingProvider, get_default_embedding_provider
from app.rag.vectorstore import VectorDimensionMismatchError, VectorRecord, VectorStore, build_vector_store


@dataclass
class IndexResult:
    """Result returned by a vector index adapter."""

    status: DocumentStatus
    detail: str


class VectorIndexAdapter(ABC):
    """Adapter interface separating document persistence from vector indexing."""

    @abstractmethod
    def index_chunks(
        self,
        *,
        document_id: str,
        chunks: list[DocumentChunk],
        document: Document | None = None,
    ) -> IndexResult:
        """Index document chunks into the configured vector store."""

    @abstractmethod
    def delete_document_entries(self, *, document_id: str, organization_id: str) -> None:
        """Remove or deactivate all vector entries for a document."""


class NullIndexAdapter(VectorIndexAdapter):
    """Fallback adapter when vector indexing is explicitly disabled."""

    def index_chunks(
        self,
        *,
        document_id: str,
        chunks: list[DocumentChunk],
        document: Document | None = None,
    ) -> IndexResult:
        return IndexResult(
            status=DocumentStatus.AWAITING_INDEXING,
            detail="Stored and chunked in database; vector indexing disabled.",
        )

    def delete_document_entries(self, *, document_id: str, organization_id: str) -> None:
        return None


class ActiveVectorIndexAdapter(VectorIndexAdapter):
    """Indexes chunks into the configured VectorStore using EmbeddingProvider."""

    def __init__(
        self,
        *,
        embedder: EmbeddingProvider | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self._embedder = embedder
        self._vector_store = vector_store

    def _get_embedder(self) -> EmbeddingProvider:
        if self._embedder is None:
            self._embedder = get_default_embedding_provider()
        return self._embedder

    def _get_store(self) -> VectorStore:
        if self._vector_store is None:
            self._vector_store = build_vector_store()
        return self._vector_store

    def index_chunks(
        self,
        *,
        document_id: str,
        chunks: list[DocumentChunk],
        document: Document | None = None,
    ) -> IndexResult:
        if not chunks:
            return IndexResult(status=DocumentStatus.INDEXED, detail="No chunks to index.")
        try:
            embedder = self._get_embedder()
            store = self._get_store()
            embeddings = embedder.embed_documents([c.content for c in chunks])
            records = [
                VectorRecord(
                    chunk_id=c.id,
                    document_id=document_id,
                    organization_id=c.organization_id,
                    document_title=document.title if document else "",
                    file_type=document.file_type if document else "",
                    version=c.source_version,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    allowed_roles=list(c.allowed_roles or []),
                    content=c.content,
                    embedding=vec,
                )
                for c, vec in zip(chunks, embeddings)
            ]
            store.upsert(records)
            return IndexResult(
                status=DocumentStatus.INDEXED,
                detail=f"Indexed {len(records)} chunk(s) into vector store.",
            )
        except VectorDimensionMismatchError:
            raise
        except (EmbeddingLoadError, Exception) as exc:
            # Degrade honestly if embedding model cannot be loaded offline
            return IndexResult(
                status=DocumentStatus.AWAITING_INDEXING,
                detail=f"Stored in DB; vector indexing deferred ({exc}).",
            )

    def delete_document_entries(self, *, document_id: str, organization_id: str) -> None:
        try:
            store = self._get_store()
            store.delete_document(document_id=document_id, organization_id=organization_id)
        except Exception:
            # Do not block archival if vector store is uninitialized
            return None
