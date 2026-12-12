# Enterprise IT Support Agentic RAG Copilot

An enterprise-grade **AI IT Service Management (ITSM)** platform powered by a **Private-Knowledge-First LangGraph Agentic RAG** engine, hybrid retrieval (**BM25 + Dense Embeddings + Reciprocal Rank Fusion + CrossEncoder Reranking**), evidence grading, bounded query rewriting, sanitized Tavily public web fallback, answer verification, and human-confirmed ticket & SLA management.

---

## Key Capabilities

### 1. Private-Knowledge-First Agentic RAG (LangGraph)
- **Intent & Scope Routing (`route_intent`)**: Separates greetings/general chat, internal IT support queries, eligible public/current outage queries, ticket-status lookups, and out-of-scope requests.
- **Hybrid Retrieval (`retrieve_private_kb`)**: Combines exact keyword matching (**BM25**) with semantic similarity (**`sentence-transformers/all-MiniLM-L6-v2`** on **ChromaDB** or **Pinecone**), merged via **Reciprocal Rank Fusion (RRF)** and optionally reranked with **`cross-encoder/ms-marco-MiniLM-L-6-v2`**.
- **Evidence Grading & Bounded Retry (`grade_kb_evidence`, `rewrite_query`)**: Grades evidence as `GOOD`, `WEAK`, or `INSUFFICIENT`; rewrites weak queries up to **2 retries** without infinite loops.
- **Sanitized Public Web Fallback (`decide_external_search`, `search_public_web`)**: Invokes **Tavily** only for eligible public/current vendor or outage questions after stripping emails, IPs, internal hostnames, and tokens. Company-specific policies never leak to external search.
- **Answer Verification & Citations (`generate_grounded_answer`, `verify_answer`)**: Generates formatted, cited responses (`Company IT Guides` or `External Web Search`) and verifies material claims against retrieved sources.
- **Collapsible Agent Trace**: Live SSE streaming progress and node-by-node LangGraph execution telemetry (`Router → KB Retrieval → Evidence Grading → Query Rewrite / Tavily Search → Answer Generation → Final Response`).

### 2. Three Role-Based Portals (RBAC & Multi-Tenant Isolation)
| Portal | Role | Capabilities |
| :--- | :--- | :--- |
| **Employee Portal** (`/employee`) | `employee` | AI Support chat with streaming, citations, Markdown export, chat search, bulk/single delete, Ingest modal (with Admin API Key), Knowledge Base search, and My Tickets (confirm/reject AI ticket drafts, reply, reopen). |
| **IT Support Portal** (`/support`) | `support_agent` | Organization-scoped Work Queue, Assigned Tickets, Claim/Assign/Status transitions, Public replies & Internal notes, SLA status (`ON_TRACK` / `AT_RISK` / `BREACHED`), and Retrieval Diagnostics. |
| **Admin Portal** (`/admin`) | `admin` | Full ticket oversight, Knowledge Base document upload/reprocess/archive (`.pdf`, `.docx`, `.txt`, `.md`), User & Role management, Analytics, Audit Logs, and P1–P4 SLA Policy settings. |

### 3. ITSM Ticketing & SLA Engine
- **Human-Confirmed Ticket Creation**: Weak/unsupported IT issues generate an editable **Ticket Draft**; tickets are created only after explicit employee confirmation (`POST /api/v1/tickets/confirm-draft`) with idempotency protection.
- **Controlled State Machine**: `OPEN → ASSIGNED → IN_PROGRESS → WAITING_FOR_USER → RESOLVED → CLOSED` with full `TicketEvent` audit trails.
- **Business-Hours SLA Calculation**: Configurable P1–P4 first-response and resolution targets, timezone/weekend handling, and breach escalation checks (`python -m app.cli check-sla-breaches`).

---

## Technology Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide Icons |
| **Backend** | FastAPI, Python 3.11+, SQLAlchemy 2, Alembic, Pydantic v2 |
| **Agent Orchestration** | LangGraph (stateful graph, SSE streaming, persistent checkpointing) |
| **Retrieval & NLP** | `rank-bm25`, `sentence-transformers/all-MiniLM-L6-v2`, `cross-encoder/ms-marco-MiniLM-L-6-v2`, ChromaDB (local) / Pinecone (optional) |
| **LLM & Web Search** | Groq-compatible OpenAI API (`LLM_BASE_URL`, `LLM_MODEL`), Tavily Search API |
| **Database** | SQLite (local development) / PostgreSQL (Docker & production) |
| **Auth & Security** | JWT access tokens + HttpOnly refresh cookies, CSRF header validation, Argon2 password hashing, per-route RBAC & organization scoping, rate limiting |
| **Testing & QA** | `pytest` (backend), `tsc --noEmit` + `next build` (frontend), Playwright + `axe-core` (E2E & WCAG 2 AA) |

