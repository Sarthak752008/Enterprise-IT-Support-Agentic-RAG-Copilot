# Enterprise IT Support Agentic RAG Copilot

An enterprise-grade **AI IT Service Management (ITSM)** platform powered by a **Private-Knowledge-First LangGraph Agentic RAG** engine, hybrid retrieval (**BM25 + Dense Embeddings + Reciprocal Rank Fusion + CrossEncoder Reranking**), evidence grading, bounded query rewriting, sanitized public web search, answer verification, and human-confirmed ticket & SLA management.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend Portals (Next.js 15 + TypeScript + Tailwind)"]
        EP["Employee Portal<br/>AI Support, KB Search, My Tickets"]
        SP["IT Support Portal<br/>Work Queue, Triage, SLA, Diagnostics"]
        AP["Admin Portal<br/>KB Management, Users, Analytics, Audit, SLA"]
    end

    subgraph API["Backend API Gateway (FastAPI + Python)"]
        AUTH["JWT Auth, Argon2, CSRF & RBAC Middleware"]
        RAG_API["Chat & SSE Streaming API (/api/v1/chat)"]
        KB_API["Knowledge Ingestion API (/api/v1/knowledge)"]
        ITSM_API["Ticketing & SLA API (/api/v1/tickets)"]
    end

    subgraph AI["AI Agent & Retrieval Engine"]
        LG["LangGraph 13-Node Orchestrator"]
        HYB["Hybrid Retriever: BM25 + Dense + RRF + CrossEncoder"]
        LLM["Groq-Compatible LLM Provider"]
        WEB["Public Web Search (Tavily or Groq)"]
    end

    subgraph Storage["Persistence & Indexes"]
        DB["SQLite (Dev) / PostgreSQL (Prod)"]
        VDB["ChromaDB (Local) / Pinecone (Hosted)"]
        FS["Local / Object Document Storage"]
    end

    EP & SP & AP --> AUTH
    AUTH --> RAG_API & KB_API & ITSM_API
    RAG_API --> LG
    LG --> HYB
    LG --> LLM
    LG --> WEB
    HYB --> VDB
    KB_API --> FS
    KB_API --> VDB
    ITSM_API --> DB
    RAG_API --> DB
```

---

## Agentic RAG Workflow (Query to Verified Answer)

```mermaid
flowchart TD
    Q["Employee Asks IT Question"] --> AUTH["FastAPI Auth + Tenant Validation"]
    AUTH --> R{"LangGraph Router:<br/>Intent & Scope"}

    R -->|"Greeting / General"| DR["Direct LLM Response"]
    R -->|"Out of Scope"| OOS["Polite Scope Boundary Reply"]
    R -->|"IT Support Query"| KB["Hybrid Private KB Retrieval<br/>(BM25 + Dense + RRF + CrossEncoder)"]
    R -->|"Public Status or Advisory"| WCHK{"Public Web Search Available?"}

    KB --> G{"KB Evidence Grader"}
    G -->|"GOOD"| GEN["Generate Grounded Answer<br/>from Private KB"]
    G -->|"WEAK (retries < 2)"| RW["Rewrite Query & Retry KB"]
    RW --> KB

    G -->|"INSUFFICIENT"| DRAFT["Prepare Editable Ticket Draft<br/>+ Ask Clarification"]
    WCHK -->|"Yes (Sanitized Query)"| WEB["Public Web Search"]
    WCHK -->|"No"| UNV["Explain What Could Be Verified"]

    WEB --> WG{"Web Evidence Grader"}
    WG -->|"GOOD / PARTIAL"| WGEN["Generate Answer from<br/>External Web Sources"]
    WG -->|"WEAK"| UNV

    GEN & WGEN --> VER["Faithfulness & Citation Verification"]
    VER --> ANS["Final Cited Answer + Agent Trace"]
    DRAFT --> CONF{"Employee Confirms<br/>Ticket Draft?"}
    CONF -->|"Confirm (Idempotent)"| TKT["Create Real IT Ticket + SLA Policy"]
    CONF -->|"Reject"| REJ["Return to Chat"]
