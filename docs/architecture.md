# Enterprise IT Support Agentic RAG Copilot — Architecture

## 1. Overview
Enterprise IT Support Agentic RAG Copilot is an enterprise-grade AI IT support platform combining:
1. **Intelligent AI**: Query understanding, hybrid retrieval, evidence grading, query rewriting, and faithfulness verification.
2. **Reliable Knowledge**: Private-KB-first retrieval with source citations, non-destructive vector indexing, and safe fallback (never fabricating company policies).
3. **Action-Oriented Support**: Human-confirmed ticket drafting, P1–P4 priority classification, SLA tracking, IT agent assignment, and approval gates for privileged actions.
4. **Enterprise Management**: Role-based portals (Employee, IT Support Agent, Admin), JWT + RBAC authentication, analytics, and audit trails.

### Reference Attribution
This architecture synthesizes proven patterns from four reference architectures (without blind cloning):
- **Primary Agentic RAG Pattern**: LangGraph orchestration, private-KB-first grading, query rewrite/retry loop, Tavily web fallback, and agent trace.
- **Enterprise ITSM Pattern**: JWT + RBAC, P1–P4 priority, SLA policies, human-in-the-loop approval gates, and ticket lifecycle.
- **Hybrid RAG & Evaluation Pattern**: BM25 + Dense retrieval, Reciprocal Rank Fusion (RRF), CrossEncoder reranking, citation verification, and structured retrieval/answer evaluation.
- **UI & Ticketing Pattern**: Separate Employee Portal, IT Support Portal, and Admin Portal with feedback and analytics.

---

## 2. Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| Frontend | Next.js (App Router) + TypeScript | Multi-portal web application |
| UI Styling | Tailwind CSS | Responsive enterprise dashboard UI |
| Backend | FastAPI + Python 3.11 | REST APIs, auth, business logic |
| Agent Orchestration | LangGraph + Checkpointer | Stateful workflow & resumable approvals |
| LLM | Groq API / configurable provider | Routing, grading, rewriting, generation |
| Embeddings | Sentence Transformers | Local semantic embeddings |
| Vector Store | Pinecone (primary) / ChromaDB (local adapter) | Semantic retrieval (single active backend) |
| Keyword Search | BM25 | Exact keyword retrieval |
| Fusion & Reranking | RRF + CrossEncoder | Top-10 fusion → Top-3 reranked evidence |
| External Search | Tavily | Eligible public/current IT info fallback |
| Database | PostgreSQL (prod) / SQLite (dev) | Users, chats, tickets, SLAs, audit logs |

---

## 3. System Components

1. **Employee Portal (`/employee`)**: Overview, AI Support Assistant, My Tickets, Knowledge Base search, Chat History, Profile.
2. **IT Support Portal (`/support`)**: Ticket Queue, Ticket Details & AI Analysis, Assignments, Resolution Workspace, SLA Monitoring, Resolved Tickets.
3. **Admin Portal (`/admin`)**: System Analytics, Knowledge Base Management (upload/delete), User Management (RBAC), Ticket Analytics, AI Monitoring (traces & failures), System Settings, Audit Logs.

---

## 4. Document Ingestion Workflow (M3)
1. Admin uploads PDF, DOCX, TXT, or MD documents.
2. File validation & text extraction.
3. Text cleaning & section-aware + recursive chunking.
4. Metadata attachment (`document_name`, `page_number`, `section`, `version`, `upload_date`, `access_permissions`).
5. Sentence Transformer embedding generation + Vector DB upsert (Pinecone or ChromaDB, never destructively deleting an existing index on dimension mismatch).
6. BM25 keyword index update.

---

## 5. Agentic RAG Query Workflow (M4–M5)
1. **FastAPI Auth & Validation**: Authenticate user (JWT + RBAC) and validate input.
2. **Router**: Distinguish greetings/general chat from IT support queries.
3. **Hybrid Private KB Retrieval**:
   - BM25 exact keyword search + Dense semantic search.
   - Reciprocal Rank Fusion (RRF) merges rankings.
   - CrossEncoder reranks Top-10 → Top-3.
4. **KB Evidence Grader**: Grades retrieved chunks as `GOOD` or `WEAK` with reasoning.
5. **Query Rewriter & Retry**: On `WEAK` evidence, rewrites query and retries retrieval (max 2 retries).
6. **Public Web Eligibility Gate**:
   - If still `WEAK` and query is eligible for public/current info (e.g., vendor outage), run **Tavily Web Search** → **Web Evidence Grader**. Company credentials/internal data are never sent externally.
   - If company-specific (e.g., internal VPN/password policy), skip web search → **Clarification / Ticket Draft**.
7. **Grounded Answer Generation**: Generate response strictly from verified private KB or web evidence with explicit source citations (`Private KB` vs `External Web Search`).
8. **Faithfulness Verification**: Verify claims against retrieved sources before returning; if unsupported, trigger **Insufficient Evidence Fallback**.

---

## 6. Ticket & ITSM Workflow (M6)
1. When AI cannot resolve the issue, generate a **Ticket Draft** with auto-detected category and P1–P4 priority.
2. Show preview to employee; create ticket only after **explicit employee confirmation**.
3. Calculate SLA response/resolution deadlines from `sla_policies`.
4. Route to IT Support Queue and assign an IT Support Agent.
5. Technician resolves and logs `verified_resolutions` (only IT-approved resolutions feed back into future KB retrieval).
6. Privileged actions (account disable, password reset, remote wipe) always require explicit authorization and approval gates.

---

## 7. Database Schema (M2–M6)
Core relational entities:
- `users`: Employee, IT Support Agent, and Admin accounts.
- `documents`: Uploaded KB documents and indexing metadata.
- `conversations` & `messages`: Persistent chat sessions and messages.
- `tickets` & `ticket_events`: Support tickets and full activity audit trail.
- `sla_policies`: Priority-based response and resolution rules.
- `verified_resolutions`: IT-approved resolved cases eligible for KB indexing.
- `feedback`: User satisfaction ratings.
- `audit_logs`: Security and system action logs.

---

## 8. Folder Structure
```text
.
├── frontend/                  # Next.js + TypeScript + Tailwind application
│   └── src/app/               # App Router: /login, /employee, /support, /admin
├── backend/                   # FastAPI application
│   ├── app/
│   │   ├── api/routes/        # API endpoints (health in M1)
│   │   ├── core/              # Settings & configuration
│   │   ├── database/          # DB connection & session management (M2+)
│   │   ├── models/            # ORM models (M2+)
│   │   ├── schemas/           # Pydantic schemas
│   │   ├── auth/              # JWT & RBAC (M2)
│   │   ├── rag/               # Ingestion, chunking, embeddings, retriever, reranker, grader, citations (M3–M4)
│   │   ├── agents/            # LangGraph state, router, triage, research, tools (M5)
│   │   ├── services/          # Ticket, SLA, audit, feedback services (M6)
│   │   └── main.py            # FastAPI entrypoint
│   ├── tests/                 # Pytest smoke & integration tests
│   └── requirements.txt
├── evaluation/                # 100-query benchmark & evaluation scripts (M7)
├── docs/                      # Architecture & development documentation
├── .env.example
├── docker-compose.yml
└── README.md
```
