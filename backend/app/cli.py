"""CLI management commands for safe admin bootstrap and demo user seeding."""

import argparse
import secrets
import sys

from app.auth.security import hash_password
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models.document import AccessScope
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.rag.ingestion import ingest_uploaded_document


def _ensure_org(name: str, slug: str) -> Organization:
    with SessionLocal() as db:
        org = db.query(Organization).filter(Organization.slug == slug).first()
        if org is not None:
            return org
        org = Organization(name=name, slug=slug, is_active=True)
        db.add(org)
        db.commit()
        db.refresh(org)
        return org


def seed_admin() -> int:
    """Bootstrap an administrator account using ADMIN_EMAIL and ADMIN_PASSWORD env vars."""
    settings = get_settings()
    email = settings.admin_email.strip().lower()
    password = settings.admin_password
    if not email or not password:
        print(
            "Error: ADMIN_EMAIL and ADMIN_PASSWORD environment variables must be set.",
            file=sys.stderr,
        )
        return 1

    org = _ensure_org(settings.default_org_name, "enterprise-it-workspace")
    with SessionLocal() as db:
        existing = db.query(User).filter(User.email == email).first()
        if existing is not None:
            print(f"Admin user already exists: {email} (role={existing.role.value})")
            return 0
        admin_user = User(
            organization_id=org.id,
            full_name=settings.admin_name,
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(admin_user)
        db.commit()
        print(f"Created admin user: {email} in organization '{org.name}'")
    return 0


def seed_demo() -> int:
    """Create sample users with one-time generated passwords."""
    settings = get_settings()
    org = _ensure_org(settings.default_org_name, "enterprise-it-workspace")

    demo_specs = [
        ("Alex Morgan (Employee)", "employee.demo@acme-demo.com", UserRole.EMPLOYEE),
        ("Jordan Lee (Support)", "support.demo@acme-demo.com", UserRole.SUPPORT_AGENT),
        ("Taylor Chen (Admin)", "admin.demo@acme-demo.com", UserRole.ADMIN),
    ]

    with SessionLocal() as db:
        print("=== SAMPLE USER CREDENTIALS (one-time terminal output) ===")
        for full_name, email, role in demo_specs:
            existing = db.query(User).filter(User.email == email).first()
            if existing is not None:
                print(f"[SKIP] {email} ({role.value}) already exists.")
                continue
            one_time_password = secrets.token_urlsafe(12)
            user = User(
                organization_id=org.id,
                full_name=full_name,
                email=email,
                password_hash=hash_password(one_time_password),
                role=role,
                is_active=True,
            )
            db.add(user)
            db.commit()
            print(f"[CREATED] role={role.value} | email={email} | password={one_time_password}")
    return 0


def seed_demo_docs() -> int:
    """Seed standard enterprise IT guides into the default organization."""
    settings = get_settings()
    org = _ensure_org(settings.default_org_name, "enterprise-it-workspace")
    with SessionLocal() as db:
        uploader = (
            db.query(User)
            .filter(User.organization_id == org.id, User.role == UserRole.ADMIN)
            .first()
        )
        if uploader is None:
            print("Error: Run 'seed-admin' or 'seed-demo' first so an admin uploader exists.", file=sys.stderr)
            return 1

        demo_guides = [
            (
                "Corporate VPN Troubleshooting Guide",
                "vpn_troubleshooting_guide.md",
                """# Corporate VPN Troubleshooting Guide

## Connecting to AcmeVPN
1. Open the AcmeVPN client and select the nearest regional gateway (`vpn-us-east.corp.internal` or `vpn-eu-west.corp.internal`).
2. Sign in with your SSO email and approve the MFA push notification.

## Common Error Codes
- **ERR_VPN_401**: Expired SSO session or MFA timeout. Sign out of AcmeVPN, clear cached tokens, and retry MFA within 60 seconds.
- **ERR_VPN_DNS_503**: Split-tunnel DNS conflict. Disconnect from guest Wi-Fi, flush local DNS cache (`ipconfig /flushdns` on Windows), and reconnect.
- **ERR_VPN_TIMEOUT**: Corporate firewall or ISP UDP/443 block. Switch AcmeVPN protocol from UDP to TCP-443 in Preferences -> Connection.
""",
            ),
            (
                "Office Wi-Fi & Network Access Guide",
                "office_wifi_guide.md",
                """# Office Wi-Fi & Network Access Guide

## Corporate SSIDs
- **Acme-Corp**: Primary encrypted employee network (802.1X EAP-TLS). Automatically configured on managed laptops.
- **Acme-Guest**: Isolated internet-only network for visitors. Do not use Acme-Guest for internal ERP or Git access.

## Troubleshooting Slow or Dropping Wi-Fi
1. Forget `Acme-Guest` if your laptop auto-joins it instead of `Acme-Corp`.
2. Verify 5 GHz band is enabled in adapter settings.
3. If `ERR_NET_CERT_02` appears, renew your device certificate via Company Portal -> Sync.
""",
            ),
            (
                "Password & MFA Security Policy",
                "password_mfa_policy.md",
                """# Password & MFA Security Policy

## Password Requirements
- Minimum 14 characters, unique per service, stored in the approved password manager.
- Never reuse corporate passwords on personal accounts.

## Multi-Factor Authentication (MFA) Rules
- MFA is mandatory for SSO, VPN, email, and admin consoles.
- **Strict Rule**: Never share your MFA one-time code or approve an unexpected MFA push prompt—even if someone claiming to be IT Support asks for it. IT Support will never ask for your password or MFA code.
- Lost or replaced phone: Submit a verified MFA Reset request through the IT Support Portal after identity verification with your manager.
""",
            ),
            (
                "Microsoft 365 Work Account Recovery Guide",
                "microsoft365_work_account_recovery.md",
                """# Microsoft 365 Work Account Recovery

## Forgotten password for work or school access
The Microsoft work or school account is used to sign in to Microsoft Teams (including MS Teams), Outlook, and other Microsoft 365 apps.
1. Open https://passwordreset.microsoftonline.com/ and enter your work or school email address.
2. Verify your identity using a recovery method already registered with your organization.
3. Set a new password and sign back in to your app.

If self-service is disabled or verification fails, use the contact option on the recovery screen or ask your organization's IT help desk.
Keep your password and verification codes in the official recovery flow.
Microsoft guidance: https://support.microsoft.com/en-us/accounts-billing/work-school/work-school-password-tips
""",
            ),
            (
                "Approved Software Installation Manual",
                "software_install_manual.md",
                """# Approved Software Installation Manual

## Self-Service Software Catalog
Approved developer and productivity tools (VS Code, Docker Desktop, Slack, Zoom, Python 3.11) must be installed from the internal **Acme Software Center** without admin escalation.

## Requesting Unlisted Software
1. Check if an approved alternative already exists in the Software Center.
2. If not, submit an IT ticket with business justification, vendor URL, and license cost for security review.
3. Unsigned installers from unverified websites are blocked by endpoint protection (`ERR_APP_BLOCKED_900`).
""",
            ),
            (
                "Laptop Performance & Hardware Troubleshooting",
                "laptop_performance_guide.md",
                """# Laptop Performance & Hardware Troubleshooting

## High CPU or Slow Laptop Checks
1. Open Task Manager / Activity Monitor and check whether browser tabs, Docker containers, or antivirus scans are consuming >80% CPU/RAM.
2. Ensure at least 15% free SSD disk space is available; low disk space severely degrades OS virtual memory.
3. Reboot the laptop if uptime exceeds 7 days to apply pending OS and firmware patches.
4. If thermal throttling or battery swelling is suspected, stop charging and open a P2 hardware ticket immediately.
""",
            ),
            (
                "Corporate Email & Calendar Troubleshooting",
                "email_calendar_guide.md",
                """# Corporate Email & Calendar Troubleshooting

## Sync & Authentication Issues
- If Outlook or webmail shows `ERR_MAIL_AUTH_440`, sign out of all Microsoft 365 sessions, restart the client, and re-authenticate with MFA.
- Mailbox quota warnings at 90% require archiving attachments older than 2 years.
- Shared mailbox access requires manager approval via an IT Access Request ticket.
""",
            ),
            (
                "Lost or Stolen Device Incident SOP",
                "lost_device_incident_sop.md",
                """# Lost or Stolen Device Incident SOP

## Immediate Employee Actions (Within 30 Minutes)
1. Contact the IT Security Desk immediately via phone or a colleague's portal session to raise a **P1 Security Incident**.
2. Do not attempt to bypass device lock or wait until the next business day.
3. IT Support will revoke active SSO/VPN sessions and initiate an authorized remote-lock/wipe approval workflow.
""",
            ),
        ]

        for title, filename, content in demo_guides:
            doc, _, dedup = ingest_uploaded_document(
                db=db,
                organization_id=org.id,
                uploaded_by=uploader.id,
                title=title,
                filename=filename,
                content_type="text/markdown",
                raw_bytes=content.encode("utf-8"),
                access_scope=AccessScope.ORGANIZATION,
            )
            tag = "SKIP" if dedup else "CREATED"
            print(f"[{tag}] {doc.title} (chunks={doc.chunk_count}, status={doc.status.value})")
    return 0


def reindex_kb() -> int:
    """Index all active documents (awaiting_indexing or indexed) into the configured VectorStore."""
    from datetime import datetime, timezone
    from app.models.document import Document, DocumentChunk, DocumentStatus
    from app.rag.index_adapter import ActiveVectorIndexAdapter

    adapter = ActiveVectorIndexAdapter()
    with SessionLocal() as db:
        docs = (
            db.query(Document)
            .filter(Document.status.in_([DocumentStatus.AWAITING_INDEXING, DocumentStatus.INDEXED]))
            .all()
        )
        for doc in docs:
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == doc.id)
                .order_by(DocumentChunk.chunk_index.asc())
                .all()
            )
            res = adapter.index_chunks(document_id=doc.id, chunks=chunks, document=doc)
            doc.status = res.status
            if res.status == DocumentStatus.INDEXED:
                doc.indexed_at = datetime.now(timezone.utc)
            db.commit()
            print(f"[{doc.status.value}] {doc.title} -> {res.detail}")
    return 0


def check_sla_breaches() -> int:
    """Record in-app escalation events for active tickets past SLA escalation/due time."""
    from app.services.sla_service import record_sla_breach_events

    with SessionLocal() as db:
        count = record_sla_breach_events(db)
        print(f"Recorded {count} SLA escalation event(s).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Enterprise IT Copilot CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("seed-admin", help="Bootstrap admin from ADMIN_EMAIL/ADMIN_PASSWORD")
    subparsers.add_parser("seed-demo", help="Create DEMO users with one-time passwords")
    subparsers.add_parser("seed-demo-docs", help="Seed fictional DEMO IT guides into KB")
    subparsers.add_parser("reindex-kb", help="Index active DB chunks into VectorStore")
    subparsers.add_parser("check-sla-breaches", help="Check and record SLA escalation events")

    args = parser.parse_args()
    if args.command == "seed-admin":
        return seed_admin()
    if args.command == "seed-demo":
        return seed_demo()
    if args.command == "seed-demo-docs":
        return seed_demo_docs()
    if args.command == "reindex-kb":
        return reindex_kb()
    if args.command == "check-sla-breaches":
        return check_sla_breaches()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
