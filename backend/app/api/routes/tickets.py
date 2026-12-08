"""ITSM Ticket API routes: lifecycle, idempotent draft approval, comments, and SLA policies."""

from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_any_role, require_role
from app.database.session import get_db
from app.models.ticket import (
    SLAPolicy,
    Ticket,
    TicketComment,
    TicketEvent,
    TicketPriority,
    TicketStatus,
    VisibilityScope,
)
from app.models.user import User, UserRole
from app.schemas.tickets import (
    DraftConfirmResponse,
    PaginatedTicketsResponse,
    SLAPolicyOut,
    SLAPolicyUpdateRequest,
    TicketCommentOut,
    TicketCommentRequest,
    TicketCreateRequest,
    TicketDetailOut,
    TicketDraftConfirmRequest,
    TicketEventOut,
    TicketOut,
    TicketResolveRequest,
    TicketSummaryOut,
    TicketUpdateRequest,
)
from app.services.sla_service import compute_sla_status, ensure_org_sla_policies
from app.services.audit_service import record_audit_event
from app.services.ticket_service import (
    add_ticket_comment,
    confirm_or_reject_draft,
    create_ticket_record,
    transition_ticket,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])


def _to_ticket_out(ticket: Ticket) -> TicketOut:
    out = TicketOut.model_validate(ticket)
    out.sla_status = compute_sla_status(ticket)
    return out


def _get_authorized_ticket(db: Session, ticket_id: str, user: User) -> Ticket:
    ticket = (
        db.query(Ticket)
        .filter(
            Ticket.id == ticket_id,
            Ticket.organization_id == user.organization_id,
        )
        .first()
    )
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    if user.role == UserRole.EMPLOYEE and ticket.requester_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


@router.get("/summary", response_model=TicketSummaryOut)
async def get_tickets_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketSummaryOut:
    """Return real ticket counts scoped to current user (employee) or organization (support/admin)."""
    query = db.query(Ticket).filter(Ticket.organization_id == current_user.organization_id)
    if current_user.role == UserRole.EMPLOYEE:
        query = query.filter(Ticket.requester_id == current_user.id)

    rows = query.all()
    open_count = sum(1 for t in rows if t.status == TicketStatus.OPEN)
    in_prog = sum(
        1 for t in rows if t.status in {TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_FOR_USER}
    )
    resolved = sum(1 for t in rows if t.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED})
    at_risk = sum(
        1
        for t in rows
        if t.status not in {TicketStatus.RESOLVED, TicketStatus.CLOSED}
        and compute_sla_status(t) in {"AT_RISK", "BREACHED", "ESCALATED"}
    )
    return TicketSummaryOut(
        total_tickets=len(rows),
        open_tickets=open_count,
        in_progress_tickets=in_prog,
        resolved_tickets=resolved,
        at_risk_or_breached_sla=at_risk,
    )


@router.get("/sla-policies", response_model=list[SLAPolicyOut])
async def list_sla_policies(
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[SLAPolicyOut]:
    """List P1-P4 SLA policies for the organization."""
    policies = ensure_org_sla_policies(db, current_user.organization_id)
    db.commit()
    return [SLAPolicyOut.model_validate(p) for p in policies]


@router.put("/sla-policies/{priority}", response_model=SLAPolicyOut)
async def update_sla_policy(
    priority: TicketPriority,
    payload: SLAPolicyUpdateRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> SLAPolicyOut:
    """Update an organization's P1-P4 SLA policy (Admin only)."""
    try:
        ZoneInfo(payload.timezone_name)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid timezone '{payload.timezone_name}'.",
        ) from exc

    if payload.business_hours_only and payload.business_end_hour <= payload.business_start_hour:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="business_end_hour must be greater than business_start_hour.",
        )

    policies = ensure_org_sla_policies(db, current_user.organization_id)
    policy = next((p for p in policies if p.priority == priority), None)
    if policy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SLA policy not found")

    policy.first_response_minutes = payload.first_response_minutes
    policy.resolution_minutes = payload.resolution_minutes
    policy.business_hours_only = payload.business_hours_only
    policy.business_start_hour = payload.business_start_hour
    policy.business_end_hour = payload.business_end_hour
    policy.timezone_name = payload.timezone_name
    policy.enabled = payload.enabled
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="sla_policy.updated",
        resource_type="sla_policy",
        resource_id=policy.id,
        details={"priority": priority.value, "first_response_minutes": policy.first_response_minutes},
        commit=False,
    )
    db.commit()
    db.refresh(policy)
    return SLAPolicyOut.model_validate(policy)


