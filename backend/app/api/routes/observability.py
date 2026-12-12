"""Observability metrics and audit log endpoints (RBAC + tenant scoped)."""

from datetime import datetime
import statistics
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.auth.dependencies import require_any_role, require_role
from app.core.config import get_settings
from app.database.mongo import get_mongo_status
from app.database.session import get_db
from app.models.audit import AuditLog
from app.models.conversation import ChatMessage, Conversation
from app.models.document import Document, DocumentStatus
from app.models.ticket import Ticket, TicketStatus
from app.models.user import User, UserRole
from app.services.sla_service import compute_sla_status

router = APIRouter(prefix="/observability", tags=["observability"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str | None
    actor_id: str | None
    actor_email: str | None
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    details: dict[str, Any]
    ip_address: str | None
    request_id: str | None
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    items: list[AuditLogOut]
    total: int
    limit: int
    offset: int


class ObservabilityMetricsOut(BaseModel):
    total_ai_requests: int
    source_counts: dict[str, int]
    verification_counts: dict[str, int]
    average_latency_ms: float | None
    p95_latency_ms: float | None
    total_prompt_tokens: int
    total_completion_tokens: int
    indexed_documents: int
    failed_documents: int
    total_tickets: int
    unresolved_tickets: int
    at_risk_or_breached_sla: int


@router.get("/metrics", response_model=ObservabilityMetricsOut)
async def get_observability_metrics(
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ObservabilityMetricsOut:
    """Return real organization-scoped AI, KB, and ticket observability metrics."""
    org_id = current_user.organization_id

    assistant_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.organization_id == org_id, ChatMessage.role == "assistant")
        .all()
    )
    source_counts: dict[str, int] = {}
    verification_counts: dict[str, int] = {}
    latencies: list[int] = []
    prompt_tokens = 0
    completion_tokens = 0

    for msg in assistant_msgs:
        src = msg.source_used or "unknown"
        source_counts[src] = source_counts.get(src, 0) + 1
        ver = msg.verification_status or "unknown"
        verification_counts[ver] = verification_counts.get(ver, 0) + 1
        if msg.latency_ms is not None:
            latencies.append(msg.latency_ms)
        prompt_tokens += msg.prompt_tokens or 0
        completion_tokens += msg.completion_tokens or 0

    avg_lat = round(statistics.mean(latencies), 2) if latencies else None
    p95_lat: float | None = None
    if latencies:
        ordered = sorted(latencies)
        idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
        p95_lat = float(ordered[idx])

    indexed_docs = (
        db.query(Document)
        .filter(Document.organization_id == org_id, Document.status == DocumentStatus.INDEXED)
        .count()
    )
    failed_docs = (
        db.query(Document)
        .filter(Document.organization_id == org_id, Document.status == DocumentStatus.FAILED)
        .count()
    )

    tickets = db.query(Ticket).filter(Ticket.organization_id == org_id).all()
    unresolved = [t for t in tickets if t.status not in {TicketStatus.RESOLVED, TicketStatus.CLOSED}]
    sla_risk = sum(
        1 for t in unresolved if compute_sla_status(t) in {"AT_RISK", "BREACHED", "ESCALATED"}
    )

    return ObservabilityMetricsOut(
        total_ai_requests=len(assistant_msgs),
        source_counts=source_counts,
        verification_counts=verification_counts,
        average_latency_ms=avg_lat,
        p95_latency_ms=p95_lat,
        total_prompt_tokens=prompt_tokens,
        total_completion_tokens=completion_tokens,
        indexed_documents=indexed_docs,
        failed_documents=failed_docs,
        total_tickets=len(tickets),
        unresolved_tickets=len(unresolved),
        at_risk_or_breached_sla=sla_risk,
    )


@router.get("/audit-logs", response_model=PaginatedAuditLogsResponse)
async def list_audit_logs(
    action: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> PaginatedAuditLogsResponse:
    """List paginated audit logs scoped to the admin's organization."""
    query = db.query(AuditLog).filter(AuditLog.organization_id == current_user.organization_id)
    if action and action.strip():
        query = query.filter(AuditLog.action == action.strip())
    total = query.count()
    rows = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
    return PaginatedAuditLogsResponse(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


class SystemStatusOut(BaseModel):
    primary_database: str
    mongodb_status: str
    llm_mode: str
    llm_providers: dict[str, Any] = {}
    vector_store: str
    users: int
    conversations: int
    tickets: int
    shared_docs: int
    private_uploads: int


@router.get("/system-status", response_model=SystemStatusOut)
async def get_system_status(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> SystemStatusOut:
    """Return live operational summary and database/LLM/vector connectivity (admin only)."""
    from app.agents.llm import get_multimodel_status

    settings = get_settings()
    mongo = get_mongo_status()
    providers = get_multimodel_status()
    org_id = current_user.organization_id

    primary_db = "postgresql" if settings.database_url.startswith("postgresql") else "sqlite"
    active_labels: list[str] = []
    if providers["groq"]["status"] == "configured":
        active_labels.append(f"Groq ({settings.llm_model})")
    if providers["gemini"]["status"] == "configured":
        active_labels.append(f"Gemini ({settings.gemini_model})")
    if providers["ollama"]["status"] == "connected":
        active_labels.append(f"Ollama ({settings.ollama_model})")
    llm_mode = " + ".join(active_labels) if active_labels else "degraded (no LLM configured)"

    users_count = db.query(User).filter(User.organization_id == org_id).count()
    convs_count = db.query(Conversation).filter(Conversation.organization_id == org_id).count()
    tickets_count = db.query(Ticket).filter(Ticket.organization_id == org_id).count()
    shared_docs = (
        db.query(Document)
        .filter(
            Document.organization_id == org_id,
            Document.conversation_id.is_(None),
            Document.status != DocumentStatus.ARCHIVED,
        )
        .count()
    )
    private_uploads = (
        db.query(Document)
        .filter(
            Document.organization_id == org_id,
            Document.conversation_id.is_not(None),
            Document.status != DocumentStatus.ARCHIVED,
        )
        .count()
    )

    return SystemStatusOut(
        primary_database=primary_db,
        mongodb_status=str(mongo["status"]),
        llm_mode=llm_mode,
        llm_providers=providers,
        vector_store=settings.vector_store_backend,
        users=users_count,
        conversations=convs_count,
        tickets=tickets_count,
        shared_docs=shared_docs,
        private_uploads=private_uploads,
    )