---

## Repository Structure

```text
├── backend/
│   ├── alembic/                  # Database migrations (0001–0005)
│   ├── app/
│   │   ├── agents/               # LangGraph state, 13-node graph, LLM & Tavily clients
│   │   ├── api/routes/           # /api/v1/{auth,users,knowledge,chat,tickets,observability}
│   │   ├── auth/                 # Argon2 hashing, JWT, RBAC dependencies, rate limiting
│   │   ├── core/                 # Settings & request-ID/security middleware
│   │   ├── models/               # SQLAlchemy 2 models
│   │   ├── rag/                  # Parsers, chunking, BM25, Chroma/Pinecone, RRF, CrossEncoder
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Storage, audit logging, ticket & SLA services
│   │   └── cli.py                # seed-admin, seed-demo, seed-demo-docs, reindex-kb, check-sla-breaches
│   ├── tests/                    # Pytest test suite (23 tests)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                  # App Router pages (/login, /employee/*, /support/*, /admin/*)
│   │   ├── components/           # Reusable UI, portals, IngestDocumentModal, AgentTracePanel, TicketDraftCard
│   │   ├── lib/                  # Typed API client & Auth context
│   │   └── types/                # Shared TypeScript interfaces
│   ├── tests/e2e/                # Playwright E2E + axe-core accessibility suite (10 specs)
│   └── Dockerfile
├── evaluation/
│   ├── questions.jsonl           # 100 labelled retrieval evaluation queries
│   ├── evaluate_retrieval.py     # Recall@5, Hit@1/3/5, MRR, median & p95 latency evaluator
│   └── results/                  # Saved JSON evaluation outputs
├── docs/                         # Architecture, development roadmap, QA reports & attribution
├── docker-compose.yml            # PostgreSQL + FastAPI + Next.js
├── render.yaml                   # Render deployment blueprint
├── start.bat / close.bat         # Windows one-click launch & shutdown scripts
└── .env.example                  # Environment configuration template
```

---

## Quick Start (Local Development)

### 1. Backend Setup (Windows PowerShell)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
copy ..\.env.example .env
```
Edit `backend\.env` if you want live Groq LLM answers or Tavily web search:
- `GROQ_API_KEY=...` (if omitted, chat runs safely in degraded mode without fabricating AI answers)
- `LLM_MODEL=llama-3.3-70b-versatile` (or any model enabled on your Groq account, e.g. `openai/gpt-oss-20b`)
- `TAVILY_API_KEY=...` (optional, enables public web search fallback)
- `ADMIN_API_KEY=...` (optional, allows document ingestion from the in-chat modal via `X-Admin-API-Key`)

Apply migrations, seed users & IT guides, and build the vector index:
```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-demo
.\.venv\Scripts\python.exe -m app.cli seed-demo-docs
.\.venv\Scripts\python.exe -m app.cli reindex-kb
cd ..
```
*(Note: `seed-demo` prints generated one-time passwords for the employee, support agent, and admin accounts directly to your terminal.)*

### 2. Frontend Setup
```powershell
cd frontend
npm install
cd ..
```

### 3. Run Both Servers
- **Windows One-Click**: Run `.\start.bat` to apply migrations, start FastAPI (`http://127.0.0.1:8000`) + Next.js (`http://localhost:3000`), and open `/login`. Run `.\close.bat` to stop both servers.
- **Manual**:
  - Backend: `cd backend && .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000`
  - Frontend: `cd frontend && npm run dev -- --port 3000`
  - API Docs (Swagger): `http://127.0.0.1:8000/docs`

### Linux / macOS
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp ../.env.example .env
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli seed-demo
.venv/bin/python -m app.cli seed-demo-docs
.venv/bin/python -m app.cli reindex-kb
.venv/bin/uvicorn app.main:app --reload --port 8000

# In a second terminal:
cd frontend && npm install && npm run dev -- --port 3000
```

### Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```

---

## Verification & Evaluation

- **Backend Tests (`23 passed`)**:
  ```powershell
  cd backend && .\.venv\Scripts\pytest.exe -v
  ```
- **Frontend Typecheck & Production Build**:
  ```powershell
  cd frontend && npm run typecheck && npm run build
  ```
- **Playwright End-to-End & Accessibility (`10 passed`)**:
  ```powershell
  cd frontend && npm run test:e2e
  ```
- **100-Query Hybrid Retrieval Evaluation**:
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
- [M9 Browser QA Report](docs/M9_BROWSER_QA_REPORT.md)
- [M9 Bug Fix Log](docs/M9_BUG_FIX_LOG.md)
- [Final Release Report](docs/FINAL_RELEASE_REPORT.md)
- [Third-Party References & Attribution](docs/third_party_references.md)
