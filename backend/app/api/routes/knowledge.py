"""Knowledge Base API routes: upload, list, detail, reprocess, archive, jobs, and search preview."""

from datetime import datetime, timezone
import json
import secrets

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_any_role, require_role
from app.core.config import get_settings
from app.database.session import get_db
from app.models.document import (
    AccessScope,
    Document,
    DocumentChunk,
    DocumentStatus,
    IngestionJob,
)
from app.models.user import User, UserRole
from app.rag.ingestion import (
    archive_document,
    ingest_uploaded_document,
    reprocess_document,
    update_document_content,
)
from app.rag.retriever import HybridRetriever
from app.services.audit_service import record_audit_event
from app.services.storage import get_file_storage
from app.schemas.knowledge import (
    CreateDocRequest,
    DiagnosticCandidateOut,
    DocumentContentOut,
    DocumentOut,
    DocumentUploadResponse,
    IngestionJobOut,
    PaginatedDocumentsResponse,
    RetrievalDiagnosticsResponse,
    RetrievalResponse,
    RetrieveRequest,
    RetrievedChunkOut,
    SearchPreviewItem,
    SearchPreviewResponse,
    UpdateDocContentRequest,
)

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _user_can_access_document(user: User, doc: Document) -> bool:
    if doc.organization_id != user.organization_id:
        return False
    if user.role == UserRole.ADMIN:
        return True
    if doc.status == DocumentStatus.ARCHIVED:
        return False
    doc_dept = getattr(doc, "department", "All") or "All"
    user_dept = getattr(user, "department", "All") or "All"
    if (
        user.role == UserRole.EMPLOYEE
        and doc_dept != "All"
        and user_dept != "All"
        and doc_dept.lower() != user_dept.lower()
    ):
        return False
    return user.role.value in (doc.allowed_roles or [])


