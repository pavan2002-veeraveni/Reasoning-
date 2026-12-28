# Topic 3 — Implement Reasoning in Code (Full-Stack Assessment Console)

A local-first, full-stack assessment application implementing the five Topic 3 reasoning workflows—**Structured Reasoning Summary (CoT)**, **Self-Consistency (n=5, T=0.8)**, **ReAct with Allowlisted Tools**, **Second-Call Verifier**, and **20-Item Benchmark**—with shared backend guardrails, persistent PostgreSQL/SQLite storage, sanitized structured JSON traces, and a React + TypeScript console.

## Architecture

```text
Browser (React + TypeScript + Vite)
  | JSON over HTTP (polling for queued/running jobs)
  v
FastAPI Backend (/api/v1/*)
  |--> Request & Cap Validation (Pydantic + Settings)
  |--> Bounded In-Process Worker (ThreadPoolExecutor)
  |--> Task Modules: structured | consistency | react | verifier | benchmark
  |      +--> Allowlisted Tools (AST calculator, bounded fixture lookup)
  |--> GuardedProviderClient (token budget, timeout, capped exponential retry, schema quarantine)
  |      +--> DeterministicFakeProvider (offline default) | OpenAIProvider (server env key only)
  |--> SQLAlchemy 2 + Alembic --> PostgreSQL (or SQLite for local dev/tests)
  +--> TraceRecorder (sanitized JSON events, secret redaction, SHA-256 prompt metadata)
```

## Prerequisites

- Python 3.11+
- Node.js 18+ (20+ recommended)
- Optional: PostgreSQL 16 (or Docker Compose) for production-like persistence; SQLite works out of the box for local development.

## Setup & Migrations

### 1. Environment Configuration
```bash
cp .env.example .env
# Edit .env if you want to switch MODEL_PROVIDER=openai and supply OPENAI_API_KEY
```

### 2. Backend Setup & Database Migration
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
# Opens at http://localhost:5173
```

### Role-Based Login (RBAC)
Seeded local/demo accounts (disable in production with `SEED_DEMO_USERS=false` and set a strong `AUTH_SECRET_KEY`):
- **Admin:** `admin@example.com` / `Admin@1234` (all tasks, benchmark, provider config, user management)
- **Assessor:** `assessor@example.com` / `Assessor@1234` (reasoning tasks & own runs)
- **Viewer:** `viewer@example.com` / `Viewer@1234` (read-only runs & traces)

### Documentation
See [docs/README.md](docs/README.md) for System Design, Implementation, API Design, Database Schema, Security & Guardrails, and Deployment & CI/CD guides.

### Optional: Docker Compose (PostgreSQL + Backend + Frontend)
```bash
docker compose up --build
```

## Running Each of the 5 Tasks via CLI

From `backend/` (uses `MODEL_PROVIDER=fake` by default; pass `--provider openai` when `OPENAI_API_KEY` is set):

```bash
# Task 1 — Structured Reasoning Summary
python -m cli.run_task structured --question "What is 17 * 23 + 9?"

# Task 2 — Self-Consistency (n=5, temperature=0.8, full vote spread)
python -m cli.run_task consistency --question "What is 17 * 23 + 9?" --samples 5 --temperature 0.8

# Task 3 — ReAct (Allowlisted AST calculator / fixture lookup + step cap)
python -m cli.run_task react --question "Compute 14 * 9 using the calculator." --max-steps 6

# Task 4 — Verifier (Distinct second model call checking step-to-answer support)
python -m cli.run_task verifier --question "What is 17 * 23 + 9?"

# Task 5 — Benchmark (20 fixed arithmetic/logic items across plain, structured, consistency)
python -m cli.run_task benchmark --limit 20
```

## Running Offline Automated Tests

All tests run offline without a network call or API key using `DeterministicFakeProvider`:

```bash
cd backend
pytest -v
```

Secret hygiene check:
```bash
grep -rnE "sk-(?!replace)[A-Za-z0-9]{20,}" backend/app frontend/src || echo "No secrets found."
```

## Observed Benchmark Output (Deterministic Fake Provider)

| Mode | Correct / Total | Accuracy | Failures | Mean Latency (ms) | Median Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `plain` | 18 / 20 | 90.0% | 0 | 2.09 | 2.09 |
| `structured` | 19 / 20 | 95.0% | 0 | 2.03 | 2.12 |
| `consistency` | 20 / 20 | 100.0% | 0 | 10.16 | 10.27 |

*(Note: Live OpenAI model runs are variable and labeled `live_model_variable` in results and traces.)*

## Committed Trace Evidence

Five sanitized JSON traces are included in `traces/`:
- `traces/trace_01_structured_and_verifier.json` — Structured reasoning summary + second-call verifier pass verdict.
- `traces/trace_02_self_consistency_vote_spread.json` — 5-sample self-consistency run at `T=0.8` with vote spread (`400: 4, 401: 1`).
- `traces/trace_03_react_tool_execution.json` — ReAct loop invoking the allowlisted AST calculator and terminating on `finish`.
- `traces/trace_04_guardrail_failures.json` — Observable evidence of timeout firing, exponential retry backoff, token budget rejection, malformed JSON quarantine, and ReAct step-limit termination.
- `traces/trace_05_benchmark_20_items.json` — Full 20-item × 3-mode benchmark summary and sample trace events.

## Known Limitations

- **In-process background worker:** Long-running benchmark jobs execute in a bounded `ThreadPoolExecutor` inside the FastAPI process. If the server restarts mid-run, queued/running jobs are not automatically resumed. For multi-worker production deployments, replace with a durable job queue.
- **Verifier scope:** The verifier checks whether the proposed answer follows from the supplied concise steps; it cannot guarantee universal factual truth.
- **Submission deliverables:** Recording the Loom/YouTube demo video and pushing to a public GitHub repository are manual external steps for the author (see `DEMO_SCRIPT.md`).

## Reflection (~300 words)

Implementing reasoning techniques as testable software rather than ad-hoc prompt experiments highlights how much reliability depends on surrounding infrastructure. Raw model outputs are inherently untrusted: without strict schema validation, malformed JSON or missing keys silently corrupt downstream aggregation. Placing a shared `GuardedProviderClient` between all five task modules and the model adapter ensured that every call—whether a single structured response, five self-consistency samples, a multi-step ReAct loop, or a 20-item benchmark—uniformly enforces token budgets, per-call timeouts, capped exponential retries on transient errors, and immediate quarantine of invalid outputs.

Separating the five algorithms from HTTP routes and persistence made offline testing straightforward. By coding against a `ModelProvider` protocol and injecting a `DeterministicFakeProvider`, we can deterministically verify both happy paths and failure modes (timeouts, transient rate limits, tie-breaking in majority voting, and infinite ReAct loops hitting the hard step cap) without spending API credits or introducing flakiness.

Each reasoning pattern introduces a clear accuracy-versus-latency tradeoff. Plain prompting is fastest but most brittle on multi-step arithmetic and logic traps. Structured reasoning summaries make intermediate steps inspectable and machine-readable, while self-consistency at temperature 0.8 improves robustness through majority voting at roughly 5x the latency and token cost. ReAct grounds arithmetic in deterministic allowlisted tools (an AST-based calculator and bounded fixture lookup), eliminating hallucinated math while strictly preventing arbitrary code execution. Finally, the second-call verifier adds an explicit consistency gate, though it is important to frame its output accurately: it checks logical support from the supplied steps, not absolute ground truth.

Future improvements would include persistent job queueing for multi-instance scaling, streaming Server-Sent Events (SSE) for real-time trace updates, and automated cost tracking per run.
