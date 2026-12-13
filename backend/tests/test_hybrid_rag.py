"""Milestone 4 tests: tokenizer, BM25, ChromaDB, ACL, RRF, CrossEncoder fallback, and API."""

from pathlib import Path
import sys
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.api.routes.knowledge import get_hybrid_retriever
from app.auth.security import hash_password
from app.core.config import get_settings
from app.main import app
from app.models.document import AccessScope
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.rag.bm25_index import BM25Hit, normalize_query, tokenize_text
from app.rag.embeddings import DeterministicHashEmbeddingProvider
from app.rag.fusion import rrf_fuse
from app.rag.index_adapter import ActiveVectorIndexAdapter
from app.rag.ingestion import archive_document, ingest_uploaded_document
from app.rag.reranker import CrossEncoderReranker
from app.rag.retriever import HybridRetriever
from app.rag.vectorstore import (
    ChromaVectorStore,
    VectorDimensionMismatchError,
    VectorHit,
    VectorRecord,
)


def _seed_users(db: Session) -> tuple[Organization, Organization, dict[str, User]]:
    org_a = Organization(name="Org Alpha", slug="org-alpha", is_active=True)
    org_b = Organization(name="Org Beta", slug="org-beta", is_active=True)
    db.add_all([org_a, org_b])
    db.flush()

    users = {
        "admin_a": User(
            organization_id=org_a.id,
            full_name="Admin A",
            email="admin@alpha-rag.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
        ),
        "support_a": User(
            organization_id=org_a.id,
            full_name="Support A",
            email="support@alpha-rag.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.SUPPORT_AGENT,
            is_active=True,
        ),
        "emp_a": User(
            organization_id=org_a.id,
            full_name="Employee A",
            email="emp@alpha-rag.com",
            password_hash=hash_password("StrongPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
        ),
    }
    db.add_all(users.values())
    db.commit()
    return org_a, org_b, users


def _login(client: TestClient, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    )
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_tokenizer_preserves_error_codes_and_ips() -> None:
    norm = normalize_query("  ERR_VPN_401   on   10.0.1.5  ")
    assert norm == "ERR_VPN_401 on 10.0.1.5"
    tokens = tokenize_text("ERR_VPN_401 10.0.1.5 v3.11.9")
    assert "err_vpn_401" in tokens
    assert "10.0.1.5" in tokens
    assert "v3.11.9" in tokens


def test_rrf_fusion_and_deduplication() -> None:
    bm25_hits = [
        BM25Hit("c1", "d1", "Doc 1", "md", 1, 1, "Sec", "text 1", 5.0, 1),
        BM25Hit("c2", "d1", "Doc 1", "md", 1, 1, "Sec", "text 2", 3.0, 2),
    ]
    dense_hits = [
        VectorHit("c2", "d1", "Doc 1", "md", 1, 1, "Sec", "text 2", 0.9, 1),
        VectorHit("c3", "d2", "Doc 2", "md", 1, 1, "Sec", "text 3", 0.8, 2),
    ]
    fused = rrf_fuse(bm25_hits=bm25_hits, dense_hits=dense_hits, k=60, top_n=10)
    assert len(fused) == 3
    # c2 appears in both lists, so it must rank #1 after RRF
    assert fused[0].chunk_id == "c2"
    assert fused[0].bm25_rank == 2
    assert fused[0].dense_rank == 1


def test_reranker_uses_fusion_order_while_the_model_loads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loading = Event()
    release = Event()

    class SlowCrossEncoder:
        def __init__(self, _name: str, *, device: str) -> None:
            loading.set()
            release.wait(timeout=2)

        def predict(self, pairs: list[tuple[str, str]]) -> list[float]:
            return [1.0] * len(pairs)

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(CrossEncoder=SlowCrossEncoder))
    candidates = rrf_fuse(
        bm25_hits=[BM25Hit("c1", "d1", "VPN Guide", "md", 1, 1, "VPN", "Fix VPN", 5.0, 1)],
        dense_hits=[],
    )
    reranker = CrossEncoderReranker(enabled=True)
    try:
        result = reranker.rerank(query="VPN", candidates=candidates)
        assert result.candidates == candidates
        assert not result.reranker_used
        assert loading.wait(timeout=2)
    finally:
        release.set()


def test_reranker_preserves_evidence_for_two_independent_issues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    candidates = rrf_fuse(
        bm25_hits=[
            BM25Hit("c1", "d1", "MFA policy", "md", 1, 1, "MFA", "Reset MFA", 5.0, 1),
            BM25Hit("c2", "d2", "VPN guide", "md", 1, 1, "VPN", "Reconnect VPN", 4.0, 2),
            BM25Hit("c3", "d3", "Lost device SOP", "md", 1, 1, "P1", "Report theft", 3.0, 3),
        ],
        dense_hits=[],
    )

    class Model:
        def predict(self, pairs: list[tuple[str, str]]) -> list[int]:
            scores = []
            for query, content in pairs:
                ranking = {"MFA": 10, "VPN": 8, "Lost": 1}
                if "and need" not in query and "lost" in query.lower():
                    ranking = {"Lost": 10, "MFA": 2, "VPN": 1}
                scores.append(ranking[content.split()[0]])
            return scores

    reranker = CrossEncoderReranker(enabled=True)
    monkeypatch.setattr(reranker, "_model", Model())
    result = reranker.rerank(query="Lost my corporate laptop and need to reset MFA", candidates=candidates, top_k=2)
    assert {candidate.document_title for candidate in result.candidates} == {"Lost device SOP", "MFA policy"}


