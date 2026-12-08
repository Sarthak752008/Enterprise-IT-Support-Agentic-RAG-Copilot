"""Admin user management and role-scoped overview endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import require_any_role, require_role
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import UserOut
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["users"])


class UserUpdateRequest(BaseModel):
    """Admin-only payload to update a user's role or active status within the same org."""

    role: UserRole | None = None
    is_active: bool | None = None


class PaginatedUsersResponse(BaseModel):
    """Paginated organization-scoped user list."""

    items: list[UserOut]
    total: int
    limit: int
    offset: int


class RolePortalSummary(BaseModel):
    """Honest role-scoped summary for M2 dashboard shells."""

    role: UserRole
    organization_id: str
    organization_name: str
    active_users_in_org: int | None = None


@router.get("/users", response_model=PaginatedUsersResponse)
async def list_organization_users(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> PaginatedUsersResponse:
    """List users within the admin's organization."""
    base_query = db.query(User).filter(User.organization_id == current_user.organization_id)
    total = base_query.count()
    rows = (
        base_query.options(joinedload(User.organization))
        .order_by(User.created_at.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return PaginatedUsersResponse(
        items=[UserOut.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_organization_user(
    user_id: str,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> UserOut:
    """Update role or active status of a user within the admin's organization."""
    target = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(
            User.id == user_id,
            User.organization_id == current_user.organization_id,
        )
        .first()
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if target.id == current_user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account",
        )

    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active

    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="user.updated",
        resource_type="user",
        resource_id=target.id,
        details={"role": target.role.value, "is_active": target.is_active},
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)


@router.get("/portal/employee-summary", response_model=RolePortalSummary)
async def employee_summary(
    current_user: User = Depends(
        require_any_role(UserRole.EMPLOYEE, UserRole.SUPPORT_AGENT, UserRole.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> RolePortalSummary:
    """Tenant-scoped summary endpoint accessible to all authenticated roles."""
    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.id == current_user.id)
        .one()
    )
    return RolePortalSummary(
        role=user.role,
        organization_id=user.organization_id,
        organization_name=user.organization.name,
    )


@router.get("/portal/support-summary", response_model=RolePortalSummary)
async def support_summary(
    current_user: User = Depends(require_any_role(UserRole.SUPPORT_AGENT, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RolePortalSummary:
    """Tenant-scoped summary endpoint restricted to support agents and admins."""
    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.id == current_user.id)
        .one()
    )
    return RolePortalSummary(
        role=user.role,
        organization_id=user.organization_id,
        organization_name=user.organization.name,
    )


@router.get("/portal/admin-summary", response_model=RolePortalSummary)
async def admin_summary(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> RolePortalSummary:
    """Tenant-scoped summary endpoint restricted to admins."""
    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.id == current_user.id)
        .one()
    )
    active_count = (
        db.query(User)
        .filter(User.organization_id == current_user.organization_id, User.is_active.is_(True))
        .count()
    )
    return RolePortalSummary(
        role=user.role,
        organization_id=user.organization_id,
        organization_name=user.organization.name,
        active_users_in_org=active_count,
    )
