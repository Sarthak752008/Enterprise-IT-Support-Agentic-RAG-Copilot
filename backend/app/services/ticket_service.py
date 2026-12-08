"""Ticket lifecycle service with state machine validation, idempotent draft confirmation, and audit events."""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.ticket import (
    Ticket,
    TicketApproval,
    TicketComment,
    TicketEvent,
    TicketPriority,
    TicketStatus,
    VerifiedResolution,
    VisibilityScope,
)
from app.models.user import User, UserRole
from app.services.sla_service import apply_sla_deadlines


ALLOWED_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.OPEN: {TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED},
    TicketStatus.ASSIGNED: {TicketStatus.IN_PROGRESS, TicketStatus.WAITING_FOR_USER, TicketStatus.RESOLVED, TicketStatus.OPEN},
    TicketStatus.IN_PROGRESS: {TicketStatus.WAITING_FOR_USER, TicketStatus.RESOLVED, TicketStatus.ASSIGNED},
    TicketStatus.WAITING_FOR_USER: {TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED},
    TicketStatus.RESOLVED: {TicketStatus.CLOSED, TicketStatus.IN_PROGRESS},
    TicketStatus.CLOSED: {TicketStatus.IN_PROGRESS},
}


def _next_ticket_number(db: Session) -> str:
    count = db.query(func.count(Ticket.id)).scalar() or 0
    seq = int(count) + 1
    while True:
        candidate = f"IT-{seq:06d}"
        exists = db.query(Ticket.id).filter(Ticket.ticket_number == candidate).first()
        if exists is None:
            return candidate
        seq += 1


def create_ticket_record(
    *,
    db: Session,
    organization_id: str,
    requester_id: str,
    title: str,
    description: str,
    category: str = "General IT",
    priority: TicketPriority = TicketPriority.P3,
    source_conversation_id: str | None = None,
    source_used: str | None = None,
) -> Ticket:
    """Create a new ticket, compute SLA deadlines, and log creation event."""
    ticket = Ticket(
        ticket_number=_next_ticket_number(db),
        organization_id=organization_id,
        requester_id=requester_id,
        title=title.strip(),
        description=description.strip(),
        category=category.strip() or "General IT",
        priority=priority,
        status=TicketStatus.OPEN,
        source_conversation_id=source_conversation_id,
        source_used=source_used,
    )
    db.add(ticket)
    db.flush()

    apply_sla_deadlines(db, ticket)
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            organization_id=organization_id,
            actor_id=requester_id,
            event_type="ticket_created",
            old_value=None,
            new_value=f"{ticket.status.value} ({ticket.priority.value})",
            visibility=VisibilityScope.PUBLIC,
        )
    )
    db.commit()
    db.refresh(ticket)
    return ticket


