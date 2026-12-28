# Implementation Guide

This document details how each backend module, reasoning algorithm, guardrail, tool, and frontend view is implemented.

---

## 1. Repository Layout

```text
topic3-reasoning-assessment/
├── .github/workflows/ci-cd.yml   # Single end-to-end CI/CD pipeline
├── docker-compose.yml            # PostgreSQL 16 + FastAPI + Nginx stack
├── .env.example                  # Server-side configuration template
├── DEMO_SCRIPT.md                # Walkthrough script for recorded demo
├── traces/                       # 5 committed sanitized JSON trace artifacts
├── docs/                         # Architecture, API, DB, security, and ops docs
├── backend/
│   ├── Dockerfile                # Multi-stage python:3.11-slim (non-root appuser)
│   ├── .dockerignore
│   ├── alembic.ini               # Migration config (prepend_sys_path = .)
│   ├── alembic/                  # env.py & versions/0001_initial_schema.py
│   ├── requirements.txt
│   ├── cli/run_task.py           # CLI entry point for all 5 tasks
│   ├── tests/                    # 20 offline pytest unit & integration tests
│   └── app/
│       ├── main.py               # FastAPI app + CORS middleware
│       ├── config.py             # Immutable Settings dataclass (env-driven)
│       ├── errors.py             # Typed AssessmentError hierarchy
│       ├── api/routes.py         # /api/v1/* endpoints
│       ├── db/                   # database.py, models.py, repository.py
│       ├── providers/            # base.py, guarded.py, fake_provider.py, openai_provider.py
│       ├── schemas/              # api.py & reasoning.py (strict Pydantic v2)
│       ├── services/runner.py    # Validation, sync/async execution orchestration
│       ├── tasks/                # structured, consistency, react, verifier, benchmark, benchmark_data
│       ├── tools/allowlist.py    # AST calculator & read-only fixture lookup
│       └── tracing/tracer.py     # TraceRecorder, redaction, SHA-256 prompt metadata
└── frontend/
    ├── Dockerfile                # Multi-stage node:20-alpine -> nginx:1.27-alpine
    ├── .dockerignore
    ├── nginx.conf                # Reverse proxy (/api/) + SPA fallback + headers
    ├── tsconfig.json             # Strict TS with project-local typeRoots
    └── src/
        ├── vite-env.d.ts         # Vite ImportMeta env types
        ├── api/client.ts         # Typed fetch wrapper for /api/v1/*
        ├── types/api.ts          # Shared TypeScript interfaces
        ├── App.tsx               # Workbench, filters, polling inspector, provider toggle
        └── components/           # ResultViewer, StatusBadge, TraceTimeline
```

---

## 2. Backend Core Modules

### 2.1 Configuration (`backend/app/config.py`)
`Settings` is a frozen dataclass loaded via `get_settings()` from environment variables:
- Defaults to SQLite (`sqlite:///./reasoning_assessment.db`) and `MODEL_PROVIDER=fake`.
- `openai_api_key_configured` returns `False` when unset or still equal to the placeholder prefix `sk-replace`.
- `get_openai_api_key()` reads `OPENAI_API_KEY` only on the server at runtime; it is never serialized to HTTP responses or frontend code.

### 2.2 Error Hierarchy (`backend/app/errors.py`)
Every domain failure subclasses `AssessmentError` with three explicit attributes: `error_code`, `run_status`, and `http_status`.

| Exception Class | `error_code` | `run_status` | `http_status` |
| :--- | :--- | :--- | :--- |
| `ValidationBudgetError` | `budget_rejected` | `failed` | `422` |
| `ProviderTimeoutError` | `provider_timeout` | `timed_out` | `504` |
| `TransientProviderError` | `transient_provider_error` | `failed` | `503` |
| `ProviderClientError` | `provider_client_error` | `failed` | `502` |
| `OutputValidationError` | `invalid_model_output` | `failed` | `502` |
| `StepLimitReachedError` | `step_limit_reached` | `limit_reached` | `200` |
| `ToolNotAllowedError` | `tool_not_allowed` | `failed` | `400` |

### 2.3 Guarded Model Client (`backend/app/providers/guarded.py`)
`GuardedProviderClient` wraps every `ModelProvider` and enforces four gates in order:

