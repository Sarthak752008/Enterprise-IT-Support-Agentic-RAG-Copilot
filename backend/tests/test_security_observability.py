"""Security, audit logging, observability RBAC, and path traversal tests for M7."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.models.audit import AuditLog
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.services.storage import LocalFileStorage


def _seed_users(db: Session) -> dict[str, User]:
    org = Organization(name="Org M7", slug="org-m7", is_active=True)
    db.add(org)
    db.flush()
    users = {
        "admin": User(
            organization_id=org.id,
            full_name="Admin M7",
            email="admin@m7.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        ),
        "support": User(
            organization_id=org.id,
            full_name="Support M7",
            email="support@m7.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.SUPPORT_AGENT,
            is_active=True,
        ),
        "emp": User(
            organization_id=org.id,
            full_name="Employee M7",
            email="emp@m7.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
    }
    db.add_all(users.values())
    db.commit()
    return users


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_security_headers_and_correlation_id(client: TestClient) -> None:
    res = client.get("/api/v1/health", headers={"X-Request-ID": "trace-m7-001"})
    assert res.status_code == 200
    assert res.headers.get("X-Request-ID") == "trace-m7-001"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_audit_logging_and_observability_rbac(client: TestClient, db_session: Session) -> None:
    users = _seed_users(db_session)

    # Failed login generates audit event
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "emp@m7.com", "password": "wrong"},
    )
    assert bad.status_code == 401
    assert (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "auth.login_failed")
        .count()
        == 1
    )

    emp_headers = _login(client, "emp@m7.com")
    support_headers = _login(client, "support@m7.com")
    admin_headers = _login(client, "admin@m7.com")

    # Employee forbidden from observability metrics and audit logs
    assert client.get("/api/v1/observability/metrics", headers=emp_headers).status_code == 403
    assert client.get("/api/v1/observability/audit-logs", headers=emp_headers).status_code == 403

    # Support agent allowed on metrics, forbidden on audit logs
    assert client.get("/api/v1/observability/metrics", headers=support_headers).status_code == 200
    assert client.get("/api/v1/observability/audit-logs", headers=support_headers).status_code == 403

    # Admin role change generates user.updated audit log
    patch_res = client.patch(
        f"/api/v1/users/{users['emp'].id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert patch_res.status_code == 200

    audit_res = client.get("/api/v1/observability/audit-logs", headers=admin_headers)
    assert audit_res.status_code == 200
    actions = {item["action"] for item in audit_res.json()["items"]}
    assert "auth.login_failed" in actions
    assert "auth.login_success" in actions
    assert "user.updated" in actions


def test_storage_prevents_path_traversal(tmp_path: Path) -> None:
    storage = LocalFileStorage(root_dir=str(tmp_path / "uploads"))
    with pytest.raises(ValueError):
        storage.read("../../etc/passwd")
