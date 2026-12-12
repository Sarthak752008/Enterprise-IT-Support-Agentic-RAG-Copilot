"""Audit logging helper for recording security and operational events."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.middleware import get_request_id
from app.database.mongo import mirror_audit_event_to_mongo
from app.models.audit import AuditLog


def record_audit_event(
    db: Session,
    *,
    organization_id: str | None,
    actor_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    outcome: str = "success",
    actor_email: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> AuditLog:
    """Persist an immutable audit log entry (never stores secrets or raw passwords)."""
    entry = AuditLog(
        organization_id=organization_id,
        actor_id=actor_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        details=details or {},
        ip_address=ip_address,
        request_id=get_request_id(),
    )
    db.add(entry)
    if commit:
        db.commit()
    else:
        db.flush()
    mirror_audit_event_to_mongo(
        {
            "id": entry.id,
            "organization_id": organization_id,
            "actor_id": actor_id,
            "actor_email": actor_email,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "details": details or {},
            "request_id": entry.request_id,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }
    )
    return entry