1. **Pre-call token budget check:** Estimates input tokens as `max(1, (total_chars + 3) // 4)` and adds `options.max_output_tokens`. If the sum exceeds `settings.max_token_budget`, emits `budget_rejected` and raises `ValidationBudgetError`.
2. **Per-call timeout:** Executes `provider.generate(...)` inside a single-worker `ThreadPoolExecutor` with `fut.result(timeout=effective_timeout)` where `effective_timeout = min(options.timeout_seconds, self.timeout_seconds)`.
3. **Capped exponential backoff retry:** Retries `FuturesTimeout` and `TransientProviderError` up to `self.max_retries` times using `backoff = base_backoff_seconds * 2 ** (attempt - 1)` (default base `0.15s`). `ProviderClientError` (e.g., 400 Bad Request) fails immediately without retry.
4. **Strict JSON & schema quarantine (`call_validated`):** Parses JSON and validates via Pydantic (`extra="forbid"`). Any `JSONDecodeError` or `ValidationError` emits `output_quarantined` and raises `OutputValidationError`.

### 2.4 Model Providers
- **`DeterministicFakeProvider`** (`backend/app/providers/fake_provider.py`): Offline, repeatable provider covering arithmetic expressions (via `safe_calculate`), all 20 benchmark items, controlled `consistency` vote spread, multi-step `react` tool calls, `verifier` checks, and injectable fault flags (`fail_times_transient`, `sleep_seconds`, `force_malformed_json`, `force_invalid_schema`, `force_client_error`, `force_react_loop_forever`, `force_tie`).
- **`OpenAIProvider`** (`backend/app/providers/openai_provider.py`): Thin wrapper around OpenAI Chat Completions with `response_format={"type": "json_object"}` when `json_mode=True`. Maps SDK exceptions cleanly to `ProviderTimeoutError`, `TransientProviderError`, and `ProviderClientError`.

---

## 3. Reasoning Task Implementations

All five task modules live in `backend/app/tasks/` and rely strictly on `GuardedProviderClient.call_validated`.

### Task 1 — Structured Reasoning Summary (`structured.py`)
- Uses `STRUCTURED_SYSTEM_PROMPT` demanding `{"reasoning_steps": [...], "answer": "..."}`.
- Validates output with `StructuredReasoningOutput` (`1..12` non-empty steps of `<= 400` chars, non-empty answer `<= 300` chars, `extra="forbid"`).
- Default `temperature=0.0`. Returns `answer`, `reasoning_steps`, `validation_status`, `latency_ms`, `model`, and `token_usage`.

### Task 2 — Self-Consistency (`consistency.py`)
- Calls the structured prompt `samples` times (default `5`, capped at `max_samples=10`) at `temperature=0.8`.
- Normalizes answers via `normalize_answer()` (lowercase, strips `$` and `,`, collapses whitespace, converts trailing `.0+` integers like `42.0` → `42`).
- Quarantines individual invalid samples without aborting unless all samples fail (`valid_count == 0`).
- **Tie-breaking policy (`lexicographical_normalized_answer`):** Ranks candidates by `(-vote_count, normalized_answer)`. Reports `vote_spread`, `confidence = winner_votes / valid_count`, `is_tie`, `tied_answers`, and per-sample records.

### Task 3 — ReAct with Allowlisted Tools (`react.py`)
- Runs up to `min(max_steps, settings.max_react_steps)` iterations (default `6`, hard cap `8`).
- Validates each turn against `ReActStepOutput` (`thought`, `action` ∈ `{"calculator", "lookup_fact", "finish"}`, `action_input`).
- Executes tool calls via `execute_allowlisted_tool()` in `backend/app/tools/allowlist.py`:
  - `calculator`: parses arithmetic expressions (`1..120` chars) with `ast.parse(..., mode="eval")` and evaluates only allowlisted AST nodes (`+`, `-`, `*`, `/`, `//`, `%`, `**` with `|exp| <= 12`, unary `+`/`-`). Zero `eval`/`exec`.
  - `lookup_fact`: read-only lookup across 8 fixture constants (`speed_of_light_km_s`, `water_boiling_point_c`, `seconds_per_hour`, `minutes_per_day`, `days_in_leap_year`, `pi_approx`, `earth_gravity_m_s2`, `kilometers_per_mile`).
- Terminates cleanly on `action == "finish"` or raises `StepLimitReachedError` (`run_status="limit_reached"`, preserving trajectory in `result_json`).