@router.get("/documents", response_model=PaginatedDocumentsResponse)
async def list_documents(
    q: str | None = Query(default=None, max_length=200),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    file_type: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedDocumentsResponse:
    """List documents authorized for the current user's organization and role."""
    query = db.query(Document).filter(
        Document.organization_id == current_user.organization_id,
        Document.conversation_id.is_(None),
    )

    if status_filter is not None:
        query = query.filter(Document.status == status_filter)
    elif current_user.role != UserRole.ADMIN:
        query = query.filter(Document.status != DocumentStatus.ARCHIVED)

    if file_type:
        query = query.filter(Document.file_type == file_type.lower().lstrip("."))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            Document.title.ilike(pattern) | Document.original_filename.ilike(pattern)
        )

    rows = query.order_by(Document.updated_at.desc()).all()
    authorized = [doc for doc in rows if _user_can_access_document(current_user, doc)]
    paged = authorized[offset : offset + limit]

    return PaginatedDocumentsResponse(
        items=[DocumentOut.model_validate(d) for d in paged],
        total=len(authorized),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    access_scope: AccessScope = Form(default=AccessScope.ORGANIZATION),
    allowed_roles: str | None = Form(default=None),
    x_admin_api_key: str | None = Header(default=None, alias="X-Admin-API-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Upload and ingest a knowledge document (.pdf, .docx, .txt, .md)."""
    settings = get_settings()
    key_authorized = bool(
        settings.admin_api_key
        and x_admin_api_key
        and secrets.compare_digest(x_admin_api_key.strip(), settings.admin_api_key.strip())
    )
    if current_user.role != UserRole.ADMIN and not key_authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role or valid Admin API Key is required to ingest company documents.",
        )
    raw_bytes = await file.read()
    parsed_roles: list[str] | None = None
    if allowed_roles:
        try:
            loaded = json.loads(allowed_roles)
            if isinstance(loaded, list):
                parsed_roles = [str(r) for r in loaded]
        except json.JSONDecodeError:
            parsed_roles = [r.strip() for r in allowed_roles.split(",") if r.strip()]

    doc, job, deduplicated = ingest_uploaded_document(
        db=db,
        organization_id=current_user.organization_id,
        uploaded_by=current_user.id,
        title=title,
        filename=file.filename or "document.txt",
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        access_scope=access_scope,
        allowed_roles=parsed_roles,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.uploaded",
        resource_type="document",
        resource_id=doc.id,
        details={"title": doc.title, "status": doc.status.value, "deduplicated": deduplicated},
    )
    return DocumentUploadResponse(
        document=DocumentOut.model_validate(doc),
        job=IngestionJobOut.model_validate(job),
        deduplicated=deduplicated,
    )


@router.post(
    "/documents/create-doc",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_doc_from_editor(
    payload: CreateDocRequest,
    x_admin_api_key: str | None = Header(default=None, alias="X-Admin-API-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Create and index a new Markdown document authored in the in-app Docs Editor."""
    settings = get_settings()
    key_authorized = bool(
        settings.admin_api_key
        and x_admin_api_key
        and secrets.compare_digest(x_admin_api_key.strip(), settings.admin_api_key.strip())
    )
    if current_user.role != UserRole.ADMIN and not key_authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role or valid Admin API Key is required to create knowledge documents.",
        )

    slug = "".join(c.lower() if c.isalnum() else "_" for c in payload.title.strip()).strip("_") or "it_guide"
    filename = f"{slug[:64]}.md"
    doc, job, deduplicated = ingest_uploaded_document(
        db=db,
        organization_id=current_user.organization_id,
        uploaded_by=current_user.id,
        title=payload.title.strip(),
        filename=filename,
        content_type="text/markdown",
        raw_bytes=payload.content.encode("utf-8"),
        access_scope=payload.access_scope,
        allowed_roles=payload.allowed_roles,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.created_in_editor",
        resource_type="document",
        resource_id=doc.id,
        details={"title": doc.title, "status": doc.status.value},
    )
    return DocumentUploadResponse(
        document=DocumentOut.model_validate(doc),
        job=IngestionJobOut.model_validate(job),
        deduplicated=deduplicated,
    )


@router.get("/documents/{document_id}/content", response_model=DocumentContentOut)
async def get_document_content(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentContentOut:
    """Return full document text/Markdown for the Reader or Docs Editor."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or doc.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    allowed = (
        doc.uploaded_by == current_user.id
        if doc.conversation_id is not None
        else _user_can_access_document(current_user, doc)
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    editable = doc.file_type in {"md", "txt"} and doc.conversation_id is None
    if doc.file_type in {"md", "txt"}:
        try:
            raw = get_file_storage(db, doc.storage_key).read(doc.storage_key)
            text = raw.decode("utf-8", errors="replace")
        except Exception:
            text = ""
    else:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        text = "\n\n".join(c.content for c in chunks)

    return DocumentContentOut(
        id=doc.id,
        title=doc.title,
        original_filename=doc.original_filename,
        file_type=doc.file_type,
        version=doc.version,
        editable=editable,
        content=text,
    )


@router.put("/documents/{document_id}/content", response_model=DocumentUploadResponse)
async def update_doc_in_editor(
    document_id: str,
    payload: UpdateDocContentRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Update a Markdown/text document from the Docs Editor and re-index a new version."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or doc.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if doc.status == DocumentStatus.ARCHIVED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot edit an archived document")
    if doc.file_type not in {"md", "txt"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Markdown (.md) and text (.txt) documents can be edited in the Docs Editor.",
        )

    updated_doc, job = update_document_content(
        db=db,
        doc=doc,
        title=payload.title,
        content_text=payload.content,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.edited_in_editor",
        resource_type="document",
        resource_id=updated_doc.id,
        details={"title": updated_doc.title, "version": updated_doc.version},
    )
    return DocumentUploadResponse(
        document=DocumentOut.model_validate(updated_doc),
        job=IngestionJobOut.model_validate(job),
        deduplicated=False,
    )


@router.get("/documents/{document_id}/download")
async def download_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download an authorized knowledge document or conversation attachment."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None or doc.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    allowed = (
        doc.uploaded_by == current_user.id
        if doc.conversation_id is not None
        else _user_can_access_document(current_user, doc)
    )
    if not allowed:
        record_audit_event(
            db,
            organization_id=current_user.organization_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            action="document.download_denied",
            resource_type="document",
            resource_id=document_id,
            outcome="denied",
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    raw_bytes = get_file_storage(db, doc.storage_key).read(doc.storage_key)
    safe_name = doc.original_filename.replace('"', "")
    return Response(
        content=raw_bytes,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Retrieve metadata for a single authorized document."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if doc is None or not _user_can_access_document(current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return DocumentOut.model_validate(doc)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentUploadResponse)
async def reprocess_knowledge_document(
    document_id: str,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Re-parse and re-chunk an existing document, incrementing its version."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    updated_doc, job = reprocess_document(db=db, doc=doc)
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.reprocessed",
        resource_type="document",
        resource_id=updated_doc.id,
        details={"version": updated_doc.version, "status": updated_doc.status.value},
    )
    return DocumentUploadResponse(
        document=DocumentOut.model_validate(updated_doc),
        job=IngestionJobOut.model_validate(job),
        deduplicated=False,
    )


@router.post("/documents/{document_id}/mark-reviewed", response_model=DocumentOut)
async def mark_knowledge_document_reviewed(
    document_id: str,
    current_user: User = Depends(require_any_role(UserRole.ADMIN, UserRole.SUPPORT_AGENT)),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Mark a knowledge document as reviewed and fresh (Knowledge Quality & Freshness)."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    doc.last_reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(doc)
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.marked_reviewed",
        resource_type="document",
        resource_id=doc.id,
        details={"title": doc.title},
    )
    return DocumentOut.model_validate(doc)


@router.delete("/documents/{document_id}", response_model=DocumentOut)
async def delete_knowledge_document(
    document_id: str,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Soft-archive a knowledge document and deactivate its index entries."""
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    archived = archive_document(db=db, doc=doc)
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="document.archived",
        resource_type="document",
        resource_id=archived.id,
        details={"title": archived.title},
    )
    return DocumentOut.model_validate(archived)


@router.get("/jobs/{job_id}", response_model=IngestionJobOut)
async def get_ingestion_job(
    job_id: str,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> IngestionJobOut:
    """Retrieve status for an ingestion job within the admin's organization."""
    job = (
        db.query(IngestionJob)
        .filter(
            IngestionJob.id == job_id,
            IngestionJob.organization_id == current_user.organization_id,
        )
        .first()
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ingestion job not found")
    return IngestionJobOut.model_validate(job)


@router.get("/search-preview", response_model=SearchPreviewResponse)
async def search_knowledge_preview(
    q: str = Query(min_length=1, max_length=200),
    file_type: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchPreviewResponse:
    """Authorized keyword snippet preview across persisted document chunks (M3)."""
    cleaned_q = q.strip()
    pattern = f"%{cleaned_q}%"

    query = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(
            Document.organization_id == current_user.organization_id,
            Document.conversation_id.is_(None),
            Document.status != DocumentStatus.ARCHIVED,
            Document.status != DocumentStatus.FAILED,
            DocumentChunk.content.ilike(pattern) | Document.title.ilike(pattern),
        )
    )
    if file_type:
        query = query.filter(Document.file_type == file_type.lower().lstrip("."))

    rows = query.order_by(Document.updated_at.desc(), DocumentChunk.chunk_index.asc()).all()

    items: list[SearchPreviewItem] = []
    for chunk, doc in rows:
        if not _user_can_access_document(current_user, doc):
            continue
        snippet = chunk.content[:280] + ("..." if len(chunk.content) > 280 else "")
        items.append(
            SearchPreviewItem(
                chunk_id=chunk.id,
                document_id=doc.id,
                document_title=doc.title,
                file_type=doc.file_type,
                version=doc.version,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                snippet=snippet,
                status=doc.status,
            )
        )
        if len(items) >= limit:
            break

    return SearchPreviewResponse(query=cleaned_q, items=items, total=len(items))


def get_hybrid_retriever() -> HybridRetriever:
    """Dependency provider for HybridRetriever (overridable in tests)."""
    return HybridRetriever()


@router.post("/retrieve", response_model=RetrievalResponse)
async def retrieve_knowledge(
    payload: RetrieveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    retriever: HybridRetriever = Depends(get_hybrid_retriever),
) -> RetrievalResponse:
    """Run ACL-filtered hybrid retrieval (BM25 + Dense + RRF + CrossEncoder)."""
    if not payload.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must not be empty",
        )
    top_k = max(1, min(payload.top_k, 10))
    mode = payload.mode if payload.mode in ("hybrid", "bm25", "dense") else "hybrid"

    result = retriever.retrieve(
        db=db,
        question=payload.query,
        organization_id=current_user.organization_id,
        user_role=current_user.role.value,
        top_k=top_k,
        mode=mode,
    )
    return RetrievalResponse(
        question=result.question,
        normalized_query=result.normalized_query,
        chunks=[
            RetrievedChunkOut(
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
                rrf_score=c.rrf_score,
            )
            for c in result.chunks
        ],
        retrieval_route=result.retrieval_route,
        reranker_used=result.reranker_used,
        rerank_fallback_reason=result.rerank_fallback_reason,
        timings_ms=result.timings_ms,
    )


@router.post("/diagnostics", response_model=RetrievalDiagnosticsResponse)
async def retrieve_diagnostics(
    payload: RetrieveRequest,
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    retriever: HybridRetriever = Depends(get_hybrid_retriever),
) -> RetrievalDiagnosticsResponse:
    """Support/Admin-only hybrid retrieval diagnostics showing BM25, Dense, and RRF stages."""
    if not payload.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must not be empty",
        )
    top_k = max(1, min(payload.top_k, 10))
    result = retriever.retrieve(
        db=db,
        question=payload.query,
        organization_id=current_user.organization_id,
        user_role=current_user.role.value,
        top_k=top_k,
        mode="hybrid",
    )
    return RetrievalDiagnosticsResponse(
        question=result.question,
        normalized_query=result.normalized_query,
        chunks=[
            RetrievedChunkOut(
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
                rrf_score=c.rrf_score,
            )
            for c in result.chunks
        ],
        retrieval_route=result.retrieval_route,
        reranker_used=result.reranker_used,
        rerank_fallback_reason=result.rerank_fallback_reason,
        timings_ms=result.timings_ms,
        bm25_candidates=[
            DiagnosticCandidateOut(
                chunk_id=h.chunk_id,
                document_id=h.document_id,
                document_title=h.document_title,
                section_title=h.section_title,
                page_number=h.page_number,
                rank=h.rank,
                score=round(h.score, 4),
                excerpt=h.content[:200],
            )
            for h in result.diagnostics.bm25_candidates
        ],
        dense_candidates=[
            DiagnosticCandidateOut(
                chunk_id=h.chunk_id,
                document_id=h.document_id,
                document_title=h.document_title,
                section_title=h.section_title,
                page_number=h.page_number,
                rank=h.rank,
                score=round(h.score, 4),
                excerpt=h.content[:200],
            )
            for h in result.diagnostics.dense_candidates
        ],
        rrf_candidates=[
            RetrievedChunkOut(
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
            for c in result.diagnostics.rrf_candidates
        ],
    )