def test_chroma_dimension_mismatch_does_not_delete_existing_index(tmp_path: Path) -> None:
    store = ChromaVectorStore(persist_dir=str(tmp_path / "chroma"), collection_name="test_dim")
    store.upsert(
        [
            VectorRecord(
                chunk_id="c1",
                document_id="d1",
                organization_id="org1",
                document_title="VPN",
                file_type="md",
                version=1,
                page_number=1,
                section_title="Intro",
                allowed_roles=["employee"],
                content="VPN troubleshooting",
                embedding=[0.1, 0.2, 0.3, 0.4],
            )
        ]
    )
    with pytest.raises(VectorDimensionMismatchError):
        store.upsert(
            [
                VectorRecord(
                    chunk_id="c2",
                    document_id="d2",
                    organization_id="org1",
                    document_title="WiFi",
                    file_type="md",
                    version=1,
                    page_number=1,
                    section_title="Intro",
                    allowed_roles=["employee"],
                    content="WiFi guide",
                    embedding=[0.1, 0.2],
                )
            ]
        )


def test_hybrid_retrieval_acl_rerank_fallback_and_api(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_storage_dir", str(tmp_path / "uploads"))  # type: ignore[attr-defined]

    org_a, _, users = _seed_users(db_session)
    embedder = DeterministicHashEmbeddingProvider(dim=128)
    store = ChromaVectorStore(persist_dir=str(tmp_path / "chroma"), collection_name="test_kb")
    adapter = ActiveVectorIndexAdapter(embedder=embedder, vector_store=store)
    reranker = CrossEncoderReranker(enabled=False)
    retriever = HybridRetriever(
        embedder=embedder,
        vector_store=store,
        reranker=reranker,
    )

    # Ingest public org guide + admin-only restricted guide
    doc_vpn, _, _ = ingest_uploaded_document(
        db=db_session,
        organization_id=org_a.id,
        uploaded_by=users["admin_a"].id,
        title="VPN Guide",
        filename="vpn.md",
        content_type="text/markdown",
        raw_bytes=b"# VPN\nFix ERR_VPN_401 by resetting your SSO token.",
        access_scope=AccessScope.ORGANIZATION,
        index_adapter=adapter,
    )
    assert doc_vpn.status.value == "indexed"

    ingest_uploaded_document(
        db=db_session,
        organization_id=org_a.id,
        uploaded_by=users["admin_a"].id,
        title="Admin Secret",
        filename="secret.txt",
        content_type="text/plain",
        raw_bytes=b"ERR_VPN_401 master admin signing secret key.",
        access_scope=AccessScope.ROLE_RESTRICTED,
        allowed_roles=["admin"],
        index_adapter=adapter,
    )

    app.dependency_overrides[get_hybrid_retriever] = lambda: retriever
    try:
        emp_headers = _login(client, "emp@alpha-rag.com")
        support_headers = _login(client, "support@alpha-rag.com")

        # Employee retrieves VPN Guide, NEVER Admin Secret, with reranker fallback flag
        res = client.post(
            "/api/v1/knowledge/retrieve",
            headers=emp_headers,
            json={"query": "ERR_VPN_401", "top_k": 5},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["reranker_used"] is False
        assert "disabled" in (data["rerank_fallback_reason"] or "").lower()
        titles = [c["document_title"] for c in data["chunks"]]
        assert "VPN Guide" in titles
        assert "Admin Secret" not in titles

        # Employee cannot access diagnostics endpoint
        assert (
            client.post(
                "/api/v1/knowledge/diagnostics",
                headers=emp_headers,
                json={"query": "ERR_VPN_401"},
            ).status_code
            == 403
        )

        # Support agent can access diagnostics endpoint
        diag = client.post(
            "/api/v1/knowledge/diagnostics",
            headers=support_headers,
            json={"query": "ERR_VPN_401"},
        )
        assert diag.status_code == 200
        assert len(diag.json()["bm25_candidates"]) >= 1
        assert len(diag.json()["dense_candidates"]) >= 1

        # Archive removes document from both BM25 and Chroma
        archive_document(db=db_session, doc=doc_vpn, index_adapter=adapter)
        after_arch = client.post(
            "/api/v1/knowledge/retrieve",
            headers=emp_headers,
            json={"query": "ERR_VPN_401", "top_k": 5},
        )
        assert after_arch.status_code == 200
        assert all(c["document_title"] != "VPN Guide" for c in after_arch.json()["chunks"])
    finally:
        app.dependency_overrides.pop(get_hybrid_retriever, None)
