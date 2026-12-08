"""SLA policy management, business-hour deadline calculation, and breach detection."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.ticket import SLAPolicy, Ticket, TicketEvent, TicketPriority, TicketStatus, VisibilityScope

DEFAULT_SLA_TARGETS: dict[TicketPriority, tuple[int, int]] = {
    TicketPriority.P1: (15, 240),
    TicketPriority.P2: (60, 480),
    TicketPriority.P3: (240, 1440),
    TicketPriority.P4: (480, 2880),
}


def ensure_org_sla_policies(db: Session, organization_id: str) -> list[SLAPolicy]:
    """Ensure default P1-P4 SLA policies exist for an organization."""
    existing = (
        db.query(SLAPolicy)
        .filter(SLAPolicy.organization_id == organization_id)
        .order_by(SLAPolicy.priority.asc())
        .all()
    )
    if existing:
        return existing

    policies = [
        SLAPolicy(
            organization_id=organization_id,
            priority=prio,
            first_response_minutes=resp_min,
            resolution_minutes=res_min,
            business_hours_only=prio not in {TicketPriority.P1},
            business_start_hour=9,
            business_end_hour=18,
            timezone_name="UTC",
            enabled=True,
        )
        for prio, (resp_min, res_min) in DEFAULT_SLA_TARGETS.items()
    ]
    db.add_all(policies)
    db.flush()
    return policies


def add_business_minutes(
    start_utc: datetime,
    minutes: int,
    *,
    business_hours_only: bool = True,
    business_start_hour: int = 9,
    business_end_hour: int = 18,
    timezone_name: str = "UTC",
) -> datetime:
    """Add minutes respecting configurable business hours and weekends, returning UTC."""
    if start_utc.tzinfo is None:
        start_utc = start_utc.replace(tzinfo=timezone.utc)
    if not business_hours_only or business_end_hour <= business_start_hour:
        return start_utc + timedelta(minutes=minutes)

    tz = ZoneInfo(timezone_name)
    current = start_utc.astimezone(tz)
    remaining = max(0, minutes)

    while remaining > 0:
        # Skip Saturday (5) and Sunday (6)
        if current.weekday() >= 5:
            next_day = (current + timedelta(days=1)).replace(
                hour=business_start_hour, minute=0, second=0, microsecond=0
            )
            current = next_day
            continue

        day_start = current.replace(hour=business_start_hour, minute=0, second=0, microsecond=0)
        day_end = current.replace(hour=business_end_hour, minute=0, second=0, microsecond=0)

        if current < day_start:
            current = day_start
        elif current >= day_end:
            current = (current + timedelta(days=1)).replace(
                hour=business_start_hour, minute=0, second=0, microsecond=0
            )
            continue

        avail_minutes = int((day_end - current).total_seconds() // 60)
        if avail_minutes <= 0:
            current = (current + timedelta(days=1)).replace(
                hour=business_start_hour, minute=0, second=0, microsecond=0
            )
            continue

        if remaining <= avail_minutes:
            current = current + timedelta(minutes=remaining)
            remaining = 0
        else:
            remaining -= avail_minutes
            current = (current + timedelta(days=1)).replace(
                hour=business_start_hour, minute=0, second=0, microsecond=0
            )

    return current.astimezone(timezone.utc)


def apply_sla_deadlines(db: Session, ticket: Ticket, base_time: datetime | None = None) -> None:
    """Compute and attach first_response_due_at, resolution_due_at, and escalation_at."""
    policies = ensure_org_sla_policies(db, ticket.organization_id)
    policy = next((p for p in policies if p.priority == ticket.priority), None)
    if policy is None or not policy.enabled:
        return

    now = base_time or ticket.created_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    ticket.sla_policy_id = policy.id
    ticket.first_response_due_at = add_business_minutes(
        now,
        policy.first_response_minutes,
        business_hours_only=policy.business_hours_only,
        business_start_hour=policy.business_start_hour,
        business_end_hour=policy.business_end_hour,
        timezone_name=policy.timezone_name,
    )
    ticket.resolution_due_at = add_business_minutes(
        now,
        policy.resolution_minutes,
        business_hours_only=policy.business_hours_only,
        business_start_hour=policy.business_start_hour,
        business_end_hour=policy.business_end_hour,
        timezone_name=policy.timezone_name,
    )
    # Escalation triggers at 85% of resolution window
    esc_minutes = max(1, int(policy.resolution_minutes * 0.85))
    ticket.escalation_at = add_business_minutes(
        now,
        esc_minutes,
        business_hours_only=policy.business_hours_only,
        business_start_hour=policy.business_start_hour,
        business_end_hour=policy.business_end_hour,
        timezone_name=policy.timezone_name,
    )


def compute_sla_status(ticket: Ticket, now: datetime | None = None) -> str:
    """Compute ON_TRACK, AT_RISK, BREACHED, ESCALATED, or MET based on real deadlines."""
    if ticket.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
        if ticket.resolved_at and ticket.resolution_due_at:
            res_at = ticket.resolved_at.replace(tzinfo=timezone.utc) if ticket.resolved_at.tzinfo is None else ticket.resolved_at
            due_at = ticket.resolution_due_at.replace(tzinfo=timezone.utc) if ticket.resolution_due_at.tzinfo is None else ticket.resolution_due_at
            return "BREACHED" if res_at > due_at else "MET"
        return "MET"

    if ticket.resolution_due_at is None:
        return "ON_TRACK"

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)

    due = ticket.resolution_due_at
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    if current > due:
        return "BREACHED"

    if ticket.escalation_at is not None:
        esc = ticket.escalation_at
        if esc.tzinfo is None:
            esc = esc.replace(tzinfo=timezone.utc)
        if current >= esc:
            return "ESCALATED"

    created = ticket.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    total_span = (due - created).total_seconds()
    elapsed = (current - created).total_seconds()
    if total_span > 0 and (elapsed / total_span) >= 0.75:
        return "AT_RISK"

    return "ON_TRACK"


def record_sla_breach_events(db: Session, now: datetime | None = None) -> int:
    """Scan active tickets and record in-app escalation events when past escalation/due time."""
    current = now or datetime.now(timezone.utc)
    active_tickets = (
        db.query(Ticket)
        .filter(Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]))
        .all()
    )
    created_count = 0
    for ticket in active_tickets:
        sla_state = compute_sla_status(ticket, now=current)
        if sla_state in {"BREACHED", "ESCALATED"}:
            already = (
                db.query(TicketEvent.id)
                .filter(
                    TicketEvent.ticket_id == ticket.id,
                    TicketEvent.event_type == "sla_escalation",
                    TicketEvent.new_value == sla_state,
                )
                .first()
            )
            if already is None:
                db.add(
                    TicketEvent(
                        ticket_id=ticket.id,
                        organization_id=ticket.organization_id,
                        actor_id=None,
                        event_type="sla_escalation",
                        old_value=None,
                        new_value=sla_state,
                        visibility=VisibilityScope.INTERNAL,
                    )
                )
                created_count += 1
    if created_count:
        db.commit()
    return created_count
