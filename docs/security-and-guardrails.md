# Security & Guardrails

This application treats **all LLM outputs and user inputs as untrusted**. Safety and cost controls are enforced centrally on the backend and reinforced in container/proxy configuration.

---

## 1. Hard Guardrail Caps (`backend/app/config.py`)

| Setting / Env Var | Default | Where Enforced | Failure Behavior |
| :--- | :---: | :--- | :--- |
| `MAX_INPUT_CHARS` | `2000` | `RunCreateRequest` & `validate_request_caps` | `422` (`budget_rejected`) |
| `MAX_TOKEN_BUDGET` | `4096` | `GuardedProviderClient.call_raw` | Emits `budget_rejected`, raises `ValidationBudgetError` (`422`) |
| `MAX_OUTPUT_TOKENS` | `512` | `validate_request_caps` & `CallOptions` | `422` (`budget_rejected`) |
| `MAX_SAMPLES` | `10` | `RunCreateRequest` & `validate_request_caps` | `422` (`budget_rejected`) |
| `MAX_REACT_STEPS` | `8` | `validate_request_caps` & `run_react` | Terminates with `status="limit_reached"` (`step_limit_reached`) |
| `MAX_RETRIES` | `3` | `GuardedProviderClient` (clamped) | Stops retrying, raises `ProviderTimeoutError` or `TransientProviderError` |
| `CALL_TIMEOUT_SECONDS` | `15.0` | `GuardedProviderClient` (clamped) | Emits `model_call_timeout`, retries or marks `timed_out` |
| `MAX_BENCHMARK_CONCURRENCY` | `4` | Config cap | Bounded execution resource ceiling |

---

## 2. Output Quarantine & Schema Validation

Every model output used by a task passes through `GuardedProviderClient.call_validated()`:
1. Rejects non-JSON strings with `output_quarantined` (`reason="invalid_json"`).
2. Validates against strict Pydantic v2 models (`ConfigDict(extra="forbid")`):
   - `StructuredReasoningOutput`
   - `ReActStepOutput`
   - `VerifierOutput`
   - `PlainAnswerOutput`
3. Invalid responses are quarantined (`output_quarantined` with error summary, capped at 5 error messages and 120-char raw preview) and never silently passed downstream.
4. In `consistency`, a single invalid sample is recorded as `"status": "invalid"` and excluded from voting; the run only fails if **all** samples fail validation.

---

## 3. Tool Allowlist & AST Calculator Sandbox (`backend/app/tools/allowlist.py`)

ReAct agents **cannot** execute arbitrary code, shell commands, SQL, or external HTTP requests:
- Only two tools are allowlisted: `calculator` and `lookup_fact`.
- Any unknown action raises `ToolNotAllowedError` (`400`, `tool_not_allowed`).
- **`calculator`** uses `ast.parse(expr, mode="eval")` and walks only allowlisted AST nodes:
  - Literals: `int`, `float`
  - Binary ops: `+`, `-`, `*`, `/`, `//`, `%`, `**`
  - Unary ops: `+`, `-`
  - Hard bounds: expression length `1..120` chars, exponent `|right| <= 12`, explicit division-by-zero check.
  - Attribute access, imports, function calls, comprehensions, and `eval()`/`exec()` are impossible.
- **`lookup_fact`** reads strictly from an immutable 8-key in-memory dictionary.

---

## 4. Secret Hygiene & Privacy-Preserving Tracing

- **Server-side key only:** `OPENAI_API_KEY` is read only inside `Settings.get_openai_api_key()`. It is never stored in `provider_configs`, returned in API responses (only the boolean `openai_api_key_configured`), or exposed in `VITE_*` frontend variables.
- **Automated trace redaction (`backend/app/tracing/tracer.py`):**
  - Regex patterns redact `sk-...`, `Bearer ...`, and `api_key`/`token`/`secret`/`password` assignments.
  - Dict keys containing `api_key`, `secret`, `password`, or `authorization` are replaced with `"[REDACTED]"`.
  - String values longer than `600` chars are truncated; lists are capped at `50` items.
- **Error redaction:** `RunRepository.finish_run()` runs `redact_secrets()` on `error_message` before writing to DB.
- **Prompt metadata hashing:** `runs.input_metadata` and `model_call_started` store only a 16-char SHA-256 hash prefix, `char_length`, and `estimated_tokens` rather than raw prompts.
- **CI secret gate:** The `secret-hygiene` job in `.github/workflows/ci-cd.yml` fails the pipeline if any `sk-[A-Za-z0-9]{20,}` string (excluding `sk-replace`) appears in `backend/app` or `frontend/src`.

---

## 5. Container & Proxy Hardening

- **Backend container (`backend/Dockerfile`):**
  - Multi-stage build separates pip tooling from runtime.
  - Runs as dedicated unprivileged system user `appuser:appgroup`.
  - `exec uvicorn` forwards `SIGTERM` cleanly for graceful shutdown.
  - `.dockerignore` prevents local `.env`, `.db`, `.venv`, and caches from entering the build context.
- **Frontend container (`frontend/Dockerfile` + `frontend/nginx.conf`):**
  - Multi-stage build ships only compiled static assets (`dist/`) into `nginx:1.27-alpine` — no Node.js runtime or source code in production image.
  - `server_tokens off;`, `client_max_body_size 1m;`.
  - Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **Single-origin proxying:** In Docker Compose, `/api/` proxies internally to `http://backend:8000/api/`, minimizing cross-origin exposure.

---

## 6. Authentication & Role-Based Access Control (`backend/app/auth/`)

- **Password hashing:** `hashlib.pbkdf2_hmac("sha256", ..., iterations=260_000)` with 16-byte random salt and constant-time `hmac.compare_digest` verification.
- **Session tokens:** Standard HS256 JWT signed with server-side `AUTH_SECRET_KEY`, checked for algorithm, signature (constant-time), `sub`, `role`, and `exp`.
- **Least-privilege registration:** `POST /api/v1/auth/register` always assigns the read-only `viewer` role; only `admin` can promote users.
- **Role matrix:**
  - `admin`: all 5 tasks (including `benchmark`), view/delete any run, read/write provider config, full `/users` management (self-demotion, self-deactivation, and self-deletion blocked).
  - `assessor`: reasoning tasks (`structured`, `consistency`, `react`, `verifier`), view/delete own runs only, read-only config.
  - `viewer`: read-only access to all runs, traces, and config.
- **Production hardening:** `deploy-production` requires `PROD_AUTH_SECRET_KEY` and defaults `SEED_DEMO_USERS=false`.

## 7. Known Security Limitations

- **No TLS termination in Nginx:** Terminate HTTPS at a reverse proxy/ingress or cloud load balancer in production.
- **No rate limiting / lockout on `/auth/login`:** Add IP/account rate limiting before exposing publicly.
- **In-process worker memory:** Do not set untrusted huge concurrency limits; a durable queue with per-tenant quotas is recommended for multi-user deployments.
