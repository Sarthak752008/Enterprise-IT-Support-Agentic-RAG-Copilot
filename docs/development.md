# Development Plan & Milestone Roadmap

Development follows an incremental, test-verified 8-milestone plan. Each milestone must run, pass its tests, and be verified before starting the next.

## Milestones

| Milestone | Scope | Key Deliverables | Status |
| :--- | :--- | :--- | :--- |
| **M1** | Project Foundation | Modular repo structure, `docs/`, FastAPI health & config, Next.js shells, smoke tests | **Completed** |
| **M2** | Authentication & UI | SQLAlchemy 2 + Alembic, JWT + HttpOnly refresh cookie + CSRF, Argon2id hashing, RBAC (`employee`, `support_agent`, `admin`), CLI seeds, enterprise UI component library & 3 role portals | **Completed** |
| **M3** | Knowledge Base | PDF/DOCX/TXT/MD upload, validation, section-aware + recursive chunking, checksum deduplication, storage abstraction, ACL-filtered search preview, Admin KB & Employee/Support search UI | **Completed** |
| **M4** | Hybrid RAG | SentenceTransformer embeddings, ChromaDB/Pinecone adapters, BM25 + Dense + RRF + CrossEncoder reranking, ACL pre-filtering, 60-query evaluation suite & diagnostics UI | **Completed** |
| **M5** | Agentic Workflow | LangGraph 13-node stateful graph, Router, KB/Web Evidence Graders, Query Rewriter (max 2 retries), sanitized Tavily fallback, Faithfulness Verifier, SSE streaming, conversations & feedback UI | **Completed** |
| **M6** | ITSM Integration | Ticket state machine, idempotent draft confirmation, P1–P4 business-hour SLA engine, breach CLI, Support/Employee/Admin ticket consoles & SLA Policy Editor | **Completed** |
| **M7** | Evaluation & Security | Audit logs, security headers, correlation IDs, RBAC observability metrics & Admin Analytics/Audit UI, 100-query evaluation suite & security tests | **Completed** |
| **M8** | Deployment | Production Dockerfiles, Compose + PostgreSQL, Render/Vercel proxy config, GitHub Actions CI, `/ready` probe, final docs & release report | **Completed** |

## Milestone 2 Authentication & Cookie Design
- **Access Token**: Short-lived JWT (default 15 minutes) held **in-memory only** in the browser (`never` in `localStorage`).
- **Refresh Token**: Opaque 48-byte token stored hashed (SHA-256) in `refresh_sessions` and delivered as an `HttpOnly` cookie (`copilot_refresh_token`, scoped to `/api/v1/auth`). Rotated on every `/refresh` and revoked on `/logout`.
- **CSRF Protection**: Double-submit `copilot_csrf_token` cookie paired with `X-CSRF-Token` header on `/api/v1/auth/refresh` and `/api/v1/auth/logout`.
- **Cookie Flags**:
  - Local development (`http://localhost:3000` → `http://localhost:8000`): `COOKIE_SECURE=false`, `COOKIE_SAMESITE=lax`.
  - Production (HTTPS): `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax` (same-site proxy) or `none` (cross-origin with strict CORS).

## Local Development Commands

### 1. Database Migrations & Seeding (`backend/`)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head

# Bootstrap admin from ADMIN_EMAIL and ADMIN_PASSWORD env vars:
.\.venv\Scripts\python.exe -m app.cli seed-admin

# Optional: create clearly labelled DEMO users (prints one-time passwords to terminal):
.\.venv\Scripts\python.exe -m app.cli seed-demo
```

### 2. Run Backend & Tests (`backend/`)
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Run Frontend & Checks (`frontend/`)
```powershell
cd frontend
npm run typecheck
npm run build
npm run dev
```
