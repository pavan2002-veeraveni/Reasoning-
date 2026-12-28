# System Design

## 1. Purpose & Scope

The **Topic 3 — Reasoning in Code Assessment Console** is a local-first, full-stack web and CLI application that implements five structured LLM reasoning workflows behind shared reliability guardrails, persistent relational storage, and sanitized structured JSON tracing:

1. **Structured Reasoning Summary** (`structured`) — strict JSON reasoning steps + final answer.
2. **Self-Consistency** (`consistency`) — multi-sample generation (`n=5, T=0.8` default) with normalized majority voting and deterministic tie-breaking.
3. **ReAct** (`react`) — iterative thought/action/observation loop restricted to allowlisted deterministic tools with a hard step cap.
4. **Second-Call Verifier** (`verifier`) — separate verification call judging whether a proposed answer follows from supplied reasoning steps.
5. **Benchmark** (`benchmark`) — 20 fixed arithmetic/logic/geometry/algebra/probability items evaluated across `plain`, `structured`, and `consistency`.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    Browser["Browser (React + TypeScript SPA)"]
    Nginx["Nginx Reverse Proxy (:5173 -> :80)"]
    API["FastAPI Backend (:8000 /api/v1/*)"]
    Worker["In-Process Worker (ThreadPoolExecutor, 4 workers)"]
    Tasks["Task Modules (structured, consistency, react, verifier, benchmark)"]
    Tools["Allowlisted Tools (AST calculator, fixture lookup)"]
    Guard["GuardedProviderClient (budget, timeout, retry, schema validation)"]
    Fake["DeterministicFakeProvider (offline default)"]
    OpenAI["OpenAIProvider (OPENAI_API_KEY env only)"]
    Tracer["TraceRecorder (SHA-256 metadata, secret redaction)"]
    DB[("PostgreSQL 16 (prod/Docker) or SQLite (local/CI)")]

    Browser -->|HTTP JSON + polling| Nginx
    Nginx -->|Static dist/ & SPA fallback| Browser
    Nginx -->|/api/* proxy| API
    API -->|Validate & create queued run| DB
    API -->|Submit async job| Worker
    Worker --> Tasks
    Tasks --> Tools
    Tasks --> Guard
    Guard --> Fake
    Guard --> OpenAI
    Guard --> Tracer
    Tasks --> Tracer
    Tracer -->|Persist trace_events| DB
    Worker -->|Persist result & status| DB
```

---

## 3. Component Responsibilities

| Layer | Directory / File | Responsibility |
| :--- | :--- | :--- |
| **Reverse Proxy & UI Host** | `frontend/nginx.conf`, `frontend/Dockerfile` | Serves built Vite static bundle, handles SPA fallback, adds security headers, proxies `/api/` to `backend:8000`. |
| **Frontend Console** | `frontend/src/` | Task launch form, provider toggle (`fake`/`openai`), run history with task/status filtering, polling inspector, sanitized trace timeline. |
| **HTTP API Layer** | `backend/app/main.py`, `backend/app/api/routes.py` | FastAPI app with CORS for local Vite dev, Pydantic request/response validation, `/api/v1/*` routes, typed error translation. |
| **Orchestration Service** | `backend/app/services/runner.py` | Hard cap checks, run creation, sync/async dispatch to bounded `ThreadPoolExecutor(max_workers=4)`, status transitions, error capture. |
| **Task Modules** | `backend/app/tasks/*.py` | Pure reasoning algorithms decoupled from HTTP and database concerns; accept a `GuardedProviderClient`. |
| **Safety & Guardrails** | `backend/app/providers/guarded.py`, `backend/app/tools/allowlist.py` | Pre-call token budget checks, per-call timeouts, capped exponential retries, strict JSON/Pydantic quarantine, AST-only calculator. |
| **Model Adapters** | `backend/app/providers/*.py` | `ModelProvider` protocol implemented by `DeterministicFakeProvider` (offline) and `OpenAIProvider` (live API). |
| **Tracing & Hygiene** | `backend/app/tracing/tracer.py` | Sequence-numbered structured JSON events, regex/key-based secret redaction, truncation, SHA-256 prompt metadata. |
| **Persistence** | `backend/app/db/*.py`, `backend/alembic/` | SQLAlchemy 2 ORM models, repository pattern, Alembic schema migrations supporting PostgreSQL 16 and SQLite. |
| **CLI Runner** | `backend/cli/run_task.py` | Offline/live command-line harness executing each task directly without starting the HTTP server. |

---

## 4. Async Run Execution Flow

```mermaid
sequenceDiagram
    participant U as Browser UI
    participant N as Nginx
    participant A as FastAPI (/api/v1)
    participant DB as PostgreSQL / SQLite
    participant W as Worker ThreadPool
    participant G as GuardedProviderClient
    participant P as ModelProvider

    U->>N: POST /api/v1/runs (run_sync: false)
    N->>A: Forward request
    A->>A: Validate Pydantic schema & hard caps
    A->>DB: Insert run (status="queued", prompt SHA-256 metadata)
    A->>W: Submit execute_run_job(run_id, req)
    A-->>U: 202 Accepted (RunResponse: queued)

    W->>DB: Update status="running", started_at
    W->>G: Call task module (structured / consistency / react / verifier / benchmark)
    loop Per model call (with retries on transient/timeout)
        G->>G: Check projected token budget
        G->>P: generate(messages, options) with timeout
        P-->>G: ProviderResponse
        G->>G: Parse JSON & validate Pydantic schema
        G->>DB: Insert sanitized trace_event
    end
    W->>DB: Update status="succeeded" (or failed / timed_out / limit_reached), result_json

    loop Every 800ms while queued/running
        U->>N: GET /api/v1/runs/{id} & /traces
        N->>A: Forward
        A->>DB: Query run + ordered trace_events
        A-->>U: Current status, result, and traces
    end
```

---

## 5. Run Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> queued: POST /api/v1/runs (accepted)
    queued --> running: Worker begins execution
    running --> succeeded: Task completes & validates
    running --> limit_reached: ReAct hits max_steps cap
    running --> timed_out: Provider timeout after retries
    running --> failed: Budget, validation, client, tool, or unexpected error
```

---

## 6. Deployment Topology

| Environment | Database | Frontend | Backend | Provider Default |
| :--- | :--- | :--- | :--- | :--- |
| **Local Development** | SQLite (`reasoning_assessment.db`) | Vite dev server (`:5173`) calling `:8000` | `uvicorn --reload` (`:8000`) | `fake` |
| **Docker Compose** | PostgreSQL 16 (`pgdata` volume, `:5432`) | Nginx (`:5173 -> :80`) proxying `/api/` | Non-root FastAPI (`:8000`) running `alembic upgrade head` | `fake` (override via env) |
| **CI/CD (GitHub Actions)** | SQLite + PostgreSQL 16 service container | `tsc && vite build` + Docker Nginx image | `pytest` + CLI + Docker FastAPI image | `fake` |

---

## 7. Key Architectural Decisions & Trade-offs

1. **In-process `ThreadPoolExecutor` over external queue (MVP scope):** Keeps local setup zero-dependency (no Redis/Celery needed). *Trade-off:* queued/running jobs are lost if the backend process restarts mid-run.
2. **Protocol-based `ModelProvider` abstraction:** Decouples task logic from OpenAI SDK details, enabling 100% deterministic offline tests, CI, and reproducible benchmarks.
3. **Single-origin Nginx proxy in Docker:** Building the frontend with `VITE_API_BASE_URL=/` routes `/api/` through Nginx, eliminating CORS friction while still exposing `:8000` for direct API debugging/Swagger UI.
4. **Metadata-only prompt persistence on runs:** `runs.input_metadata` stores SHA-256 hash prefix, char length, and estimated tokens instead of raw user prompts to minimize sensitive data exposure.
5. **Typed domain exceptions (`AssessmentError`):** Centralizes mapping between error codes, HTTP status codes, and terminal `run_status` values.

---

## 8. Known Limitations & Future Evolution

- **Durable job queue:** Replace `_WORKER_POOL` with Redis/RQ, Celery, or PostgreSQL-backed jobs for multi-replica deployments and crash recovery.
- **Live streaming traces:** Replace 800 ms HTTP polling with Server-Sent Events (SSE) for lower overhead during long benchmarks.
- **Authentication & multi-tenancy:** Currently designed as a single-user local assessment console without user auth or per-tenant isolation.
- **Verifier scope:** Checks logical step-to-answer consistency only; does not establish external factual truth.
- **Cost accounting:** Tracks token usage per call; dollar cost estimation per model can be layered onto `trace_events`.
