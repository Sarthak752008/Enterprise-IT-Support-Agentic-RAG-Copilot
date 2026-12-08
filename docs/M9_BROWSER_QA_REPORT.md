# Milestone 9 — Localhost Browser QA Report

**Date**: 2026-12-07  
**Environment**: Windows 11 localhost (`http://localhost:3000` Next.js 15 + `http://127.0.0.1:8000` FastAPI + SQLite + ChromaDB + `all-MiniLM-L6-v2` + `ms-marco-MiniLM-L-6-v2`)  
**QA Rate Limit Note**: Automated Playwright runs executed with `AUTH_RATE_LIMIT_MAX_ATTEMPTS=100` on the local uvicorn process so sequential test logins from `127.0.0.1` did not trip the default 10-attempt/60s brute-force limiter (rate limiting itself remains verified at 10 attempts in `backend/tests/test_auth_rbac.py::test_login_rate_limiting`).

---

## 1. Summary Results
- **Backend Unit & Integration (`pytest -v`)**: **23 passed, 0 failed**.
- **Frontend TypeScript (`tsc --noEmit`) & Build (`next build`)**: **0 errors**, 23 routes compiled.
- **Playwright Browser E2E + Responsive + Accessibility (`npm run test:e2e`)**: **10 passed, 0 failed** (HTML report in `artifacts/m9/playwright-report/`, screenshots in `artifacts/m9/screenshots/`).
- **Console / Network / Hydration Audit**: **0 uncaught page errors**, **0 unexpected console errors**, **0 server 5xx responses**, **0 failed requests**.
- **Accessibility (`@axe-core/playwright`)**: **0 critical or serious violations** across `/login`, `/employee*`, `/support*`, and `/admin*`.

---

## 2. Pages & Workflows Verified in Real Browser
- **Auth (`/login`)**: Empty validation, show/hide password, invalid login generic error, Employee Sign up, HttpOnly refresh persistence on reload, logout, protected route redirect.
- **Employee Portal**: `/employee`, `/employee/support`, `/employee/tickets`, `/employee/knowledge`, `/employee/conversations`, `/employee/profile`.
- **IT Support Portal**: `/support`, `/support/assigned`, `/support/knowledge` (including Retrieval Diagnostics), `/support/sla`.
- **Admin Portal**: `/admin`, `/admin/users`, `/admin/knowledge`, `/admin/analytics`, `/admin/audit`, `/admin/settings`.

---

## 3. External API Limitations (Honest Status)
- **Live Groq LLM Synthesis (`GROQ_API_KEY` not configured locally)**: **BLOCKED for live cloud generation**; verified that the UI displays the honest degraded-mode banner (`Live LLM synthesis is currently disabled`) and creates ticket drafts safely without fabricating AI answers. Full LangGraph 13-node routing/grading/rewriting/verification is covered by mocked integration tests in `backend/tests/test_agentic_rag.py`.
- **Live Tavily Web Search (`TAVILY_API_KEY` not configured locally)**: **BLOCKED for live web queries**; outbound sanitization and company-specific non-leakage are verified in `backend/tests/test_agentic_rag.py`.

---

## 4. Visual & Responsive Audit
Screenshots captured and inspected in `artifacts/m9/screenshots/`:
- `login-1440.png`
- `employee-support-1440.png`
- `support-queue-1440.png`
- `admin-users-desktop-1920.png`, `desktop-1440.png`, `desktop-1366.png`, `tablet-768.png`, `mobile-390.png`, `mobile-360.png`
- `admin-mobile-drawer-390.png`

Zero horizontal overflow detected at any tested viewport (`1920x1080` down to `360x800`).
