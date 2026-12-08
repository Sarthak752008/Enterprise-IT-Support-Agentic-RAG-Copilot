"""Milestone 2 tests: authentication, password hashing, refresh rotation, RBAC, and tenant scoping."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.security import hash_password, verify_password
from app.core.config import get_settings
from app.models.organization import Organization
from app.models.user import User, UserRole


def _seed_org_and_users(db: Session) -> tuple[Organization, Organization, dict[str, User]]:
    org_a = Organization(name="Org Alpha", slug="org-alpha", is_active=True)
    org_b = Organization(name="Org Beta", slug="org-beta", is_active=True)
    db.add_all([org_a, org_b])
    db.flush()

    users = {
        "emp_a": User(
            organization_id=org_a.id,
            full_name="Alice Employee",
            email="alice@alpha-demo.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
        "agent_a": User(
            organization_id=org_a.id,
            full_name="Sam Support",
            email="sam@alpha-demo.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.SUPPORT_AGENT,
            is_active=True,
        ),
        "admin_a": User(
            organization_id=org_a.id,
            full_name="Ada Admin",
            email="ada@alpha-demo.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        ),
        "inactive_a": User(
            organization_id=org_a.id,
            full_name="Inactive User",
            email="inactive@alpha-demo.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=False,
        ),
        "emp_b": User(
            organization_id=org_b.id,
            full_name="Bob Beta",
            email="bob@beta-demo.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
    }
    db.add_all(users.values())
    db.commit()
    return org_a, org_b, users


def test_password_hashing_uses_argon2() -> None:
    hashed = hash_password("MySecretPass99!")
    assert hashed != "MySecretPass99!"
    assert hashed.startswith("$argon2")
    assert verify_password("MySecretPass99!", hashed)
    assert not verify_password("WrongPass!", hashed)


def test_employee_registration_and_duplicate_handling(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "New Employee",
            "email": "new.emp@acme-demo.com",
            "password": "Password123!",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["user"]["role"] == "employee"
    assert "access_token" in data

    # Duplicate email returns generic error without leaking existence
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "New Employee",
            "email": "new.emp@acme-demo.com",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 400
    assert "exists" not in dup.json()["detail"].lower()


def test_registration_disabled_by_config(client: TestClient, monkeypatch: object) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "allow_employee_registration", False)  # type: ignore[attr-defined]
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Blocked User",
            "email": "blocked@acme-demo.com",
            "password": "Password123!",
        },
    )
    assert res.status_code == 403


def test_login_refresh_and_logout_revocation(client: TestClient, db_session: Session) -> None:
    _seed_org_and_users(db_session)

    # Wrong password returns generic 401
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha-demo.com", "password": "wrong"},
    )
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid email or password"

    # Inactive user rejected with same generic 401
    inactive = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@alpha-demo.com", "password": "StrongPass123!"},
    )
    assert inactive.status_code == 401

    # Valid login sets cookies and returns access token
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha-demo.com", "password": "StrongPass123!"},
    )
    assert ok.status_code == 200
    token = ok.json()["access_token"]
    csrf_cookie = client.cookies.get("copilot_csrf_token")
    assert csrf_cookie

    # /me succeeds with Bearer token
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@alpha-demo.com"

    # /refresh fails without CSRF header
    no_csrf = client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 401

    # Re-login to get fresh cookies after failed refresh cleared them
    ok2 = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha-demo.com", "password": "StrongPass123!"},
    )
    assert ok2.status_code == 200
    csrf2 = client.cookies.get("copilot_csrf_token")
    assert csrf2

    # Valid refresh rotates token
    refreshed = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf2})
    assert refreshed.status_code == 200
    new_csrf = client.cookies.get("copilot_csrf_token")
    assert new_csrf

    # Logout revokes session
    out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert out.status_code == 200

    # Refresh after logout fails
    after_logout = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert after_logout.status_code == 401


def test_rbac_and_tenant_scoping(client: TestClient, db_session: Session) -> None:
    _, _, users = _seed_org_and_users(db_session)

    def _login(email: str) -> str:
        res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPass123!"},
        )
        assert res.status_code == 200
        return str(res.json()["access_token"])

    emp_token = _login("alice@alpha-demo.com")
    agent_token = _login("sam@alpha-demo.com")
    admin_token = _login("ada@alpha-demo.com")

    # Unauthenticated rejected
    assert client.get("/api/v1/portal/employee-summary").status_code == 401

    # Employee allowed on employee-summary, forbidden on support & admin
    assert (
        client.get(
            "/api/v1/portal/employee-summary",
            headers={"Authorization": f"Bearer {emp_token}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/portal/support-summary",
            headers={"Authorization": f"Bearer {emp_token}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {emp_token}"},
        ).status_code
        == 403
    )

    # Support agent allowed on support-summary, forbidden on admin
    assert (
        client.get(
            "/api/v1/portal/support-summary",
            headers={"Authorization": f"Bearer {agent_token}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/portal/admin-summary",
            headers={"Authorization": f"Bearer {agent_token}"},
        ).status_code
        == 403
    )

    # Admin sees only Org Alpha users (not Org Beta's Bob)
    users_res = client.get(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert users_res.status_code == 200
    emails = {item["email"] for item in users_res.json()["items"]}
    assert "alice@alpha-demo.com" in emails
    assert "bob@beta-demo.com" not in emails

    # Admin in Org Alpha cannot modify Org Beta user
    cross_tenant = client.patch(
        f"/api/v1/users/{users['emp_b'].id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert cross_tenant.status_code == 404


def test_login_rate_limiting(client: TestClient, db_session: Session) -> None:
    _seed_org_and_users(db_session)
    settings = get_settings()
    for _ in range(settings.auth_rate_limit_max_attempts):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@alpha-demo.com", "password": "wrong"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha-demo.com", "password": "wrong"},
    )
    assert blocked.status_code == 429
