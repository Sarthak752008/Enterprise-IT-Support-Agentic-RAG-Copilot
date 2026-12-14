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

- `SQLAlchemyCheckpointSaver` shares the application's SQLAlchemy engine on SQLite and PostgreSQL. Migration `0010_m8_langgraph_checkpoints` creates its tables. `CopilotTurnSaver` keeps intermediate snapshots in memory and commits the completed turn's bounded, redacted history in the same transaction as the transcript. An interrupted turn can be retried from the last completed turn.
- The API derives `thread_id` as `{organization_id}:{user_id}:{conversation_id}` after checking conversation ownership. Conversation deletion clears checkpoints in the same transaction. Older conversations and conversations that start with a cached response seed their history from the saved transcript. Credential guard messages are excluded from follow-up context.
- `validate_and_load_context()` resets routing, evidence, citations, trace, and other per-turn fields. The history includes up to six user and assistant pairs. The database stores that history separately from the message payload. Raw evidence and intermediate answers stay in memory.

### Same-Conversation Request / Response Example
Send the first turn to `POST /api/v1/chat/conversations/{conversation_id}/messages`.
```json
{ "message": "My AcmeVPN fails with ERR_VPN_401.", "turn_id": "ceb53123-1ffc-4e46-b8ae-72582bb3da23" }
```
Send the follow-up to the same conversation with a new `turn_id`. Reuse a turn ID only when retrying that turn.
```json
{ "message": "For that same error, how long must I wait before retrying MFA?", "turn_id": "33cb48cd-b043-4b97-9867-5e629b666070" }
```
The API returns `ChatMessageOut`. Employees receive `workflow_trace: null`.
```json
{
  "id": "msg-...",
  "conversation_id": "...",
  "role": "assistant",
  "content": "Wait 60 seconds before retrying your MFA push...",
  "source_used": "private_kb",
  "verification_status": "verified",
  "citations": [{ "source_type": "private_kb", "title": "VPN Troubleshooting Guide", "page_number": 1 }],
  "workflow_trace": null
}
```

### Expected SSE Events & UI Handling

1. A KB success streams `validating`, `routing`, `searching_kb`, `grading_evidence`, `generating`, and `verifying` progress, then emits `event: complete` with the response above. The UI shows `Company IT Guides`, `Verified Answer`, and expandable citations. Employees see progress and receive `workflow_trace: null` in the saved message.
2. Eligible public queries can complete with `source_used: "public_web"` and source links. Partial evidence carries `verification_status: "partially_supported"`. Weak internal evidence can complete with `source_used: "insufficient_evidence"` and a ticket draft for review. Model or search failures can complete with `source_used: "degraded"` and availability guidance. The UI displays completed fallback messages in the thread.
3. An unexpected failure rolls back and emits `event: error` with a generic `detail` and `request_id`. The UI removes the optimistic user message and offers **Retry**. A retry uses the original `turn_id` so the API can return the existing reply if the first response was lost after commit.

Run the backend suite from `backend` with `APP_ENV=test` and `python -m pytest -q`. The agent tests use fake LLM and web adapters with deterministic local retrieval.
