"""Milestone 6 tests: ticket lifecycle, idempotency, RBAC, tenant isolation, and SLA calculations."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.models.organization import Organization
from app.models.ticket import Ticket, TicketPriority, VerifiedResolution
from app.models.user import User, UserRole
from app.services.sla_service import add_business_minutes, compute_sla_status, record_sla_breach_events


def _seed_orgs_and_users(db: Session) -> dict[str, User]:
    org_a = Organization(name="Org Alpha", slug="org-alpha", is_active=True)
    org_b = Organization(name="Org Beta", slug="org-beta", is_active=True)
    db.add_all([org_a, org_b])
    db.flush()

    users = {
        "emp1": User(
            organization_id=org_a.id,
            full_name="Emp 1",
            email="emp1@m6.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
        "emp2": User(
            organization_id=org_a.id,
            full_name="Emp 2",
            email="emp2@m6.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
        "agent_a": User(
            organization_id=org_a.id,
            full_name="Agent A",
            email="agent@m6.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.SUPPORT_AGENT,
            is_active=True,
        ),
        "admin_a": User(
            organization_id=org_a.id,
            full_name="Admin A",
            email="admin@m6.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        ),
        "agent_b": User(
            organization_id=org_b.id,
            full_name="Agent B",
            email="agentb@m6.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.SUPPORT_AGENT,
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


def test_idempotent_draft_confirmation_and_rejection(client: TestClient, db_session: Session) -> None:
    _seed_orgs_and_users(db_session)
    emp1 = _login(client, "emp1@m6.com")

    # Confirm draft twice with same idempotency_key (simulating browser retry)
    payload = {
        "idempotency_key": "draft-confirm-0001",
        "decision": "confirmed",
        "title": "Corporate VPN Failure",
        "description": "ERR_VPN_401 persists after MFA reset.",
        "category": "Network & VPN",
        "priority": "P2",
    }
    r1 = client.post("/api/v1/tickets/confirm-draft", headers=emp1, json=payload)
    r2 = client.post("/api/v1/tickets/confirm-draft", headers=emp1, json=payload)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["ticket"]["id"] == r2.json()["ticket"]["id"]
    assert r1.json()["ticket"]["ticket_number"] == r2.json()["ticket"]["ticket_number"]
    assert db_session.query(Ticket).count() == 1

    # Rejection creates zero tickets
    rej = client.post(
        "/api/v1/tickets/confirm-draft",
        headers=emp1,
        json={
            "idempotency_key": "draft-reject-0002",
            "decision": "rejected",
            "title": "Minor Question",
            "description": "Resolved myself",
            "category": "General IT",
            "priority": "P4",
        },
    )
    assert rej.status_code == 200
    assert rej.json()["decision"] == "rejected"
    assert rej.json()["ticket"] is None
    assert db_session.query(Ticket).count() == 1


def test_ticket_lifecycle_rbac_and_tenant_isolation(client: TestClient, db_session: Session) -> None:
    _seed_orgs_and_users(db_session)
    emp1 = _login(client, "emp1@m6.com")
    emp2 = _login(client, "emp2@m6.com")
    agent_a = _login(client, "agent@m6.com")
    agent_b = _login(client, "agentb@m6.com")

    # Emp 1 creates ticket
    create_res = client.post(
        "/api/v1/tickets",
        headers=emp1,
        json={
            "title": "Laptop overheating",
            "description": "Fan runs at 100% and thermal throttling occurs.",
            "category": "Hardware",
            "priority": "P2",
        },
    )
    assert create_res.status_code == 201
    ticket_id = create_res.json()["id"]

    # Emp 2 cannot see Emp 1's ticket
    assert client.get(f"/api/v1/tickets/{ticket_id}", headers=emp2).status_code == 404
    # Org B agent cannot see Org A's ticket
    assert client.get(f"/api/v1/tickets/{ticket_id}", headers=agent_b).status_code == 404

    # Emp 1 cannot claim, resolve, or post internal note
    assert client.post(f"/api/v1/tickets/{ticket_id}/claim", headers=emp1).status_code == 403
    assert (
        client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=emp1,
            json={"status": "RESOLVED"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/comments",
            headers=emp1,
            json={"body": "Internal attempt", "visibility": "internal"},
        ).status_code
        == 403
    )

    # Support Agent claims ticket -> IN_PROGRESS
    claim_res = client.post(f"/api/v1/tickets/{ticket_id}/claim", headers=agent_a)
    assert claim_res.status_code == 200
    assert claim_res.json()["status"] == "IN_PROGRESS"

    # Support Agent posts internal note and public reply
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/comments",
            headers=agent_a,
            json={"body": "Internal: check thermal paste warranty", "visibility": "internal"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_id}/comments",
            headers=agent_a,
            json={"body": "We are inspecting your laptop diagnostics.", "visibility": "public"},
        ).status_code
        == 201
    )

    # Employee sees public reply only, NOT internal note
    emp_detail = client.get(f"/api/v1/tickets/{ticket_id}", headers=emp1).json()
    assert len(emp_detail["comments"]) == 1
    assert emp_detail["comments"][0]["visibility"] == "public"

    # Invalid transition OPEN -> CLOSED (from IN_PROGRESS -> CLOSED is invalid directly)
    bad_trans = client.patch(
        f"/api/v1/tickets/{ticket_id}",
        headers=agent_a,
        json={"status": "CLOSED"},
    )
    assert bad_trans.status_code == 400

    # Resolve ticket -> creates pending VerifiedResolution candidate
    res_out = client.post(
        f"/api/v1/tickets/{ticket_id}/resolve",
        headers=agent_a,
        json={"resolution_notes": "Replaced cooling fan assembly and updated BIOS."},
    )
    assert res_out.status_code == 200
    assert res_out.json()["status"] == "RESOLVED"
    assert db_session.query(VerifiedResolution).filter(VerifiedResolution.ticket_id == ticket_id).count() == 1

    # Reopen ticket -> IN_PROGRESS
    reopen_out = client.post(f"/api/v1/tickets/{ticket_id}/reopen", headers=emp1)
    assert reopen_out.status_code == 200
    assert reopen_out.json()["status"] == "IN_PROGRESS"


def test_sla_business_hours_weekend_and_breach_events(client: TestClient, db_session: Session) -> None:
    _seed_orgs_and_users(db_session)
    admin_a = _login(client, "admin@m6.com")
    emp1 = _login(client, "emp1@m6.com")

    # Friday 17:30 UTC + 60 business minutes (9-18 Mon-Fri) -> Monday 09:30 UTC
    friday_1730 = datetime(2026, 12, 4, 17, 30, tzinfo=timezone.utc)
    due = add_business_minutes(
        friday_1730,
        60,
        business_hours_only=True,
        business_start_hour=9,
        business_end_hour=18,
        timezone_name="UTC",
    )
    assert due == datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)

    # Admin updates P2 SLA policy; Employee cannot
    assert (
        client.put(
            "/api/v1/tickets/sla-policies/P2",
            headers=emp1,
            json={"first_response_minutes": 30, "resolution_minutes": 240},
        ).status_code
        == 403
    )
    upd = client.put(
        "/api/v1/tickets/sla-policies/P2",
        headers=admin_a,
        json={
            "first_response_minutes": 30,
            "resolution_minutes": 240,
            "business_hours_only": False,
            "business_start_hour": 9,
            "business_end_hour": 18,
            "timezone_name": "UTC",
            "enabled": True,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["first_response_minutes"] == 30

    # Breach detection records in-app escalation event
    t = client.post(
        "/api/v1/tickets",
        headers=emp1,
        json={"title": "Breach test", "description": "Testing SLA breach", "priority": "P2"},
    ).json()
    ticket_row = db_session.query(Ticket).filter(Ticket.id == t["id"]).one()
    future = datetime.now(timezone.utc) + timedelta(days=5)
    assert compute_sla_status(ticket_row, now=future) == "BREACHED"
    created_events = record_sla_breach_events(db_session, now=future)
    assert created_events == 1
