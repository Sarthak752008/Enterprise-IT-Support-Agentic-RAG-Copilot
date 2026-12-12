"""Approval Gate endpoints for SHA-256 bound simulated IT remediation actions."""

from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.session import get_db
from app.models.approval import ActionApproval
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_event
from app.tools.diagnostics import execute_simulated_action

router = APIRouter(prefix="/approvals", tags=["approvals"])


class ApprovalDecisionIn(BaseModel):
    decision: Literal["approve", "reject"]


class ActionApprovalOut(BaseModel):
    id: str
    conversation_id: str
    action_name: str
    reason: str
    impact_summary: str
    parameters: dict[str, Any]
    status: str
    verification: dict[str, Any] | None = None
    expires_at: datetime
    decided_at: datetime | None = None
    created_at: datetime


def compute_approval_hash(action_name: str, parameters: dict[str, Any]) -> str:
    payload = json.dumps({"action_name": action_name, "parameters": parameters}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def serialize_approval(row: ActionApproval) -> ActionApprovalOut:
    return ActionApprovalOut(
        id=row.id,
        conversation_id=row.conversation_id,
        action_name=row.action_name,
        reason=row.reason,
        impact_summary=row.impact_summary,
        parameters=row.parameters_json or {},
        status=row.status,
        verification=row.verification_json,
        expires_at=row.expires_at,
        decided_at=row.decided_at,
        created_at=row.created_at,
    )


@router.get("/{approval_id}", response_model=ActionApprovalOut)
async def get_approval(
    approval_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ActionApprovalOut:
    """Fetch an action approval request enforcing owner or support/admin authorization."""
    row = db.query(ActionApproval).filter(ActionApproval.id == approval_id).first()
    if row is None or row.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    if row.user_id != current_user.id and current_user.role not in {
        UserRole.SUPPORT_AGENT,
        UserRole.ADMIN,
    }:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return serialize_approval(row)


@router.post("/{approval_id}/decide", response_model=ActionApprovalOut)
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ActionApprovalOut:
    """Approve or reject a pending simulated action with SHA-256 integrity & expiry checks."""
    row = db.query(ActionApproval).filter(ActionApproval.id == approval_id).first()
    if row is None or row.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    if row.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the requester can decide")
    if row.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval already finalized ({row.status}).",
        )

    now = datetime.now(timezone.utc)
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        row.status = "expired"
        row.decided_at = now
        db.commit()
        db.refresh(row)
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Approval request expired")

    expected_hash = compute_approval_hash(row.action_name, row.parameters_json or {})
    if expected_hash != row.payload_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval payload integrity check failed.",
        )

    if payload.decision == "reject":
        row.status = "rejected"
        row.decided_at = now
        record_audit_event(
            db,
            organization_id=current_user.organization_id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            action="approval.rejected",
            resource_type="action_approval",
            resource_id=row.id,
            details={"action_name": row.action_name},
            commit=True,
        )
        db.refresh(row)
        return serialize_approval(row)

    exec_res = execute_simulated_action(row.action_name, row.parameters_json or {})
    row.status = "executed"
    row.decided_at = now
    row.verification_json = exec_res["verification"]
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="approval.executed",
        resource_type="action_approval",
        resource_id=row.id,
        details={"action_name": row.action_name, "verification": exec_res["verification"]},
        commit=True,
    )
    db.refresh(row)
    return serialize_approval(row)