```

---

## Document Ingestion Pipeline

```mermaid
flowchart LR
    UP["Admin / Key-Authorized Upload<br/>(.pdf, .docx, .txt, .md)"] --> VAL["File, MIME & Size Validation<br/>+ SHA-256 Deduplication"]
    VAL --> PARSE["Text Extraction<br/>(Preserve PDF Pages & Headings)"]
    PARSE --> CHUNK["Section-Aware + Recursive<br/>Chunking with ACL Metadata"]
    CHUNK --> EMB["all-MiniLM-L6-v2<br/>Normalized Embeddings"]
    EMB --> VEC["Vector Index<br/>(ChromaDB / Pinecone)"]
    CHUNK --> BM25["BM25 Keyword Index"]
    VEC & BM25 --> READY["Document Status: INDEXED"]
```

---

## Ticket Lifecycle & SLA State Machine

```mermaid
flowchart LR
    OPEN["OPEN"] --> ASSIGNED["ASSIGNED"]
    ASSIGNED --> IN_PROG["IN_PROGRESS"]
    IN_PROG --> WAIT["WAITING_FOR_USER"]
    WAIT --> IN_PROG
    IN_PROG --> RES["RESOLVED"]
    RES -->|"Employee Confirms"| CLOSED["CLOSED"]
    RES -->|"Reopen Request"| IN_PROG
```

---

## Features & Functionality

### 1. Private-Knowledge-First Agentic RAG & Multi-Model AI
- **13-Node LangGraph Orchestrator**: Typed state, persistent checkpointing, fast-path greeting & keyword triage, bounded retries (max 2 rewrites), and safe degraded mode when no LLM is configured.
- **Multi-Model Router (`Groq` · `Gemini` · `Local Ollama`)**: Configurable per-turn model selector (`Auto`, `Groq Cloud`, `Gemini 3.5 Flash Lite`, `Local Ollama (Private)`) with automatic fallback and a thread-safe TTL `ResponseCache` invalidated on KB updates.
- **Multimodal Error Screenshot Diagnosis**: Upload `.png`, `.jpg`, `.jpeg`, or `.webp` error screenshots in AI Support (`POST /api/v1/chat/conversations/{id}/analyze-image`) to extract error codes via Gemini Vision / Ollama and run Agentic RAG + Approval Gate.
- **Diagnostic Approval Gate**: Simulated IT remediation tools (`reset_vpn_client_profile`, `reset_printer_spooler_queue`, `restart_application_service`, `request_access_entitlement_sync`) gated behind SHA-256 hash verification, 15-minute expiry, and post-action probes.
- **Hybrid Search + Reranking**: Combines exact keyword search (`rank-bm25`) with semantic dense search (`sentence-transformers/all-MiniLM-L6-v2`) via **Reciprocal Rank Fusion (RRF)** and optional **CrossEncoder** reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`).
- **Sanitized Public Web Search**: Uses Tavily when configured and Groq’s built-in web search as a fallback. Public IT queries are sanitized before searching. Private company queries use company knowledge.
- **Interactive Citations & Verification**: Clickable source chips expand section/page/version details; answers are verified against retrieved context.
- **Live Agent Trace Panel**: Collapsible panel streaming real-time LangGraph node execution, retrieval route, verification status, citations, and latency.

### 2. Multi-Role Portals & Governance
- **Employee Portal (`/employee`)**:
  - AI Support chat with SSE streaming, formatted Markdown, clickable citations, Copy button, and Helpful/Not helpful feedback.
  - **Ingest Company Document** modal (`.pdf`, `.docx`, `.txt`, `.md`) supporting `admin` session or `X-Admin-API-Key`.
  - Chat history search/filter, conversation rename (`PATCH`), Markdown transcript export (`GET .../export`), single chat delete, and bulk **Delete All Chats**.
  - Authorized Knowledge Base search and My Tickets tracking with AI draft confirmation/rejection.
