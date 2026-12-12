"""Pydantic schemas for Knowledge Base documents, ingestion jobs, and search preview."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

from app.models.document import AccessScope, DocumentStatus, JobStatus


class DocumentOut(BaseModel):
    """Document metadata response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    title: str
    original_filename: str
    file_type: str
    file_size: int
    checksum: str
    uploaded_by: str | None
    access_scope: AccessScope
    allowed_roles: list[str]
    department: str = "All"
    version: int
    status: DocumentStatus
    error_message: str | None
    page_count: int
    chunk_count: int
    created_at: datetime
    indexed_at: datetime | None
    last_reviewed_at: datetime | None = None
    updated_at: datetime


class IngestionJobOut(BaseModel):
    """Ingestion job execution status."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    organization_id: str
    status: JobStatus
    error_message: str | None
    chunks_created: int
    created_at: datetime
    completed_at: datetime | None


class DocumentUploadResponse(BaseModel):
    """Response returned after uploading a knowledge document."""

    document: DocumentOut
    job: IngestionJobOut
    deduplicated: bool


class CreateDocRequest(BaseModel):
    """Create a new Markdown document directly from the Docs Editor."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    access_scope: AccessScope = AccessScope.ORGANIZATION
    allowed_roles: list[str] | None = None


class UpdateDocContentRequest(BaseModel):
    """Update an existing Markdown/text document from the Docs Editor."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)


class DocumentContentOut(BaseModel):
    """Document content payload for the in-app Reader and Docs Editor."""

    id: str
    title: str
    original_filename: str
    file_type: str
    version: int
    editable: bool
    content: str


class PaginatedDocumentsResponse(BaseModel):
    """Paginated list of authorized documents."""

    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class SearchPreviewItem(BaseModel):
    """Authorized keyword snippet preview item (no AI answer generation)."""

    chunk_id: str
    document_id: str
    document_title: str
    file_type: str
    version: int
    page_number: int
    section_title: str
    snippet: str
    status: DocumentStatus


class SearchPreviewResponse(BaseModel):
    """Authorized knowledge search preview response."""

    query: str
    items: list[SearchPreviewItem]
    total: int


class RetrieveRequest(BaseModel):
    """Hybrid retrieval request payload."""

    query: str
    top_k: int = 3
    mode: str = "hybrid"


class RetrievedChunkOut(BaseModel):
    """Access-filtered retrieved chunk with source metadata (no raw vectors)."""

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


class RetrievalResponse(BaseModel):
    """Typed hybrid retrieval response."""

    question: str
    normalized_query: str
    chunks: list[RetrievedChunkOut]
    retrieval_route: str
    reranker_used: bool
    rerank_fallback_reason: str | None = None
    timings_ms: dict[str, float]


class DiagnosticCandidateOut(BaseModel):
    """Candidate item shown in support/admin retrieval diagnostics."""

    chunk_id: str
    document_id: str
    document_title: str
    section_title: str
    page_number: int
    rank: int
    score: float
    excerpt: str


class RetrievalDiagnosticsResponse(RetrievalResponse):
    """Support/admin diagnostic response including BM25, Dense, and RRF stage candidates."""

    bm25_candidates: list[DiagnosticCandidateOut]
    dense_candidates: list[DiagnosticCandidateOut]
    rrf_candidates: list[RetrievedChunkOut]
