"""Authentication routes: config, register, login, refresh, logout, and me."""

from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import get_current_user
from app.auth.rate_limit import enforce_auth_rate_limit
from app.auth.security import (
    create_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.core.config import get_settings
from app.database.session import get_db
from app.models.organization import Organization
from app.models.refresh_session import RefreshSession
from app.models.user import User, UserRole
from app.services.audit_service import record_audit_event
from app.schemas.auth import (
    AuthConfigOut,
    AuthTokenResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.refresh_TOKEN_expire_days * 86400 if hasattr(settings, "refresh_TOKEN_expire_days") else settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


def _issue_session_tokens(
    *,
    db: Session,
    response: Response,
    user: User,
) -> AuthTokenResponse:
    settings = get_settings()
    access_token, expires_in = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role.value,
    )
    raw_refresh = generate_opaque_token()
    csrf_token = generate_csrf_token()

    refresh_session = RefreshSession(
        user_id=user.id,
        organization_id=user.organization_id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh_session)
    db.commit()

    _set_auth_cookies(response, raw_refresh, csrf_token)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )


def _get_or_create_default_org(db: Session) -> Organization:
    settings = get_settings()
    slug = "enterprise-it-workspace"
    org = db.query(Organization).filter(Organization.slug == slug).first()
    if org is not None:
        return org
    org = Organization(name=settings.default_org_name, slug=slug, is_active=True)
    db.add(org)
    db.flush()
    return org


@router.get("/config", response_model=AuthConfigOut)
async def get_auth_config() -> AuthConfigOut:
    """Return public authentication configuration flags."""
    settings = get_settings()
    return AuthConfigOut(allow_employee_registration=settings.allow_employee_registration)


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register_employee(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Register a new employee account if self-registration is enabled."""
    settings = get_settings()
    if not settings.allow_employee_registration:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee self-registration is disabled by your administrator",
        )

    normalized_email = payload.email.strip().lower()
    existing = db.query(User.id).filter(User.email == normalized_email).first()
    if existing is not None:
        # Generic error to avoid leaking whether a specific email exists
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Registration could not be completed with the provided details.",
        )

    org = _get_or_create_default_org(db)
    user = User(
        organization_id=org.id,
        full_name=payload.full_name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.refresh(user)
    user.organization = org
    return _issue_session_tokens(db=db, response=response, user=user)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate user with email/password and issue access + refresh cookies."""
    normalized_email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else None
    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.email == normalized_email)
        .first()
    )

    if (
        user is None
        or not verify_password(payload.password, user.password_hash)
        or not user.is_active
        or not user.organization.is_active
    ):
        record_audit_event(
            db,
            organization_id=user.organization_id if user else None,
            actor_id=user.id if user else None,
            actor_email=normalized_email,
            action="auth.login_failed",
            resource_type="auth_session",
            outcome="failure",
            ip_address=client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    record_audit_event(
        db,
        organization_id=user.organization_id,
        actor_id=user.id,
        actor_email=user.email,
        action="auth.login_success",
        resource_type="auth_session",
        outcome="success",
        ip_address=client_ip,
        commit=False,
    )
    return _issue_session_tokens(db=db, response=response, user=user)


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_session(
    request: Request,
    response: Response,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Rotate HttpOnly refresh session and return a fresh short-lived access token."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)

    if not raw_refresh or not csrf_cookie or not x_csrf_token or csrf_cookie != x_csrf_token:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing refresh session",
        )

    token_digest = hash_token(raw_refresh)
    session_row = (
        db.query(RefreshSession)
        .filter(RefreshSession.token_hash == token_digest)
        .first()
    )

    now = datetime.now(timezone.utc)
    if session_row is None or session_row.revoked_at is not None:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session has been revoked",
        )

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        session_row.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired",
        )

    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.id == session_row.user_id)
        .first()
    )
    if user is None or not user.is_active or not user.organization.is_active:
        session_row.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or unavailable",
        )

    # Rotate: revoke the used refresh token before issuing the replacement
    session_row.revoked_at = now
    db.flush()
    return _issue_session_tokens(db=db, response=response, user=user)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke current refresh session and clear auth cookies."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)

    if raw_refresh:
        if not csrf_cookie or not x_csrf_token or csrf_cookie != x_csrf_token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed",
            )
        token_digest = hash_token(raw_refresh)
        session_row = (
            db.query(RefreshSession)
            .filter(
                RefreshSession.token_hash == token_digest,
                RefreshSession.revoked_at.is_(None),
            )
            .first()
        )
        if session_row is not None:
            session_row.revoked_at = datetime.now(timezone.utc)
            db.commit()

    _clear_auth_cookies(response)
    return MessageResponse(detail="Logged out successfully")


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Return the currently authenticated user's profile and organization."""
    user = (
        db.query(User)
        .options(joinedload(User.organization))
        .filter(User.id == current_user.id)
        .one()
    )
    return UserOut.model_validate(user)


class DevAccountHintOut(BaseModel):
    email: str
    full_name: str
    role: str


class DevRevealRequest(BaseModel):
    email: str
    pin: str


class DevRevealResponse(BaseModel):
    email: str
    password: str


_DEV_ACCOUNTS = [
    ("employee.qa@acme-demo.com", "QA Employee", "employee", "QaTestPass123!"),
    ("employee2.qa@acme-demo.com", "QA Employee Two", "employee", "QaTestPass123!"),
    ("support.qa@acme-demo.com", "QA Support Agent", "support_agent", "QaTestPass123!"),
    ("admin.qa@acme-demo.com", "QA Admin", "admin", "QaTestPass123!"),
]


@router.get("/dev-accounts", response_model=list[DevAccountHintOut])
async def list_dev_accounts(db: Session = Depends(get_db)) -> list[DevAccountHintOut]:
    """Return non-secret workspace account hints in local development mode only."""
    settings = get_settings()
    if settings.app_env.lower() == "production" or not settings.dev_quick_login_pin.strip():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available")
    emails = [a[0] for a in _DEV_ACCOUNTS]
    existing = {
        u.email: u
        for u in db.query(User).filter(User.email.in_(emails), User.is_active.is_(True)).all()
    }
    return [
        DevAccountHintOut(
            email=u.email,
            full_name=u.full_name,
            role=u.role.value,
        )
        for email, _, _, _ in _DEV_ACCOUNTS
        if (u := existing.get(email)) is not None
    ]


@router.post("/dev-accounts/reveal", response_model=DevRevealResponse)
async def reveal_dev_account_password(payload: DevRevealRequest) -> DevRevealResponse:
    """Reveal a local dev account password after validating the dev PIN."""
    settings = get_settings()
    if settings.app_env.lower() == "production" or not settings.dev_quick_login_pin.strip():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available")
    if not secrets.compare_digest(payload.pin.strip(), settings.dev_quick_login_pin.strip()):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Incorrect dev PIN")
    target = payload.email.strip().lower()
    matched = next((a for a in _DEV_ACCOUNTS if a[0].lower() == target), None)
    if matched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return DevRevealResponse(email=matched[0], password=matched[3])
