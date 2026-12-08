"""Pydantic schemas for authentication, user profiles, and RBAC responses."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class OrganizationOut(BaseModel):
    """Public organization summary."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str


class UserOut(BaseModel):
    """Authenticated user representation (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    full_name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
    organization: OrganizationOut


class AuthConfigOut(BaseModel):
    """Public auth configuration exposed to the login UI."""

    allow_employee_registration: bool


class RegisterRequest(BaseModel):
    """Employee self-registration payload."""

    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Email and password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthTokenResponse(BaseModel):
    """Short-lived access token response; refresh token is stored in HttpOnly cookie."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class MessageResponse(BaseModel):
    """Generic status message response."""

    detail: str
