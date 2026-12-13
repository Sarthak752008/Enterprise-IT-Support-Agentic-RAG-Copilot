"""Document ingestion service: upload, deduplication, chunking, reprocess, and archive."""

from datetime import datetime, timezone
import hashlib

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import (
    AccessScope,
    Document,
    DocumentChunk,
    DocumentStatus,
    IngestionJob,
    JobStatus,
)
from app.models.user import UserRole
from app.rag.chunking import chunk_sections
from app.rag.index_adapter import ActiveVectorIndexAdapter, VectorIndexAdapter
from app.rag.parsers import DocumentParseError, parse_document_bytes
from app.services.storage import StorageBackend, get_file_storage


def _default_allowed_roles(access_scope: AccessScope, allowed_roles: list[str] | None) -> list[str]:
    if access_scope == AccessScope.ORGANIZATION:
        return [UserRole.EMPLOYEE.value, UserRole.SUPPORT_AGENT.value, UserRole.ADMIN.value]
    valid = {r.value for r in UserRole}
    filtered = [r for r in (allowed_roles or []) if r in valid]
    return filtered or [UserRole.ADMIN.value]


def ingest_uploaded_document(
    *,
    db: Session,
    organization_id: str,
    uploaded_by: str,
    title: str,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
    access_scope: AccessScope = AccessScope.ORGANIZATION,
    allowed_roles: list[str] | None = None,
    conversation_id: str | None = None,
    storage: StorageBackend | None = None,
    index_adapter: VectorIndexAdapter | None = None,
) -> tuple[Document, IngestionJob, bool]:
    """
    Validate, deduplicate, parse, chunk, and persist an uploaded document.
    Returns (document, job, was_deduplicated).
    """
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_ENTITY_TOO_LARGE
            if hasattr(status, "HTTP_413_CONTENT_ENTITY_TOO_LARGE")
            else 413,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )

    checksum = hashlib.sha256(raw_bytes).hexdigest()

    # Checksum deduplication for active (non-archived) documents in the same org
    existing = (
        db.query(Document)
        .filter(
            Document.organization_id == organization_id,
            Document.checksum == checksum,
            Document.conversation_id == conversation_id,
            Document.status != DocumentStatus.ARCHIVED,
        )
        .first()
    )
    if existing is not None:
        latest_job = (
            db.query(IngestionJob)
            .filter(IngestionJob.document_id == existing.id)
            .order_by(IngestionJob.created_at.desc())
            .first()
        )
        if latest_job is None:
            latest_job = IngestionJob(
                document_id=existing.id,
                organization_id=organization_id,
                status=JobStatus.COMPLETED,
                chunks_created=existing.chunk_count,
                completed_at=datetime.now(timezone.utc),
            )
            db.add(latest_job)
            db.commit()
        return existing, latest_job, True

    storage = storage or get_file_storage(db)
    index_adapter = index_adapter or ActiveVectorIndexAdapter()

    # Validate file extension/MIME before storing
    try:
        parsed = parse_document_bytes(
            filename=filename, content_type=content_type, raw_bytes=raw_bytes
        )
        parse_error: str | None = None
    except DocumentParseError as exc:
        # Reject unsupported extension/MIME immediately without storing
        msg = str(exc)
        if "Unsupported file type" in msg or "MIME type" in msg or "empty" in msg.lower():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg) from exc
        parsed = None
        parse_error = msg

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    storage_key = storage.save(
        organization_id=organization_id, filename=filename, content=raw_bytes
    )

    roles = _default_allowed_roles(access_scope, allowed_roles)
    doc = Document(
        organization_id=organization_id,
        title=title.strip() or filename,
        original_filename=filename,
        file_type=parsed.file_type if parsed else ext,
        file_size=len(raw_bytes),
        checksum=checksum,
        storage_key=storage_key,
        uploaded_by=uploaded_by,
        conversation_id=conversation_id,
        access_scope=access_scope,
        allowed_roles=roles,
        version=1,
        status=DocumentStatus.PROCESSING,
    )
    db.add(doc)
    db.flush()

    job = IngestionJob(
        document_id=doc.id,
        organization_id=organization_id,
        status=JobStatus.RUNNING,
    )
    db.add(job)
    db.flush()

    if parsed is None or parse_error is not None:
        doc.status = DocumentStatus.FAILED
        doc.error_message = parse_error or "Document parsing failed."
        job.status = JobStatus.FAILED
        job.error_message = doc.error_message
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(doc)
        db.refresh(job)
        return doc, job, False

    chunk_drafts = chunk_sections(
        parsed.sections,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    chunk_rows = [
        DocumentChunk(
            document_id=doc.id,
            organization_id=organization_id,
            conversation_id=conversation_id,
            page_number=draft.page_number,
            section_title=draft.section_title,
            chunk_index=draft.chunk_index,
            content=draft.content,
            content_hash=draft.content_hash,
            source_version=doc.version,
            allowed_roles=roles,
        )
        for draft in chunk_drafts
    ]
    db.add_all(chunk_rows)
    db.flush()

    idx_result = index_adapter.index_chunks(document_id=doc.id, chunks=chunk_rows, document=doc)
    doc.page_count = parsed.page_count
    doc.chunk_count = len(chunk_rows)
    doc.status = idx_result.status
    if idx_result.status == DocumentStatus.INDEXED:
        doc.indexed_at = datetime.now(timezone.utc)
    doc.error_message = None

    job.status = JobStatus.COMPLETED
    job.chunks_created = len(chunk_rows)
    job.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(doc)
    db.refresh(job)
    return doc, job, False


def reprocess_document(
    *,
    db: Session,
    doc: Document,
    storage: StorageBackend | None = None,
    index_adapter: VectorIndexAdapter | None = None,
) -> tuple[Document, IngestionJob]:
    """Re-parse and re-chunk an existing document, incrementing its version safely."""
    settings = get_settings()
    storage = storage or get_file_storage(db, doc.storage_key)
    index_adapter = index_adapter or ActiveVectorIndexAdapter()

    raw_bytes = storage.read(doc.storage_key)
    job = IngestionJob(
        document_id=doc.id,
        organization_id=doc.organization_id,
        status=JobStatus.RUNNING,
    )
    db.add(job)
    db.flush()

    try:
        parsed = parse_document_bytes(
            filename=doc.original_filename, content_type=None, raw_bytes=raw_bytes
        )
    except DocumentParseError as exc:
        doc.status = DocumentStatus.FAILED
        doc.error_message = str(exc)
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(doc)
        db.refresh(job)
        return doc, job

    # Remove old chunks and index entries before creating new version chunks
    index_adapter.delete_document_entries(
        document_id=doc.id, organization_id=doc.organization_id
    )
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()

    next_version = doc.version + 1
    chunk_drafts = chunk_sections(
        parsed.sections,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    chunk_rows = [
        DocumentChunk(
            document_id=doc.id,
            organization_id=doc.organization_id,
            page_number=draft.page_number,
            section_title=draft.section_title,
            chunk_index=draft.chunk_index,
            content=draft.content,
            content_hash=draft.content_hash,
            source_version=next_version,
            allowed_roles=doc.allowed_roles,
        )
        for draft in chunk_drafts
    ]
    db.add_all(chunk_rows)
    db.flush()

    idx_result = index_adapter.index_chunks(document_id=doc.id, chunks=chunk_rows, document=doc)
    doc.version = next_version
    doc.page_count = parsed.page_count
    doc.chunk_count = len(chunk_rows)
    doc.status = idx_result.status
    doc.error_message = None
    if idx_result.status == DocumentStatus.INDEXED:
        doc.indexed_at = datetime.now(timezone.utc)

    job.status = JobStatus.COMPLETED
    job.chunks_created = len(chunk_rows)
    job.completed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(doc)
    db.refresh(job)
    return doc, job


def archive_document(
    *,
    db: Session,
    doc: Document,
    index_adapter: VectorIndexAdapter | None = None,
) -> Document:
    """Soft-archive a document and remove its entries from the vector index."""
    index_adapter = index_adapter or ActiveVectorIndexAdapter()
    index_adapter.delete_document_entries(
        document_id=doc.id, organization_id=doc.organization_id
    )
    doc.status = DocumentStatus.ARCHIVED
    db.commit()
    db.refresh(doc)
    return doc


def update_document_content(
    *,
    db: Session,
    doc: Document,
    title: str,
    content_text: str,
    storage: StorageBackend | None = None,
    index_adapter: VectorIndexAdapter | None = None,
) -> tuple[Document, IngestionJob]:
    """Update a text/markdown document's title & content from the Docs Editor, creating a new version."""
    settings = get_settings()
    storage = storage or get_file_storage(db)
    index_adapter = index_adapter or ActiveVectorIndexAdapter()

    raw_bytes = content_text.encode("utf-8")
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if not content_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document content cannot be empty.",
        )
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Document exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )

    ext = doc.file_type if doc.file_type in {"md", "txt"} else "md"
    filename = doc.original_filename if doc.original_filename.endswith((".md", ".txt")) else f"{doc.id}.md"
    new_storage_key = storage.save(
        organization_id=doc.organization_id, filename=filename, content=raw_bytes
    )

    doc.title = title.strip() or doc.title
    doc.file_type = ext
    doc.original_filename = filename
    doc.file_size = len(raw_bytes)
    doc.checksum = hashlib.sha256(raw_bytes).hexdigest()
    doc.storage_key = new_storage_key
    db.flush()

    return reprocess_document(
        db=db, doc=doc, storage=storage, index_adapter=index_adapter
    )