### Task 4 — Second-Call Verifier (`verifier.py`)
- If `proposed_steps` or `proposed_answer` are omitted, first calls `run_structured(...)` to generate a candidate (`generated_candidate=True`).
- Always performs a **distinct second model call** with `VERIFIER_SYSTEM_PROMPT` and `VerifierOutput` (`pass` aliased to `pass_check`, plus `reason`).
- Explicitly includes a scope disclaimer: verifies logical support between supplied steps and proposed answer, not universal factual truth.

### Task 5 — 20-Item Benchmark (`benchmark.py`, `benchmark_data.py`)
- Evaluates `BENCHMARK_ITEMS` (`B01`–`B20` across arithmetic, logic, geometry, algebra, probability) under three modes: `plain`, `structured`, and `consistency`.
- Records per-item correctness, failures, accuracy, mean latency, and median latency.
- Labels results `deterministic_fake_provider` vs `live_model_variable`.

---

## 4. Runner & Tracing

### Run Orchestration (`backend/app/services/runner.py`)
- `submit_run()` validates request caps (`validate_request_caps`), persists a `queued` run record with `prompt_metadata(question)`, and either executes inline (`run_sync=True`) or submits `execute_run_job` to `_WORKER_POOL` (`ThreadPoolExecutor(max_workers=4)`).
- `execute_run_job()` loads `ProviderConfig` (id=1), constructs the provider (unless `provider_override` is passed by tests), creates a `TraceRecorder` backed by `repo.add_trace_event`, dispatches to the task module, and guarantees DB session closure in `finally`.

### Structured Trace Events (`backend/app/tracing/tracer.py`)
- Emits monotonically sequenced events (`sequence = 1, 2, ...`) correlated by `run_id` and per-call `call_id`.
- Key event types: `run_started`, `budget_rejected`, `model_call_started`, `model_call_succeeded`, `model_call_timeout`, `model_call_transient_error`, `model_call_client_error`, `model_call_retry_scheduled`, `output_validated`, `output_quarantined`, `consistency_vote_summary`, `react_thought_action`, `react_observation`, `react_finished`, `react_step_limit_reached`, `verifier_verdict`, `benchmark_completed`, `run_succeeded`.
- All payloads pass through `sanitize_payload()` before persistence.

---

## 5. Frontend Implementation

- **`frontend/src/api/client.ts`:** Computes `API_BASE` from `import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"` and strips any trailing slash. Setting `VITE_API_BASE_URL=/` in Docker builds resolves `API_BASE` to `""`, so requests go to `/api/v1/*` on the same origin via Nginx.
- **`frontend/src/App.tsx`:**
  - Loads provider config on mount and allows switching between `fake` and `openai` (disabled unless `openai_api_key_configured` is true).
  - Dynamically renders relevant controls per task (`samples`/`temperature` for `consistency` & `benchmark`, `max_steps` for `react`, `benchmark_limit` for `benchmark`).
  - Polls active `queued`/`running` runs every `800ms` until a terminal status is reached.
- **Components:** `ResultViewer` (mode-specific result rendering), `StatusBadge` (status chips), `TraceTimeline` (chronological sanitized event viewer).

---

## 6. CLI Usage (`backend/cli/run_task.py`)

Run any task from `backend/`:

```bash
python -m cli.run_task structured --question "What is 17 * 23 + 9?"
python -m cli.run_task consistency --question "What is 17 * 23 + 9?" --samples 5 --temperature 0.8
python -m cli.run_task react --question "Compute 14 * 9 using the calculator." --max-steps 6
python -m cli.run_task verifier --question "What is 17 * 23 + 9?"
python -m cli.run_task benchmark --limit 20
```

Pass `--provider openai` when `OPENAI_API_KEY` is configured in the environment.

---

## 7. Automated Testing (`backend/tests/`)

All 20 offline tests use `DeterministicFakeProvider` with isolated SQLite fixtures (`conftest.py`):
- `test_structured.py` — schema validation and structured result contract
- `test_consistency.py` — majority vote spread, normalization, deterministic tie-breaking
- `test_react.py` — AST calculator, fixture lookup, disallowed tool error, step-limit termination
- `test_verifier.py` — second-call pass/fail verdicts and candidate generation
- `test_guardrails.py` — budget rejection, timeout firing, exponential retry backoff, malformed JSON/schema quarantine, client error no-retry
- `test_benchmark.py` — 20-item multi-mode benchmark execution and metrics
- `test_api.py` — FastAPI route contracts, validation errors, run lifecycle, trace retrieval, deletion

Run locally:
```bash
cd backend
pytest -v
```
