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

## Persistent Multi-Turn Conversations (Checkpointer & `thread_id`)

- **Checkpointer Backend**: `SQLAlchemyCheckpointSaver` (`backend/app/agents/checkpointer.py`) persists LangGraph checkpoints and pending writes in `langgraph_checkpoints` and `langgraph_checkpoint_writes` (migration `0010_m8_langgraph_checkpoints`) using the application's existing SQLAlchemy `Engine` (SQLite locally, PostgreSQL in Docker/Render). It is initialized during FastAPI `_lifespan` (`app.state.checkpointer`) and injected into `build_copilot_graph()`.
- **Server-Derived `thread_id`**: `_derive_thread_id(user, conv)` computes `"{organization_id}:{user_id}:{conversation_id}"` after `_get_owned_conversation` ownership verification. Deleting one or all conversations invokes `checkpointer.delete_thread(thread_id)`.
- **Per-Turn State Reset**: `validate_and_load_context` resets per-turn fields (`error_code`, `intent`, `retrieved_chunks`, `citations`, `ticket_draft`, `workflow_trace`, etc.) before loading bounded, secret-redacted `conversation_history` (up to 6 turns) so stale errors or drafts never leak across turns.

### Same-Conversation Request / Response Example
Turn 1 (`POST /api/v1/chat/conversations/{conversation_id}/messages`):
```json
{ "message": "My AcmeVPN fails with ERR_VPN_401.", "model_preference": "auto" }
```
Turn 2 (same `conversation_id`, same server-derived `thread_id`):
```json
{ "message": "For that same error, how long must I wait before retrying MFA?", "model_preference": "auto" }
```
Response (`ChatMessageOut`, with `workflow_trace: null` for `employee` role):
```json
{
  "id": "msg-...",
  "conversation_id": "...",
  "role": "assistant",
  "content": "Wait 60 seconds before retrying your MFA push...",
  "source_used": "private_kb",
  "verification_status": "verified",
  "citations": [{ "source_type": "private_kb", "title": "VPN Troubleshooting Guide", "page_number": 1 }]
}
```

### Expected SSE Events & UI Handling
1. **KB Success (`event: progress` → `event: complete`)**:
   - SSE emits `validating` → `routing` → `searching_kb` → `grading_kb` → `generating` → `verifying` → `complete`.
   - **UI**: Shows blue `Private Knowledge Base` source chip, `Verified` badge, expandable source citations, and `View Trace` (redacted for employees).
2. **Web or Weak-Evidence Fallback (`event: progress` → `event: complete`)**:
   - Eligible public query emits `searching_web` → `grading_web` → `complete` (`source_used: "public_web"` with web links). Weak/missing internal KB emits `fallback` → `complete` (`source_used: "insufficient_evidence"` or `"degraded"` with `ticket_draft`).
   - **UI**: Distinguishes completed fallback from a failed request using an amber `Needs IT Ticket` / `Degraded Mode` badge and renders the editable ticket draft card without showing an error alert.
3. **Unexpected Failure (`event: error`)**:
   - Backend rolls back and emits sanitized `event: error` with `{"detail": "Unable to complete the support response right now. Please retry."}` (no raw exceptions or secrets).
   - **UI**: Reconciles (removes) the unsaved optimistic user message, restores the typed prompt in the composer, and displays a red `Request failed` alert with a **Retry** button.