@router.get("", response_model=PaginatedTicketsResponse)
async def list_tickets(
    q: str | None = Query(default=None, max_length=200),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    assigned_to_me: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedTicketsResponse:
    """List paginated tickets scoped by role and organization."""
    query = db.query(Ticket).filter(Ticket.organization_id == current_user.organization_id)
    if current_user.role == UserRole.EMPLOYEE:
        query = query.filter(Ticket.requester_id == current_user.id)
    elif assigned_to_me:
        query = query.filter(Ticket.assignee_id == current_user.id)

    if status_filter is not None:
        query = query.filter(Ticket.status == status_filter)
    if priority is not None:
        query = query.filter(Ticket.priority == priority)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        query = query.filter(
            Ticket.title.ilike(pat) | Ticket.ticket_number.ilike(pat) | Ticket.category.ilike(pat)
        )

    total = query.count()
    rows = query.order_by(Ticket.created_at.desc()).offset(offset).limit(limit).all()
    return PaginatedTicketsResponse(
        items=[_to_ticket_out(t) for t in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: TicketCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketOut:
    """Create a new support ticket directly."""
    ticket = create_ticket_record(
        db=db,
        organization_id=current_user.organization_id,
        requester_id=current_user.id,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="ticket.created",
        resource_type="ticket",
        resource_id=ticket.id,
        details={"ticket_number": ticket.ticket_number, "priority": ticket.priority.value},
    )
    return _to_ticket_out(ticket)


@router.post("/confirm-draft", response_model=DraftConfirmResponse)
async def confirm_ticket_draft(
    payload: TicketDraftConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DraftConfirmResponse:
    """Idempotently confirm or reject an AI-generated ticket draft."""
    approval, ticket = confirm_or_reject_draft(
        db=db,
        user=current_user,
        idempotency_key=payload.idempotency_key,
        decision=payload.decision,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        conversation_id=payload.conversation_id,
        message_id=payload.message_id,
        source_used=payload.source_used,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action=f"ticket_draft.{approval.decision}",
        resource_type="ticket_approval",
        resource_id=approval.id,
        details={"ticket_id": ticket.id if ticket else None},
    )
    return DraftConfirmResponse(
        decision=approval.decision,
        idempotency_key=approval.idempotency_key,
        ticket=_to_ticket_out(ticket) if ticket is not None else None,
    )


@router.get("/{ticket_id}", response_model=TicketDetailOut)
async def get_ticket_detail(
    ticket_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailOut:
    """Return ticket detail, timeline events, and comments (internal notes hidden from employees)."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    events = (
        db.query(TicketEvent)
        .filter(TicketEvent.ticket_id == ticket.id)
        .order_by(TicketEvent.created_at.asc())
        .all()
    )
    comments = (
        db.query(TicketComment)
        .filter(TicketComment.ticket_id == ticket.id)
        .order_by(TicketComment.created_at.asc())
        .all()
    )
    if current_user.role == UserRole.EMPLOYEE:
        events = [e for e in events if e.visibility == VisibilityScope.PUBLIC]
        comments = [c for c in comments if c.visibility == VisibilityScope.PUBLIC]

    base = _to_ticket_out(ticket)
    return TicketDetailOut(
        **base.model_dump(),
        events=[TicketEventOut.model_validate(e) for e in events],
        comments=[TicketCommentOut.model_validate(c) for c in comments],
    )


@router.patch("/{ticket_id}", response_model=TicketOut)
async def update_ticket(
    ticket_id: str,
    payload: TicketUpdateRequest,
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> TicketOut:
    """Update ticket status, priority, or assignee (Support Agent / Admin only)."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    if payload.assignee_id is not None:
        assignee = (
            db.query(User)
            .filter(
                User.id == payload.assignee_id,
                User.organization_id == current_user.organization_id,
                User.is_active.is_(True),
            )
            .first()
        )
        if assignee is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee not found")

    updated = transition_ticket(
        db=db,
        ticket=ticket,
        actor=current_user,
        next_status=payload.status,
        next_priority=payload.priority,
        assignee_id=payload.assignee_id,
    )
    return _to_ticket_out(updated)


@router.post("/{ticket_id}/claim", response_model=TicketOut)
async def claim_ticket(
    ticket_id: str,
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> TicketOut:
    """Assign ticket to the current support agent / admin."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    next_stat = TicketStatus.IN_PROGRESS if ticket.status in {TicketStatus.OPEN, TicketStatus.ASSIGNED} else None
    updated = transition_ticket(
        db=db,
        ticket=ticket,
        actor=current_user,
        assignee_id=current_user.id,
        next_status=next_stat,
    )
    return _to_ticket_out(updated)


@router.post("/{ticket_id}/resolve", response_model=TicketOut)
async def resolve_ticket(
    ticket_id: str,
    payload: TicketResolveRequest,
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> TicketOut:
    """Resolve ticket with resolution notes and queue a candidate VerifiedResolution."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    updated = transition_ticket(
        db=db,
        ticket=ticket,
        actor=current_user,
        next_status=TicketStatus.RESOLVED,
        resolution_notes=payload.resolution_notes,
    )
    return _to_ticket_out(updated)


@router.post("/{ticket_id}/reopen", response_model=TicketOut)
async def reopen_ticket(
    ticket_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketOut:
    """Reopen a resolved or closed ticket."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    updated = transition_ticket(
        db=db,
        ticket=ticket,
        actor=current_user,
        next_status=TicketStatus.IN_PROGRESS,
    )
    return _to_ticket_out(updated)


@router.post("/{ticket_id}/comments", response_model=TicketCommentOut, status_code=status.HTTP_201_CREATED)
async def post_ticket_comment(
    ticket_id: str,
    payload: TicketCommentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketCommentOut:
    """Add a public reply or internal note to an authorized ticket."""
    ticket = _get_authorized_ticket(db, ticket_id, current_user)
    comment = add_ticket_comment(
        db=db,
        ticket=ticket,
        author=current_user,
        body=payload.body,
        visibility=payload.visibility,
    )
    return TicketCommentOut.model_validate(comment)