def confirm_or_reject_draft(
    *,
    db: Session,
    user: User,
    idempotency_key: str,
    decision: str,
    title: str,
    description: str,
    category: str,
    priority: TicketPriority,
    conversation_id: str | None = None,
    message_id: str | None = None,
    source_used: str | None = None,
) -> tuple[TicketApproval, Ticket | None]:
    """
    Persist employee confirmation or rejection idempotently.
    Retries with the same idempotency_key return the existing approval & ticket without duplicates.
    """
    existing = (
        db.query(TicketApproval)
        .filter(TicketApproval.idempotency_key == idempotency_key)
        .first()
    )
    if existing is not None:
        if existing.user_id != user.id or existing.organization_id != user.organization_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid approval key")
        ticket = (
            db.query(Ticket).filter(Ticket.id == existing.ticket_id).first()
            if existing.ticket_id
            else None
        )
        return existing, ticket

    if decision == "rejected":
        approval = TicketApproval(
            organization_id=user.organization_id,
            user_id=user.id,
            conversation_id=conversation_id,
            message_id=message_id,
            idempotency_key=idempotency_key,
            decision="rejected",
            ticket_id=None,
        )
        db.add(approval)
        db.commit()
        db.refresh(approval)
        return approval, None

    ticket = create_ticket_record(
        db=db,
        organization_id=user.organization_id,
        requester_id=user.id,
        title=title,
        description=description,
        category=category,
        priority=priority,
        source_conversation_id=conversation_id,
        source_used=source_used,
    )
    approval = TicketApproval(
        organization_id=user.organization_id,
        user_id=user.id,
        conversation_id=conversation_id,
        message_id=message_id,
        idempotency_key=idempotency_key,
        decision="confirmed",
        ticket_id=ticket.id,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return approval, ticket


def transition_ticket(
    *,
    db: Session,
    ticket: Ticket,
    actor: User,
    next_status: TicketStatus | None = None,
    next_priority: TicketPriority | None = None,
    assignee_id: str | None = None,
    resolution_notes: str | None = None,
) -> Ticket:
    """Validate state transition and record TicketEvent audit entries."""
    now = datetime.now(timezone.utc)

    if next_priority is not None and next_priority != ticket.priority:
        old_prio = ticket.priority.value
        ticket.priority = next_priority
        apply_sla_deadlines(db, ticket, base_time=ticket.created_at)
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                organization_id=ticket.organization_id,
                actor_id=actor.id,
                event_type="priority_changed",
                old_value=old_prio,
                new_value=next_priority.value,
                visibility=VisibilityScope.PUBLIC,
            )
        )

    if assignee_id is not None and assignee_id != ticket.assignee_id:
        old_assignee = ticket.assignee_id
        ticket.assignee_id = assignee_id
        if ticket.status == TicketStatus.OPEN and next_status is None:
            next_status = TicketStatus.ASSIGNED
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                organization_id=ticket.organization_id,
                actor_id=actor.id,
                event_type="ticket_assigned",
                old_value=old_assignee,
                new_value=assignee_id,
                visibility=VisibilityScope.PUBLIC,
            )
        )

    if next_status is not None and next_status != ticket.status:
        allowed = ALLOWED_TRANSITIONS.get(ticket.status, set())
        if next_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid ticket transition from {ticket.status.value} to {next_status.value}.",
            )
        old_status = ticket.status.value
        ticket.status = next_status
        if next_status in {TicketStatus.IN_PROGRESS, TicketStatus.WAITING_FOR_USER, TicketStatus.RESOLVED} and ticket.first_response_at is None:
            ticket.first_response_at = now
        if next_status == TicketStatus.RESOLVED:
            ticket.resolved_at = now
            if resolution_notes:
                ticket.resolution_notes = resolution_notes.strip()
            # Create candidate verified resolution pending admin review
            db.add(
                VerifiedResolution(
                    ticket_id=ticket.id,
                    organization_id=ticket.organization_id,
                    title=ticket.title,
                    problem_summary=ticket.description,
                    resolution_summary=resolution_notes.strip() if resolution_notes else "Resolved by IT Support.",
                    status="pending_review",
                    submitted_by=actor.id,
                )
            )
        if next_status == TicketStatus.CLOSED:
            ticket.closed_at = now
        if next_status == TicketStatus.IN_PROGRESS and old_status in {"RESOLVED", "CLOSED"}:
            ticket.resolved_at = None
            ticket.closed_at = None

        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                organization_id=ticket.organization_id,
                actor_id=actor.id,
                event_type="status_changed",
                old_value=old_status,
                new_value=next_status.value,
                visibility=VisibilityScope.PUBLIC,
            )
        )

    db.commit()
    db.refresh(ticket)
    return ticket


def add_ticket_comment(
    *,
    db: Session,
    ticket: Ticket,
    author: User,
    body: str,
    visibility: VisibilityScope,
) -> TicketComment:
    """Add a public reply or internal note; employees can only post public comments."""
    if author.role == UserRole.EMPLOYEE and visibility == VisibilityScope.INTERNAL:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees cannot post internal technician notes.",
        )

    comment = TicketComment(
        ticket_id=ticket.id,
        organization_id=ticket.organization_id,
        author_id=author.id,
        body=body.strip(),
        visibility=visibility,
    )
    db.add(comment)
    if author.role in {UserRole.SUPPORT_AGENT, UserRole.ADMIN} and visibility == VisibilityScope.PUBLIC:
        if ticket.first_response_at is None:
            ticket.first_response_at = datetime.now(timezone.utc)
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            organization_id=ticket.organization_id,
            actor_id=author.id,
            event_type="comment_added",
            old_value=None,
            new_value=visibility.value,
            visibility=visibility,
        )
    )
    db.commit()
    db.refresh(comment)
    return comment
