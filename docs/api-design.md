# API Design Reference

All endpoints are served under `/api/v1` by FastAPI (`backend/app/api/routes.py`).

- **Direct backend URL:** `http://localhost:8000` (interactive OpenAPI docs at `/docs`)
- **Via Docker Nginx proxy:** `http://localhost:5173/api/v1/...`
- **Content-Type:** `application/json`
- **Authentication:** HS256 JWT Bearer token (`Authorization: Bearer <token>`) required on all routes except `/health`, `/auth/login`, and `/auth/register`.

---

## 1. Endpoint Summary

| Method | Path | Auth / Permission | Success | Description |
| :--- | :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/health` | Public | `200` | Liveness check, provider & auth metadata |
| `POST` | `/api/v1/auth/login` | Public | `200` | Authenticate email/password → JWT + user profile |
| `POST` | `/api/v1/auth/register` | Public | `201` | Self-register account (always assigned `viewer` role) |
| `GET` | `/api/v1/auth/me` | Authenticated | `200` | Current user profile, `permissions[]`, `allowed_tasks[]` |
| `GET` | `/api/v1/users` | `users:manage` (`admin`) | `200` | List all user accounts |
| `POST` | `/api/v1/users` | `users:manage` (`admin`) | `201` | Provision a user with explicit role |
| `PATCH` | `/api/v1/users/{user_id}` | `users:manage` (`admin`) | `200` | Update name, role, active state, or password |
| `DELETE` | `/api/v1/users/{user_id}` | `users:manage` (`admin`) | `200` | Delete user (self-deletion blocked) |
| `GET` | `/api/v1/config` | `config:read` | `200` | Retrieve persisted provider configuration |
| `PUT` | `/api/v1/config` | `config:write` (`admin`) | `200` | Update provider/model/defaults (rejects `openai` without server key) |
| `POST` | `/api/v1/runs` | `runs:create_reasoning` / `runs:create_benchmark` | `202` | Validate & submit a reasoning or benchmark run |
| `GET` | `/api/v1/runs` | Authenticated | `200` | List runs (`admin`/`viewer`: all; `assessor`: own + legacy) |
| `GET` | `/api/v1/runs/{run_id}` | Owner or `runs:read_all` | `200` | Get a single run's status, settings, and result |
| `GET` | `/api/v1/runs/{run_id}/traces` | Owner or `runs:read_all` | `200` | List ordered sanitized trace events for a run |
| `DELETE` | `/api/v1/runs/{run_id}` | `runs:delete_any` / own `runs:delete_own` | `200` | Delete a run and cascade-delete its trace events |
| `GET` | `/api/v1/benchmark/items` | Authenticated | `200` | Return the 20 fixed benchmark items |

---

## 2. Health & Configuration

### `GET /api/v1/health`
Response (`200 OK`):
```json
{
  "status": "ok",
  "provider_default": "fake",
  "openai_api_key_configured": false
}
```

### `GET /api/v1/config`
Response (`200 OK`):
```json
{
  "provider_name": "fake",
  "model_name": "gpt-4o-mini",
  "default_timeout_seconds": 15.0,
  "default_max_retries": 3,
  "openai_api_key_configured": false,
  "updated_at": "2026-12-28T07:35:00.640496Z"
}
```

### `PUT /api/v1/config`
Request body (`extra="forbid"`):
```json
{
  "provider_name": "fake",
  "model_name": "gpt-4o-mini",
  "default_timeout_seconds": 15.0,
  "default_max_retries": 3
}
```
Validation rules:
- `provider_name`: `"fake" | "openai"`
- `model_name`: `1..64` chars
- `default_timeout_seconds`: `> 0.1` and `<= 60.0`
- `default_max_retries`: `0..5`

---

## 3. Runs

### `POST /api/v1/runs`
Submits an assessment task. By default runs asynchronously on the in-process `ThreadPoolExecutor` (`run_sync: false`) and returns `202 Accepted` immediately.

Request body (`RunCreateRequest`, `extra="forbid"`):
| Field | Type | Default | Constraints | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `task_type` | `string` | *required* | `"structured" \| "consistency" \| "react" \| "verifier" \| "benchmark"` | Task to execute |
| `question` | `string \| null` | `null` | max `2000` chars, non-blank | Required for all tasks except `benchmark` |
| `samples` | `int` | `5` | `1..10` | Also capped by `MAX_SAMPLES` |
| `temperature` | `float` | `0.8` | `0.0..1.5` | Used by `consistency` and `benchmark` |
| `max_steps` | `int` | `6` | `1..8` | Also capped by `MAX_REACT_STEPS` |
| `timeout_seconds` | `float \| null` | `null` | `> 0.05` and `<= 60.0` | Overrides config default (clamped to `CALL_TIMEOUT_SECONDS`) |
| `max_retries` | `int \| null` | `null` | `0..5` | Overrides config default (clamped to `MAX_RETRIES`) |
| `max_output_tokens` | `int` | `512` | `32..1024` | Also capped by `MAX_OUTPUT_TOKENS` |
| `proposed_steps` | `string[] \| null` | `null` | optional | Candidate steps for `verifier` |
| `proposed_answer` | `string \| null` | `null` | optional | Candidate answer for `verifier` |
| `benchmark_limit` | `int` | `20` | `1..20` | Number of benchmark items (`B01`..`B20`) |
| `run_sync` | `bool` | `false` | optional | Executes inline before returning when `true` |

Example request:
```bash
curl -X POST http://localhost:5173/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{"task_type": "structured", "question": "What is 17 * 23 + 9?"}'
```

Response (`202 Accepted` — `RunResponse`):
```json
{
  "id": "bcca3c5c-20e7-435f-9772-b6c6ba47d264",
  "task_type": "structured",
  "status": "queued",
  "input_metadata": {
    "prompt_sha256": "a1b2c3d4e5f60718",
    "char_length": 20,
    "estimated_tokens": 5
  },
  "settings": {
    "samples": 5,
    "temperature": 0.8,
    "max_steps": 6,
    "timeout_seconds": 15.0,
    "max_retries": 3,
    "max_output_tokens": 512,
    "benchmark_limit": 20
  },
  "result_json": null,
  "error_code": null,
  "error_message": null,
  "started_at": null,
  "finished_at": null,
  "duration_ms": null,
  "created_at": "2026-12-28T07:48:20.100000Z"
}
```

### `GET /api/v1/runs`
Query parameters:
- `task_type` (optional): filter by task type
- `status` (optional): `queued | running | succeeded | failed | timed_out | limit_reached`
- `limit` (optional, default `50`, range `1..100`)

Returns `list[RunResponse]` sorted newest-first (`created_at DESC`).

### `GET /api/v1/runs/{run_id}`
Returns a single `RunResponse` or `404` (`error_code: "not_found"`).

Clients should poll every `800ms` while `status` is `"queued"` or `"running"`. Terminal statuses are `"succeeded"`, `"failed"`, `"timed_out"`, and `"limit_reached"`.

### `GET /api/v1/runs/{run_id}/traces`
Returns `list[TraceEventResponse]` ordered by `sequence ASC`:
```json
[
  {
    "id": "...",
    "run_id": "bcca3c5c-20e7-435f-9772-b6c6ba47d264",
    "sequence": 1,
    "event_type": "run_started",
    "timestamp": "2026-12-28T07:48:20.120000Z",
    "call_id": null,
    "duration_ms": null,
    "attempt": null,
    "token_usage": null,
    "payload": {
      "task_type": "structured",
      "provider": "fake",
      "model": "gpt-4o-mini"
    }
  }
]
```

### `DELETE /api/v1/runs/{run_id}`
Response (`200 OK`):
```json
{
  "deleted": true,
  "run_id": "bcca3c5c-20e7-435f-9772-b6c6ba47d264"
}
```
Returns `404` if the run does not exist. Cascades deletion to `trace_events`.

---

## 4. Benchmark Items

### `GET /api/v1/benchmark/items`
Returns all 20 fixed benchmark items (`id`, `category`, `question`, `expected_answer`).

---

## 5. Task Result Payloads (`result_json`)

| `task_type` | Key Fields in `result_json` |
| :--- | :--- |
| `structured` | `mode`, `answer`, `reasoning_steps[]`, `validation_status`, `latency_ms`, `model`, `token_usage` |
| `consistency` | `mode`, `answer`, `confidence`, `samples_requested`, `valid_samples`, `invalid_samples`, `temperature`, `vote_spread`, `is_tie`, `tied_answers[]`, `tie_policy`, `samples[]`, `latency_ms` |
| `react` | `mode`, `answer`, `termination`, `steps_used`, `max_steps`, `trajectory[]`, `latency_ms` *(on `limit_reached`: `steps_used`, `trajectory[]`)* |
| `verifier` | `mode`, `answer`, `reasoning_steps[]`, `generated_candidate`, `verifier: { pass, reason, disclaimer }`, `latency_ms`, `model` |
| `benchmark` | `mode`, `provider`, `results_label`, `items_evaluated`, `summary: { plain, structured, consistency }`, `items[]`, `latency_ms` |

---

## 6. Error Format & Status Codes

Domain errors return FastAPI's HTTP error envelope:
```json
{
  "detail": {
    "error_code": "budget_rejected",
    "message": "question exceeds max_input_chars (2000)."
  }
}
```

| HTTP Status | `error_code` | Trigger |
| :---: | :--- | :--- |
| `400` | `tool_not_allowed` / `openai_key_missing` / `self_*_blocked` | Disallowed ReAct tool, enabling `openai` without key, or admin self-demotion/deactivation/delete |
| `401` | `unauthorized` / `invalid_credentials` | Missing, invalid, expired token, or wrong password |
| `403` | `forbidden` / `account_disabled` | Insufficient role permission, accessing another user's run, or disabled account |
| `404` | `not_found` | Unknown `run_id` or `user_id` |
| `409` | `email_exists` | Duplicate email on register / user create |
| `422` | `budget_rejected` / Pydantic | Missing question, extra fields, or cap exceeded |
| `502` | `invalid_model_output` / `provider_client_error` | Malformed JSON/schema quarantine or non-retryable upstream 4xx |
| `503` | `transient_provider_error` | Transient 429/5xx/connection errors exhausted retries |
| `504` | `provider_timeout` | Model call timeout exhausted retries |

Note: When `run_sync: false` (default), execution errors after `202 Accepted` are recorded on the `Run` record (`status`, `error_code`, `error_message`) rather than changing the initial HTTP response.
