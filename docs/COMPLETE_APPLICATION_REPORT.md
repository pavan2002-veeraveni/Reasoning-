# Topic 3 — Complete Application Documentation & Report

**Project:** Topic 3 — Reasoning in Code (Full-Stack RBAC Assessment Console)  
**Repository:** https://github.com/pavan2002-veeraveni/Reasoning-  
**Live Production URL:** https://reasoning-assessment-console.vercel.app  
**Date:** December 28, 2026  

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Planning & Requirements Analysis](#2-planning--requirements-analysis)
3. [System Architecture](#3-system-architecture)
4. [Implementation Details](#4-implementation-details)
5. [Role-Based Access Control (RBAC)](#5-role-based-access-control-rbac)
6. [API & Database Summary](#6-api--database-summary)
7. [Execution Guide (Local, CLI, Docker & Vercel)](#7-execution-guide-local-cli-docker--vercel)
8. [Testing Strategy & Verification Results](#8-testing-strategy--verification-results)
9. [Benchmark & Live Evaluation Results](#9-benchmark--live-evaluation-results)
10. [Containerization & CI/CD Pipeline](#10-containerization--cicd-pipeline)
11. [Issues Found, Root Causes & Fixes](#11-issues-found-root-causes--fixes)
12. [Known Limitations & Future Roadmap](#12-known-limitations--future-roadmap)
13. [Revision History](#13-revision-history)

---

## 1. Executive Summary

The **Topic 3 — Reasoning in Code Assessment Console** is a production-deployed, full-stack web and CLI application demonstrating five structured LLM reasoning workflows wrapped inside shared backend guardrails, role-based authentication, persistent PostgreSQL storage, sanitized structured JSON tracing, containerization, and automated CI/CD.

| Capability | Status | Details |
| :--- | :---: | :--- |
| **5 Reasoning Workflows** | Complete | `structured`, `consistency`, `react`, `verifier`, `benchmark` |
| **Informational + Math QA** | Complete | Built-in knowledge base (`lookup_fact`) offline + live OpenAI adapter |
| **Shared Guardrails** | Complete | Token budget, non-blocking timeouts, exponential retry, Pydantic quarantine, AST sandbox |
| **RBAC Login System** | Complete | `admin`, `assessor`, `viewer` with PBKDF2-HMAC-SHA256 + HS256 JWT |
| **Database & Migrations** | Complete | SQLAlchemy 2 + Alembic (`0001_initial`, `0002_users_rbac`) on SQLite & PostgreSQL 16 |
| **Automated Testing** | Complete | **25 / 25** offline `pytest` tests passing (`6.63s`) |
| **Docker Full Stack** | Complete | Multi-stage backend (`348 MB`) + Nginx SPA (`73.8 MB`) + Postgres 16 |
| **CI/CD Pipeline** | Complete | Single 7-job GitHub Actions workflow (`staging` + `production` + GHCR) |
| **Live Cloud Deployment** | Ready | Vercel Services (Vite + FastAPI) + Neon Postgres (`free_v3`) |

---

## 2. Planning & Requirements Analysis

### 2.1 Functional Requirements
1. Implement **Structured Reasoning Summary (CoT)** returning validated JSON steps and a final answer.
2. Implement **Self-Consistency** (`n=5, T=0.8` default) with normalized majority voting, vote spread, confidence score, and deterministic tie-breaking.
3. Implement **ReAct** agent loop restricted to allowlisted deterministic tools with a hard step cap.
4. Implement a **Second-Call Verifier** issuing a distinct verification call checking logical step-to-answer support (clearly framed as consistency, not universal truth).
5. Implement a **20-Item Benchmark** comparing `plain`, `structured`, and `consistency` modes with accuracy, failure counts, mean latency, median latency, and per-item inspection.
6. Support **both numeric/logic and informational questions** in offline demo mode (honest guidance for unknown open-ended topics instead of misleading placeholders) and full open-ended QA when `OPENAI_API_KEY` is configured.
7. Provide a **Role-Based Login System** (`admin`, `assessor`, `viewer`) controlling access to tasks, run history, provider settings, and user administration.

### 2.2 Non-Functional Requirements
- **Offline determinism:** Every automated test and local demo runs deterministically with zero API cost using `DeterministicFakeProvider`.
- **Reliability & safety:** Raw model output is treated as untrusted; invalid JSON/schema responses are quarantined; arbitrary code execution is prevented via AST-only math evaluation.
- **Security & hygiene:** Server-side API keys only, salted PBKDF2 password hashes, HS256 JWT tokens, SHA-256 prompt metadata, automated trace secret redaction, and a CI secret scan gate.
- **Portability & observability:** Single-command execution via CLI, local dev servers, Docker Compose, GitHub Actions, and Vercel Services, with structured JSON traces for every run.

### 2.3 Delivery Milestones
```mermaid
flowchart LR
    M1["1. Local Run & DB Init"] --> M2["2. Hardened Docker & Single CI/CD"]
    M2 --> M3["3. Technical Docs (docs/*.md)"]
    M3 --> M4["4. GitHub Push & 7/7 Staging/Prod CI/CD"]
    M4 --> M5["5. RBAC Login & Role-Gated Modules"]
    M5 --> M6["6. Quality Audit & Hardening Fixes"]
    M6 --> M7["7. Vercel + Neon Postgres Live Deploy"]
    M7 --> M8["8. Informational QA & Master Report"]
```

---

## 3. System Architecture

```mermaid
flowchart LR
    Browser["Browser (React + TypeScript SPA)"]
    Edge["Nginx Proxy (Docker :5173) / Vercel Edge"]
    API["FastAPI Backend (/api/v1/*)"]
    Auth["Auth & RBAC (PBKDF2 + HS256 JWT)"]
    Runner["Run Orchestrator (ThreadPool / Serverless Inline)"]
    Tasks["Task Modules (5 Workflows)"]
    Tools["Allowlisted Tools (AST Calculator + Knowledge Lookup)"]
    Guard["GuardedProviderClient (Budget, Timeout, Retry, Schema)"]
    Fake["DeterministicFakeProvider"]
    OpenAI["OpenAIProvider (Env Key Only)"]
    Tracer["TraceRecorder (Redaction + SHA-256 Meta)"]
    DB[("PostgreSQL 16 (Docker / Neon) or SQLite (Local)")]

    Browser -->|HTTPS / JSON + Bearer JWT| Edge
    Edge -->|Static dist/ + SPA fallback| Browser
    Edge -->|/api/*| API
    API --> Auth
    Auth --> DB
    API --> Runner
    Runner --> Tasks
    Tasks --> Tools
    Tasks --> Guard
    Guard --> Fake
    Guard --> OpenAI
    Guard --> Tracer
    Tasks --> Tracer
    Tracer --> DB
    Runner --> DB
```

### Key Design Decisions
- **Protocol-based provider abstraction (`ModelProvider`):** Decouples reasoning algorithms from OpenAI SDK calls for deterministic offline testing.
- **Single-origin routing (`/api/*`):** Both Docker Nginx (`VITE_API_BASE_URL=/`) and Vercel Services (`vercel.json`) proxy `/api/` to FastAPI on the same origin, eliminating CORS friction across environments.
- **Serverless-safe execution:** `submit_run()` runs inline when `VERCEL` env var is present (preventing response-return suspension before background work completes) and uses a bounded `ThreadPoolExecutor(max_workers=4)` in Docker/local dev.
- **Driver normalization:** `database.py` converts `postgres://` and `postgresql://` URLs to `postgresql+psycopg://` with `pool_pre_ping=True` for Neon Postgres.

---

## 4. Implementation Details

### 4.1 Codebase Structure
```text
topic3-reasoning-assessment/
├── .github/workflows/ci-cd.yml      # Single 7-job CI/CD workflow
├── docker-compose.yml               # Local full-stack Docker Compose build
├── docker-compose.deploy.yml        # Image-based GHCR deploy manifest
├── vercel.json                      # Vercel Services (frontend + backend)
├── .env.example                     # Server-side env template
├── docs/                            # Complete technical docs + this report
├── traces/                          # 5 committed sanitized JSON trace samples
├── backend/
│   ├── Dockerfile                   # Multi-stage python:3.11-slim (non-root)
│   ├── alembic.ini                  # Migration config (prepend_sys_path = .)
│   ├── alembic/versions/            # 0001_initial, 0002_users_rbac
│   ├── cli/run_task.py              # CLI runner for all 5 tasks
│   ├── tests/                       # 25 offline pytest tests across 8 files
│   └── app/
│       ├── main.py                  # FastAPI app, lifespan DB init/seed, CORS
│       ├── config.py                # Frozen env-driven Settings dataclass
│       ├── errors.py                # Typed AssessmentError hierarchy
│       ├── auth/                    # security.py, permissions.py, deps.py
│       ├── api/routes.py            # /api/v1/* endpoints
│       ├── db/                      # database.py, models.py, repository.py
│       ├── providers/               # base.py, guarded.py, fake_provider.py, openai_provider.py
│       ├── schemas/                 # api.py & reasoning.py (strict Pydantic v2)
│       ├── services/runner.py       # Validation & sync/async orchestration
│       ├── tasks/                   # structured, consistency, react, verifier, benchmark, benchmark_data
│       ├── tools/allowlist.py       # AST calculator & read-only knowledge table
│       └── tracing/tracer.py        # TraceRecorder, redaction, prompt hashing
└── frontend/
    ├── Dockerfile                   # Multi-stage node:20-alpine -> nginx:1.27-alpine
    ├── nginx.conf                   # Reverse proxy, security headers, SPA fallback
    ├── tsconfig.json                # Strict TS, project-local typeRoots
    └── src/
        ├── vite-env.d.ts            # Vite ImportMeta types
        ├── api/client.ts            # Auth-aware typed fetch client
        ├── types/api.ts             # Shared TypeScript interfaces
        ├── App.tsx                  # Console, role gating, verifier override, prompt chips
        └── components/              # LoginPage, UserManagementPanel, ResultViewer, StatusBadge, TraceTimeline
```

### 4.2 The Five Reasoning Workflows
1. **Structured Reasoning Summary (`tasks/structured.py`):** Requests strict JSON `{reasoning_steps, answer}` validated by `StructuredReasoningOutput` (`extra="forbid"`, `1..12` non-empty steps `<= 400` chars, non-empty answer `<= 300` chars).
2. **Self-Consistency (`tasks/consistency.py`):** Samples `n` responses (default `5`, cap `10`) at `temperature=0.8`. Normalizes answers (lowercase, strips `$`/`,`, collapses spaces, trims trailing `.0+`), quarantines invalid individual samples, and resolves ties deterministically via `lexicographical_normalized_answer`.
3. **ReAct (`tasks/react.py`):** Iterates Thought/Action/Observation up to `min(max_steps, MAX_REACT_STEPS=8)` using only allowlisted actions (`calculator`, `lookup_fact`, `finish`). Hard cap returns `status="limit_reached"` with `steps_used`, `max_steps`, `termination`, and full trajectory.
4. **Second-Call Verifier (`tasks/verifier.py`):** Optionally generates a candidate via `structured` or accepts user-supplied `proposed_steps`/`proposed_answer` (enabling direct PASS and FAIL testing in the UI), then issues a distinct second model call returning `{pass, reason}` plus scope disclaimer.
5. **Benchmark (`tasks/benchmark.py`, `tasks/benchmark_data.py`):** Evaluates 20 fixed items (`B01`–`B20` across arithmetic, logic, geometry, algebra, probability) under `plain`, `structured`, and `consistency`, recording accuracy, failures, mean/median latency, and per-item results.

### 4.3 Shared Guardrails (`providers/guarded.py` & `tools/allowlist.py`)
- **Pre-call token budget:** Rejects calls where `estimated_input_tokens + max_output_tokens > MAX_TOKEN_BUDGET (4096)`.
- **Non-blocking timeout:** Executes provider calls in a single-worker `ThreadPoolExecutor` and calls `pool.shutdown(wait=False, cancel_futures=True)` in `finally` so hung calls return promptly.
- **Capped exponential retry:** Retries timeouts and transient 429/5xx errors up to `MAX_RETRIES (3)` with `backoff = base * 2^(attempt-1)`. Client 4xx errors fail immediately without retry.
- **Strict quarantine:** Invalid JSON or schema mismatches emit `output_quarantined` and raise `OutputValidationError`.
- **Allowlisted tools:** `calculator` evaluates strictly via `ast.parse(..., mode="eval")` (no `eval`/`exec`, exponent `|exp| <= 12`, length `<= 120`, division-by-zero check). `lookup_fact` reads a bounded, read-only dictionary with numeric constants plus AI/reasoning, web/security, software, and science/geography topics.

### 4.4 Trace Hygiene (`tracing/tracer.py`)
- Emits monotonically sequenced JSON events correlated by `run_id` and `call_id`.
- Redacts `sk-...`, `Bearer ...`, and credential key/value patterns (`api_key`, `secret`, `password`, `authorization`).
- Stores 16-char SHA-256 prompt metadata (`prompt_sha256`, `char_length`, `estimated_tokens`) instead of raw user prompts on `runs`.

### 4.5 Frontend Modules (`frontend/src/`)
- **`LoginPage.tsx`:** Sign In & self-registration tabs with click-to-fill demo role buttons.
- **`UserManagementPanel.tsx`:** Admin-only CRUD for users, role updates, enable/disable toggle, and self-protection.
- **`App.tsx`:** Role-aware task launch workbench, quick example prompt chips, offline-mode notice, optional `verifier` candidate overrides, task/status filters (`queued`, `running`, `succeeded`, `failed`, `timed_out`, `limit_reached`), polling inspector (`800ms`), and provider selector.
- **`ResultViewer.tsx`:** Displays `model`, `latency_ms`, and `token_usage` chips; verdict boxes; vote spread; structured steps; ReAct trajectory; and collapsible **20-item per-item benchmark breakdown**.
- **`TraceTimeline.tsx`:** Chronological sanitized JSON event viewer.

---

## 5. Role-Based Access Control (RBAC)

- **Password storage:** `PBKDF2-HMAC-SHA256` (`260,000` iterations, 16-byte random salt, constant-time `hmac.compare_digest`).
- **Tokens:** HS256 JWT signed with `AUTH_SECRET_KEY`, validating algorithm, signature, `sub`, `role`, and `exp`.
- **Self-registration:** Always assigns least-privilege **`viewer`** role.

### Permission Matrix
| Module / Action | `admin` | `assessor` | `viewer` |
| :--- | :---: | :---: | :---: |
| Reasoning tasks (`structured`, `consistency`, `react`, `verifier`) | ✓ | ✓ | ✗ (`403`) |
| 20-Item Benchmark (`benchmark`) | ✓ | ✗ (`403`) | ✗ (`403`) |
| View Runs & Traces | All runs | Own + legacy runs | All runs (read-only) |
| Delete Runs | Any run | Own runs only | ✗ (`403`) |
| Provider Config (`GET` / `PUT /config`) | Read & Write | Read-only | Read-only |
| Users & Roles Admin Panel (`/api/v1/users`) | Full CRUD | ✗ (`403`) | ✗ (`403`) |

### Seeded Demo Accounts (Demo/Local Only)
| Role | Email | Password |
| :--- | :--- | :--- |
| `admin` | `admin@example.com` | `Admin@1234` |
| `assessor` | `assessor@example.com` | `Assessor@1234` |
| `viewer` | `viewer@example.com` | `Viewer@1234` |

> Set `SEED_DEMO_USERS=false` and a strong random `AUTH_SECRET_KEY` for real production deployments.

---

## 6. API & Database Summary

### Endpoints (`/api/v1`)
- **Public:** `GET /health`, `POST /auth/login`, `POST /auth/register`
- **Auth:** `GET /auth/me`
- **Users (Admin):** `GET /users`, `POST /users`, `PATCH /users/{user_id}`, `DELETE /users/{user_id}`
- **Config:** `GET /config`, `PUT /config` *(Admin; rejects `openai` if `OPENAI_API_KEY` unset)*
- **Runs & Traces:** `POST /runs`, `GET /runs`, `GET /runs/{run_id}`, `GET /runs/{run_id}/traces`, `DELETE /runs/{run_id}`
- **Benchmark:** `GET /benchmark/items`

### Database Tables (`0001_initial` → `0002_users_rbac`)
- **`users`** — `id`, `email` (unique indexed), `full_name`, `role`, `password_hash`, `is_active`, `created_at`, `updated_at`
- **`runs`** — `id`, `task_type`, `status`, `created_by_user_id` (FK → `users.id`, `ON DELETE SET NULL`), `input_metadata`, `settings`, `result_json`, `error_code`, `error_message`, `started_at`, `finished_at`, `duration_ms`, `created_at`
- **`trace_events`** — `id`, `run_id` (FK → `runs.id`, `ON DELETE CASCADE`), `sequence`, `event_type`, `timestamp`, `call_id`, `duration_ms`, `attempt`, `token_usage`, `payload`
- **`provider_configs`** — singleton (`id = 1`) storing non-secret provider defaults

For full specifications see [api-design.md](api-design.md), [database-schema.md](database-schema.md), and [security-and-guardrails.md](security-and-guardrails.md).

---

## 7. Execution Guide (Local, CLI, Docker & Vercel)

### 7.1 Local Development
```bash
# Backend
cd backend
python -m venv .venv
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev   # http://localhost:5173
```

### 7.2 CLI Execution (from `backend/`)
```bash
python -m cli.run_task structured --question "What is 17 * 23 + 9?"
python -m cli.run_task consistency --question "Explain role-based access control (RBAC)." --samples 5 --temperature 0.8
python -m cli.run_task react --question "What is the difference between HTTP 401 and 403?" --max-steps 6
python -m cli.run_task verifier --question "What is 17 * 23 + 9?"
python -m cli.run_task benchmark --limit 20
```

### 7.3 Full-Stack Docker Compose
```bash
docker compose up --build -d --wait
# Web Console: http://localhost:5173/
# Direct API:  http://localhost:8000/docs
docker compose ps
docker compose logs -f
docker compose down
```

### 7.4 Vercel Production (Live)
- **URL:** https://reasoning-assessment-console.vercel.app
- **Project:** `reasoning-assessment-console` (Services: `frontend` Vite + `backend` FastAPI)
- **Database:** Neon Postgres (`reasoning-assessment-db`, `free_v3`, `iad1`)
- **To enable unlimited open-ended LLM answers:** Set `OPENAI_API_KEY` and `MODEL_PROVIDER=openai` in Vercel Project Settings → Environment Variables and redeploy.

---

## 8. Testing Strategy & Verification Results

### 8.1 Automated Offline Test Suite (`backend/tests/`)
**Latest Run:** **25 / 25 passed** in `6.63s` (Python 3.13.15 locally & Python 3.11 in CI).

| Test File | Tests | Verified Behaviors |
| :--- | :---: | :--- |
| `test_api.py` | 1 | Public `/health`, unauth `401`, admin login, sync run, traces, blank-question `422`, delete |
| `test_rbac.py` | 2 | PBKDF2 hashing, HS256 JWT sign/tamper/real-expiry, viewer read-only `403`, assessor isolation & benchmark `403`, self-registration `viewer`, admin CRUD & self-protection, `openai_key_missing` `400` |
| `test_structured.py` | 5 | Valid JSON CoT, malformed JSON & schema quarantine, informational QA, honest offline guidance (no `"42"`) |
| `test_consistency.py` | 4 | Default `n=5, T=0.8` vote spread (`400: 4, 401: 1`), deterministic tie-break, all-invalid failure, answer normalization |
| `test_react.py` | 3 | AST calculator tool + finish, hard step cap (`limit_reached`), informational query routed to `lookup_fact` |
| `test_verifier.py` | 3 | Second-call PASS verdict, unsupported answer FAIL verdict, invalid schema rejection |
| `test_guardrails.py` | 5 | Timeout firing, exponential retry recovery, no-retry on 4xx, token budget rejection, secret redaction & repo hygiene |
| `test_benchmark.py` | 2 | 20-item × 3-mode benchmark success & budget rejection |

### 8.2 Build & Static Checks
| Check | Result |
| :--- | :--- |
| Frontend `tsc && vite build` (`VITE_API_BASE_URL=/`) | **Passed** in `728ms` (`index.html 0.43 kB`, CSS `7.43 kB`, JS `168.47 kB`) |
| Secret hygiene scan (`backend/app`, `frontend/src`) | **Passed** (`0` secrets found) |
| `docker compose config --quiet` (dev & deploy manifests) | **Passed** (exit `0`) |
| GitHub Actions `ci-cd.yml` YAML validation | **Passed** (`7` jobs valid) |
| Alembic migrations (`0001_initial` → `0002_users_rbac`) | **Passed** on SQLite, Docker PostgreSQL 16, CI PostgreSQL 16, and Neon Postgres |

---

## 9. Benchmark & Live Evaluation Results

### 9.1 20-Item Benchmark (`DeterministicFakeProvider`)
Verified identically across CLI, local Docker Compose (PostgreSQL 16), GitHub Actions, and live Vercel Production (Neon Postgres):

| Mode | Correct / Total | Accuracy | Failures | Mean Latency (ms) | Median Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `plain` | 18 / 20 | **90.0%** | 0 | 2.09 | 2.09 |
| `structured` | 19 / 20 | **95.0%** | 0 | 2.03 | 2.12 |
| `consistency` (`n=5, T=0.8`) | 20 / 20 | **100.0%** | 0 | 10.16 | 10.27 |

*(Results are labeled `deterministic_fake_provider`; live OpenAI runs are variable and labeled `live_model_variable`.)*

### 9.2 Live Vercel Production Smoke Verification (`https://reasoning-assessment-console.vercel.app`)
| Test Case | Expected | Observed |
| :--- | :--- | :--- |
| `GET /` (React SPA) | HTTP `200`, `<div id="root">` | **Passed** (`431` bytes) |
| `GET /api/v1/health` | `200`, `auth_enabled: true` | **Passed** |
| Unauthenticated `POST /api/v1/runs` | `401` | **Passed** |
| `admin` / `assessor` / `viewer` login | `200` + HS256 JWT | **Passed** |
| `viewer` `POST /api/v1/runs` | `403` | **Passed** |
| `assessor` `POST /api/v1/runs` (`benchmark`) | `403` | **Passed** |
| `structured` — `"What is 17 * 23 + 9?"` | `"400"` | **Passed** (`400`) |
| `structured` — `"Explain how the ReAct pattern works."` | Conceptual explanation | **Passed** (Thought/Action/Observation loop) |
| `consistency` — `"Explain role-based access control (RBAC)."` | Informational summary | **Passed** |
| `react` — `"What is the difference between HTTP 401 and 403?"` | Uses `lookup_fact`, explains 401 vs 403 | **Passed** (`lookup_fact`) |
| `structured` — obscure 18th-century village history | Honest offline-mode notice (no `"42"`) | **Passed** |
| `verifier` — unsupported answer `"999999"` | `pass: False` | **Passed** (`False`) |
| `benchmark` (20 × 3) | `0.9 / 0.95 / 1.0` | **Passed** |
| `GET /api/v1/runs/{id}/traces` | Persisted events in Neon | **Passed** (`5` events) |
| Vercel runtime error logs (30m window) | `0` errors | **Clean** |

---

## 10. Containerization & CI/CD Pipeline

### 10.1 Docker Images
- **`topic3-reasoning-assessment-backend:latest`** (`348 MB`) — Multi-stage `python:3.11-slim`, `/opt/venv`, non-root `appuser`, `/api/v1/health` healthcheck, runs `alembic upgrade head && exec uvicorn`.
- **`topic3-reasoning-assessment-frontend:latest`** (`73.8 MB`) — Multi-stage `node:20-alpine` (`npm ci` + `tsc && vite build` with `VITE_API_BASE_URL=/`) → `nginx:1.27-alpine` with SPA fallback, `/api/` reverse proxy, `/healthz`, `server_tokens off`, and security headers.
- **`postgres:16-alpine`** — Persistent `pgdata` volume with `pg_isready` healthcheck.

### 10.2 Single GitHub Actions Workflow (`.github/workflows/ci-cd.yml`)
```mermaid
flowchart LR
    S["secret-hygiene"] --> D["docker-build-and-smoke"]
    B["backend-ci (SQLite + PG16 + pytest + CLI)"] --> D
    F["frontend-ci (npm ci + tsc + vite build)"] --> D
    D --> P["publish (GHCR: sha-7, branch, semver, latest)"]
    P --> ST["deploy-staging (env: staging)"]
    ST --> PR["deploy-production (env: production)"]
```

### Verified Pipeline Runs
| Run ID | Commit | Result | Duration | Notes |
| :--- | :--- | :---: | :---: | :--- |
| [52251835767](https://github.com/pavan2002-veeraveni/Reasoning-/actions/runs/52251835767) | `c9edad9` | `5/5` ✓ | `3m29s` | Initial CI/CD + GHCR publish |
| [52252723294](https://github.com/pavan2002-veeraveni/Reasoning-/actions/runs/52252723294) | `6b9376e` | `6/7` ✓ | `2m4s` | Staging added; prod gated to tags |
| [52253557080](https://github.com/pavan2002-veeraveni/Reasoning-/actions/runs/52253557080) | `33ca6ca` | `7/7` ✓ | `2m34s` | Enabled `deploy-production` on `main` |
| [52254967873](https://github.com/pavan2002-veeraveni/Reasoning-/actions/runs/52254967873) | `ae7b435` | `7/7` ✓ | `3m12s` | RBAC migration + auth smoke checks |
| [52256519097](https://github.com/pavan2002-veeraveni/Reasoning-/actions/runs/52256519097) | `113f06a` | `7/7` ✓ | — | Quality audit & security hardening |

Published GHCR packages:
- `ghcr.io/pavan2002-veeraveni/reasoning--backend`
- `ghcr.io/pavan2002-veeraveni/reasoning--frontend`

---

## 11. Issues Found, Root Causes & Fixes

| # | Issue Discovered | Root Cause | Resolution |
| :---: | :--- | :--- | :--- |
| 1 | `tsc` failed with `TS2339: Property 'env' does not exist on type 'ImportMeta'` | Missing Vite client type declarations | Added `frontend/src/vite-env.d.ts` |
| 2 | `tsc` crawled unrelated parent `C:/Users/chinn/node_modules/@types` | Unscoped `typeRoots` in `tsconfig.json` | Set `"typeRoots": ["./node_modules/@types"]` |
| 3 | `alembic upgrade head` failed with `ModuleNotFoundError: No module named 'app'` | Current working directory absent from `sys.path` | Added `prepend_sys_path = .` to `backend/alembic.ini` |
| 4 | `alembic/env.py` `fileConfig()` threw `KeyError: 'qualname'` | Missing `qualname` on logger sections | Added `qualname = sqlalchemy.engine` and `qualname = alembic` |
| 5 | `deploy-production` skipped on `main` pushes | Condition restricted to `v*` tags / `workflow_dispatch` | Included `github.ref == 'refs/heads/main'` |
| 6 | Timeout could block on hung provider thread | `with ThreadPoolExecutor` calls `shutdown(wait=True)` | Explicit `pool.shutdown(wait=False, cancel_futures=True)` in `finally` |
| 7 | ReAct `limit_reached` rendered `6 / undefined steps` | `StepLimitReachedError.details` omitted `max_steps` | Added `mode`, `termination`, `max_steps`, `latency_ms` |
| 8 | `PUT /config` allowed enabling `openai` without key | Missing server-side key check | Returns `400 openai_key_missing` |
| 9 | Remote deploy `.env` omitted `AUTH_SECRET_KEY` / `SEED_DEMO_USERS` | Added after initial staging/prod job draft | Required `STAGING_AUTH_SECRET_KEY` / `PROD_AUTH_SECRET_KEY`, prod defaults `SEED_DEMO_USERS=false` |
| 10 | Non-math offline queries returned `"42"` / ReAct ran `"14 * 9"` | Minimal fake fallback | Expanded `lookup_fact` knowledge base + honest offline guidance |

---

## 12. Known Limitations & Future Roadmap

- **Open-ended live LLM answers:** Enable `OPENAI_API_KEY` + `MODEL_PROVIDER=openai` on Vercel or Docker to answer arbitrary real-world questions beyond the offline knowledge table.
- **Auth rate limiting / lockout:** Add IP/account rate limiting on `/api/v1/auth/login` before high-traffic public use.
- **Observability drains:** Connect Vercel log drains or Sentry for persistent error tracking (Hobby retains 1 hour of runtime logs).
- **Durable queue for self-hosted scaling:** Replace the in-process `ThreadPoolExecutor` with Redis/RQ or Celery for multi-replica Docker deployments.
- **GitHub Actions Node 24 bump:** Upgrade `actions/checkout`, `actions/setup-node`, and `actions/setup-python` to clear the non-blocking Node 20 deprecation notice.
- **Streaming traces:** Replace `800ms` HTTP polling with Server-Sent Events (SSE) for live trace streaming.

---

## 13. Revision History

| Commit | Summary |
| :--- | :--- |
| `c9edad9` | Initial full-stack Topic 3 app, hardened Dockerfiles, single CI/CD workflow, docs, and traces |
| `6b9376e` | Added `docker-compose.deploy.yml`, `staging` and `production` jobs, and rollback support |
| `33ca6ca` | Enabled `deploy-production` after `deploy-staging` on `main` pushes |
| `ae7b435` | Added RBAC login (`admin`, `assessor`, `viewer`), migration `0002_users_rbac`, and role-gated UI |
| `113f06a` | Quality audit fixes (non-blocking timeout, `openai` guard, CI auth secrets, UI upgrades, doc sync) |
| `a361355` | Configured Vercel Services (`frontend` + `backend`) with Neon Postgres and serverless execution |
| `e8d3fe5` | Expanded offline informational QA knowledge base, ReAct `lookup_fact` routing, and UI prompt chips |
