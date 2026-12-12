# Enterprise IT Support Agentic RAG Copilot

An enterprise-style AI IT service management prototype combining a **Private-Knowledge-First LangGraph Agentic RAG** pipeline (BM25 + Dense + Reciprocal Rank Fusion + optional CrossEncoder reranking, Evidence Grading, bounded Query Rewriting, Faithfulness Verification, and sanitized Tavily Web Fallback) with **Governed ITSM Ticket Management** (idempotent human-confirmed ticket creation, P1–P4 priorities, business-hour SLA tracking, and RBAC portals).

---

## Architecture & Workflow

1. **Employee Query** → FastAPI JWT + RBAC authentication & rate limiting.
2. **LangGraph 13-Node Orchestrator**:
   - `route_intent`: distinguishes greetings/general chat from IT support and public/current status queries.
   - `retrieve_private_kb`: ACL-scoped Hybrid RAG (BM25 + `all-MiniLM-L6-v2` Dense in ChromaDB/Pinecone + RRF + optional CrossEncoder).
   - `grade_kb_evidence` & `rewrite_query`: grades retrieved evidence (`GOOD`/`WEAK`/`INSUFFICIENT`), rewriting weak queries up to **2 retries**.
   - `decide_external_search` & `search_public_web`: permits Tavily **only** for eligible public/current queries after stripping emails, IPs, internal hostnames, and tokens; company-specific queries never leak to web search.
   - `generate_grounded_answer` & `verify_answer`: synthesizes cited answers (`Private KB` or `External Web Search`) and verifies claims against sources.
   - `fallback_or_clarify`: prepares an editable **Ticket Draft** requiring explicit employee confirmation (`POST /api/v1/tickets/confirm-draft` with idempotency key).
3. **ITSM Console**: Support agents claim, reply (public/internal), resolve (creating pending `VerifiedResolution` candidates), and track P1–P4 SLAs.

---

## Roles & Permissions Matrix

| Capability | `employee` | `support_agent` | `admin` |
| :--- | :---: | :---: | :---: |
| AI Support Chat & Citations | Own | Own | Own |
| Confirm / Reject AI Ticket Drafts | Own | Own | Own |
| Search Authorized Knowledge Base | Yes | Yes | Yes |
| View Tickets & Post Public Replies | Own only | Org queue | Org queue |
| Claim, Assign, Internal Notes, Resolve | No | Yes | Yes |
| Retrieval Diagnostics & AI Metrics | No | Yes | Yes |
| Upload / Reprocess / Archive KB Docs | No | No | Yes |
| Manage Users, Roles, SLA & Audit Logs | No | No | Yes |

---

## Quick Start (Local Development)

### Windows PowerShell
```powershell
# 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-demo
.\.venv\Scripts\python.exe -m app.cli seed-demo-docs
.\.venv\Scripts\python.exe -m app.cli reindex-kb
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Linux / macOS
```bash
# 1. Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli seed-demo
.venv/bin/python -m app.cli seed-demo-docs
.venv/bin/python -m app.cli reindex-kb
.venv/bin/uvicorn app.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```

---

## Environment Variables Reference

See [.env.example](.env.example) for all configuration options:
- **Required in Production**: `DATABASE_URL`, `JWT_SECRET_KEY` (32+ chars), `FRONTEND_URL`, `COOKIE_SECURE=true`.
- **Optional AI Integrations**: `GROQ_API_KEY` (if unset, chat runs in honest degraded mode), `TAVILY_API_KEY` (if unset, public web search is disabled), `PINECONE_API_KEY` (if `VECTOR_STORE_BACKEND=pinecone`).

---

## Evaluation & Tests

- **Backend Suite**: `cd backend && pytest -v` (**23 passed**).
- **Frontend Checks**: `cd frontend && npm run typecheck && npm run build` (**0 errors**).
- **100-Query Retrieval Evaluation**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe ..\evaluation\evaluate_retrieval.py --top-k 5 --no-reranker
  ```
  Measured on 76 in-scope + 24 out-of-scope/missing-KB queries (`all-MiniLM-L6-v2` + ChromaDB):
  - **Hybrid (BM25 + Dense + RRF)**: Recall@5 = `1.0000`, Hit@1 = `1.0000`, MRR = `1.0000`, Median Latency = `30.36 ms`, p95 = `58.11 ms`.

---

## Documentation
- [Architecture Specification](docs/architecture.md)
- [Development Roadmap](docs/development.md)
- [Final Release Report](docs/FINAL_RELEASE_REPORT.md)
- [Third-Party References & Attribution](docs/third_party_references.md)

### Recent Enhancements
- **Conversation Management**: Search/filter chat history, rename conversations (`PATCH /api/v1/chat/conversations/{id}`), export transcripts as Markdown (`GET /api/v1/chat/conversations/{id}/export`), and bulk-delete chats.
- **In-Chat Knowledge Ingestion & Tracing**: Modal-based document ingestion (supports `admin` role or `X-Admin-API-Key` via `ADMIN_API_KEY`) and collapsible LangGraph Agent Trace panel.
