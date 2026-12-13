"""Milestone 3 tests: document upload, validation, parsing, chunking, ACL, and lifecycle."""

from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.core.config import get_settings
from app.models.document import DocumentChunk
from app.models.organization import Organization
from app.models.user import User, UserRole


def _setup_users(db: Session) -> dict[str, User]:
    org_a = Organization(name="Org Alpha", slug="org-alpha", is_active=True)
    org_b = Organization(name="Org Beta", slug="org-beta", is_active=True)
    db.add_all([org_a, org_b])
    db.flush()

    users = {
        "admin_a": User(
            organization_id=org_a.id,
            full_name="Admin Alpha",
            email="admin@alpha-kb.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        ),
        "emp_a": User(
            organization_id=org_a.id,
            full_name="Employee Alpha",
            email="emp@alpha-kb.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
        "admin_b": User(
            organization_id=org_b.id,
            full_name="Admin Beta",
            email="admin@beta-kb.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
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


def _make_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_heading("VPN Setup", level=1)
    doc.add_paragraph("Connect to vpn-us-east.acme-demo.com using SSO and MFA.")
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_blank_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_database_upload_storage_survives_a_new_local_directory(
    client: TestClient, db_session: Session, tmp_path: Path, monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setitem(settings.__dict__, "upload_storage_backend", "database")
    monkeypatch.setattr(settings, "upload_storage_dir", str(tmp_path / "first"))
    monkeypatch.setattr(settings, "chroma_persist_dir", str(tmp_path / "chroma"))
    _setup_users(db_session)
    headers = _login(client, "admin@alpha-kb.com")
    original = b"# Demo printer guide\nCheck the work printer queue."
    upload = client.post(
        "/api/v1/knowledge/documents",
        headers=headers,
        data={"title": "Demo printer guide"},
        files={"file": ("demo-printer.md", original, "text/markdown")},
    )
    assert upload.status_code == 201
    document_id = upload.json()["document"]["id"]
    monkeypatch.setattr(settings, "upload_storage_dir", str(tmp_path / "second"))
    path = f"/api/v1/knowledge/documents/{document_id}"
    assert client.get(f"{path}/content", headers=headers).json()["content"] == original.decode()
    assert client.get(f"{path}/download", headers=headers).content == original
    assert client.post(f"{path}/reprocess", headers=headers).json()["document"]["version"] == 2


def test_upload_md_docx_dedup_reprocess_archive_and_acl(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_storage_dir", str(tmp_path / "uploads"))  # type: ignore[attr-defined]
    monkeypatch.setattr(settings, "chroma_persist_dir", str(tmp_path / "chroma"))  # type: ignore[attr-defined]

    _setup_users(db_session)
    admin_a_headers = _login(client, "admin@alpha-kb.com")
    emp_a_headers = _login(client, "emp@alpha-kb.com")
    admin_b_headers = _login(client, "admin@beta-kb.com")

    # Employee cannot upload
    forbidden_upload = client.post(
        "/api/v1/knowledge/documents",
        headers=emp_a_headers,
        data={"title": "Unauthorized"},
        files={"file": ("guide.txt", b"hello world", "text/plain")},
    )
    assert forbidden_upload.status_code == 403

    # Admin uploads Markdown guide
    md_bytes = b"# VPN Guide\nUse ERR_VPN_401 reset steps.\n\n## DNS\nRun ipconfig /flushdns."
    up_res = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_a_headers,
        data={"title": "VPN Guide", "access_scope": "organization"},
        files={"file": ("vpn.md", md_bytes, "text/markdown")},
    )
    assert up_res.status_code == 201
    payload = up_res.json()
    doc_id = payload["document"]["id"]
    assert payload["deduplicated"] is False
    assert payload["document"]["status"] == "indexed"
    assert payload["document"]["chunk_count"] >= 2

    # Check chunk metadata persisted
    chunks = db_session.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).all()
    assert len(chunks) >= 2
    assert any(c.section_title == "VPN Guide" for c in chunks)

    # Duplicate upload returns deduplicated=True without adding chunks
    dup_res = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_a_headers,
        data={"title": "VPN Guide Duplicate", "access_scope": "organization"},
        files={"file": ("vpn.md", md_bytes, "text/markdown")},
    )
    assert dup_res.status_code == 201
    assert dup_res.json()["deduplicated"] is True
    assert dup_res.json()["document"]["id"] == doc_id

    # Employee in Org A can search preview
    search_res = client.get(
        "/api/v1/knowledge/search-preview?q=ERR_VPN_401",
        headers=emp_a_headers,
    )
    assert search_res.status_code == 200
    assert search_res.json()["total"] == 1
    assert search_res.json()["items"][0]["document_title"] == "VPN Guide"

    # Admin in Org B cannot see Org A's document
    other_org = client.get(
        f"/api/v1/knowledge/documents/{doc_id}",
        headers=admin_b_headers,
    )
    assert other_org.status_code == 404

    # Reprocess increments version
    reproc = client.post(
        f"/api/v1/knowledge/documents/{doc_id}/reprocess",
        headers=admin_a_headers,
    )
    assert reproc.status_code == 200
    assert reproc.json()["document"]["version"] == 2

    # Admin uploads role_restricted doc (admin only)
    secret_res = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_a_headers,
        data={
            "title": "Admin Runbook",
            "access_scope": "role_restricted",
            "allowed_roles": '["admin"]',
        },
        files={"file": ("admin.txt", b"Secret admin rotation token procedure.", "text/plain")},
    )
    assert secret_res.status_code == 201
    secret_id = secret_res.json()["document"]["id"]

    # Employee cannot see admin-only doc in list, detail, or search-preview
    assert (
        client.get(
            f"/api/v1/knowledge/documents/{secret_id}",
            headers=emp_a_headers,
        ).status_code
        == 404
    )
    emp_secret_search = client.get(
        "/api/v1/knowledge/search-preview?q=rotation",
        headers=emp_a_headers,
    )
    assert emp_secret_search.json()["total"] == 0

    # DOCX upload works
    docx_res = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_a_headers,
        data={"title": "DOCX VPN", "access_scope": "organization"},
        files={
            "file": (
                "vpn.docx",
                _make_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_res.status_code == 201
    assert docx_res.json()["document"]["file_type"] == "docx"

    # Archive removes document from employee search-preview
    arch = client.delete(
        f"/api/v1/knowledge/documents/{doc_id}",
        headers=admin_a_headers,
    )
    assert arch.status_code == 200
    assert arch.json()["status"] == "archived"

    after_arch = client.get(
        "/api/v1/knowledge/search-preview?q=ERR_VPN_401",
        headers=emp_a_headers,
    )
    assert after_arch.json()["total"] == 0

    # Docs Editor: create, read content, update version, and download
    created_doc = client.post(
        "/api/v1/knowledge/documents/create-doc",
        headers=admin_a_headers,
        json={
            "title": "Docs Editor Guide",
            "content": "# Docs Editor Guide\nInitial troubleshooting steps.",
            "access_scope": "organization",
        },
    )
    assert created_doc.status_code == 201
    ed_id = created_doc.json()["document"]["id"]
    assert created_doc.json()["document"]["version"] == 1

    content_res = client.get(
        f"/api/v1/knowledge/documents/{ed_id}/content",
        headers=emp_a_headers,
    )
    assert content_res.status_code == 200
    assert content_res.json()["editable"] is True
    assert "Initial troubleshooting steps." in content_res.json()["content"]

    upd_res = client.put(
        f"/api/v1/knowledge/documents/{ed_id}/content",
        headers=admin_a_headers,
        json={
            "title": "Docs Editor Guide v2",
            "content": "# Docs Editor Guide v2\nUpdated troubleshooting steps.",
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["document"]["version"] == 2

    dl_res = client.get(
        f"/api/v1/knowledge/documents/{ed_id}/download",
        headers=emp_a_headers,
    )
    assert dl_res.status_code == 200
    assert b"Updated troubleshooting steps." in dl_res.content

    # Employee cannot edit in Docs Editor
    emp_edit = client.put(
        f"/api/v1/knowledge/documents/{ed_id}/content",
        headers=emp_a_headers,
        json={"title": "Hacked", "content": "Hacked"},
    )
    assert emp_edit.status_code == 403


def test_invalid_files_scanned_pdf_and_size_limit(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_storage_dir", str(tmp_path / "uploads"))  # type: ignore[attr-defined]
    monkeypatch.setattr(settings, "chroma_persist_dir", str(tmp_path / "chroma"))  # type: ignore[attr-defined]

    _setup_users(db_session)
    admin_headers = _login(client, "admin@alpha-kb.com")

    # Unsupported extension
    bad_ext = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_headers,
        data={"title": "Bad"},
        files={"file": ("payload.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Scanned/blank PDF with no extractable text -> stored as failed with clear OCR message
    blank_pdf = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_headers,
        data={"title": "Scanned PDF"},
        files={"file": ("scan.pdf", _make_blank_pdf_bytes(), "application/pdf")},
    )
    assert blank_pdf.status_code == 201
    assert blank_pdf.json()["document"]["status"] == "failed"
    assert "OCR" in blank_pdf.json()["document"]["error_message"]

    # Corrupt PDF -> failed
    corrupt_pdf = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_headers,
        data={"title": "Corrupt PDF"},
        files={"file": ("bad.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 201
    assert corrupt_pdf.json()["document"]["status"] == "failed"

    # Oversized file
    monkeypatch.setattr(settings, "max_upload_size_mb", 0)  # type: ignore[attr-defined]
    oversized = client.post(
        "/api/v1/knowledge/documents",
        headers=admin_headers,
        data={"title": "Too Large"},
        files={"file": ("big.txt", b"abc", "text/plain")},
    )
    assert oversized.status_code == 413