- **IT Support Portal (`/support`)**:
  - Organization-scoped Work Queue & Assigned Tickets with priority/status/SLA filtering.
  - Claim, assign, post public replies or internal notes, transition ticket status, and view SLA countdowns (`ON_TRACK`, `AT_RISK`, `BREACHED`).
  - Retrieval Diagnostics view inspecting BM25 candidates, Dense candidates, RRF order, CrossEncoder scores, and timings.
- **Admin Portal (`/admin`)**:
  - **System Operational Summary** (Primary DB, optional MongoDB mirror status, live Groq/Gemini/Ollama provider status, Vector Store, and workspace counts).
  - Knowledge Base document upload, inline Markdown **Docs Editor**, **Mark Reviewed** freshness tracking, department scoping, reprocess, and archive management.
  - User & RBAC role management (`employee`, `support_agent`, `admin`), **Proactive Issue Detection**, live **RAG Benchmark** (`Recall@5`), immutable Audit Logs, P1–P4 SLA policies, and **Enterprise ITSM & M365 Connectors** (`ServiceNow`, `Jira`, `Microsoft 365`).

---

## Real-World Use Cases

1. **Instant Employee Self-Service**: Employees resolve VPN errors (`ERR_VPN_401`), Wi-Fi certificate issues, MFA resets, and software install requests in seconds with cited internal SOPs.
2. **Live External Outage Triage**: When employees ask about current third-party service outages (e.g., Microsoft Teams / M365), the agent detects public-web eligibility and retrieves verified external status links.
3. **Zero-Hallucination Ticket Escalation**: When internal guides lack an answer, the copilot abstains honestly and prepares a structured, editable ticket draft for one-click employee confirmation.
4. **Governed IT Operations & SLA Compliance**: Support teams manage prioritized queues (P1–P4) with strict tenant isolation, internal-only notes, business-hour SLA tracking, and full audit trails.

---

## Future Scope

- **ChatOps Integrations**: Native Slack and Microsoft Teams bots connected to `/api/v1/chat` and `/api/v1/tickets`.
- **Enterprise ITSM Connectors**: Two-way synchronization with Jira Service Management and ServiceNow.
- **OCR for Scanned PDFs**: Optional Tesseract / Vision-LLM OCR stage in the ingestion pipeline for image-only documents.
- **Enterprise SSO (SAML 2.0 / OIDC)**: Okta / Azure AD integration for automated user provisioning and group-to-ACL mapping.
- **Multimodal Diagnostics**: Screenshot upload in AI Support to automatically extract error dialogs and OS logs.
- **Automated Continuous Evaluation**: Scheduled RAGAS / LLM-as-a-Judge faithfulness and relevancy regression runs in CI.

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
Edit `backend\.env` to enable optional cloud providers:
- `GROQ_API_KEY=...` (if omitted, chat runs safely in degraded mode without fabricating AI answers)
- `LLM_MODEL=llama-3.3-70b-versatile` (or any model active on your Groq account, e.g. `openai/gpt-oss-20b`)
- `TAVILY_API_KEY=...` (optional, enables public web search fallback)
- `ADMIN_API_KEY=...` (optional, enables document ingestion from the in-chat modal via `X-Admin-API-Key`)

Apply migrations, seed users & IT guides, and build the vector index:
```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.cli seed-demo
.\.venv\Scripts\python.exe -m app.cli seed-demo-docs
.\.venv\Scripts\python.exe -m app.cli reindex-kb
cd ..
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
cd ..
```

### 3. Run Both Servers
- **Windows One-Click**: Run `.\start.bat` to apply migrations, launch FastAPI (`http://127.0.0.1:8000`) + Next.js (`http://localhost:3000`), and open `/login`. Run `.\close.bat` to stop both servers.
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

- **Backend Tests (`27 passed`)**:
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
