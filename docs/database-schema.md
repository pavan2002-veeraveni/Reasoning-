# Database Schema & Migrations

Persistence uses **SQLAlchemy 2** (`backend/app/db/models.py`) with **Alembic** migrations (`0001_initial_schema.py` → `0002_add_users_and_rbac.py`). Both **PostgreSQL 16** (Docker Compose & CI migration check) and **SQLite** (local dev & pytest) are supported.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ RUNS : "creates (SET NULL)"
    RUNS ||--o{ TRACE_EVENTS : "has many (CASCADE DELETE)"

    USERS {
        varchar(36) id PK
        varchar(255) email "unique, indexed"
        varchar(120) full_name
        varchar(32) role "indexed, default viewer"
        varchar(255) password_hash "PBKDF2-HMAC-SHA256"
        boolean is_active "default true"
        timestamptz created_at
        timestamptz updated_at
    }

    RUNS {
        varchar(36) id PK
        varchar(32) task_type "indexed"
        varchar(32) status "indexed, default queued"
        varchar(36) created_by_user_id FK "nullable, indexed, ON DELETE SET NULL"
        json input_metadata
        json settings
        json result_json "nullable"
        varchar(64) error_code "nullable"
        text error_message "nullable"
        timestamptz started_at "nullable"
        timestamptz finished_at "nullable"
        float duration_ms "nullable"
        timestamptz created_at "indexed"
    }

    TRACE_EVENTS {
        varchar(36) id PK
        varchar(36) run_id FK "indexed, ON DELETE CASCADE"
        int sequence
        varchar(64) event_type "indexed"
        timestamptz timestamp
        varchar(64) call_id "nullable"
        float duration_ms "nullable"
        int attempt "nullable"
        json token_usage "nullable"
        json payload
    }

    PROVIDER_CONFIGS {
        int id PK "singleton row id=1"
        varchar(32) provider_name "default fake"
        varchar(64) model_name "default gpt-4o-mini"
        float default_timeout_seconds "default 15.0"
        int default_max_retries "default 3"
        timestamptz updated_at
    }
```

---

## 2. Table Details

### `runs`
Stores metadata, execution parameters, terminal status, structured result payload, and redacted error info for each submitted task.

| Column | Type | Nullable | Default | Notes |
| :--- | :--- | :---: | :--- | :--- |
| `id` | `String(36)` | No | UUIDv4 | Primary key |
| `task_type` | `String(32)` | No | — | `structured`, `consistency`, `react`, `verifier`, `benchmark` |
| `status` | `String(32)` | No | `"queued"` | `queued`, `running`, `succeeded`, `failed`, `timed_out`, `limit_reached` |
| `input_metadata` | `JSON` | No | `{}` | SHA-256 prompt prefix, `char_length`, `estimated_tokens` (or `benchmark_limit`) |
| `settings` | `JSON` | No | `{}` | Effective `samples`, `temperature`, `max_steps`, `timeout_seconds`, `max_retries`, `max_output_tokens`, `benchmark_limit` |
| `result_json` | `JSON` | Yes | `null` | Structured task output (or ReAct trajectory on `limit_reached`) |
| `error_code` | `String(64)` | Yes | `null` | Stable domain error code |
| `error_message` | `Text` | Yes | `null` | Passed through `redact_secrets()` before persistence |
| `started_at` | `DateTime(tz)` | Yes | `null` | Set when worker transitions run to `running` |
| `finished_at` | `DateTime(tz)` | Yes | `null` | Set upon terminal status |
| `duration_ms` | `Float` | Yes | `null` | End-to-end execution duration in milliseconds |
| `created_at` | `DateTime(tz)` | No | UTC now | Row creation timestamp |

Indexes: `ix_runs_task_type`, `ix_runs_status`, `ix_runs_created_at`, composite `ix_runs_created_status (created_at, status)`.

### `trace_events`
Stores sanitized, sequence-ordered JSON trace records correlated by `run_id` and per-call `call_id`.

| Column | Type | Nullable | Notes |
| :--- | :--- | :---: | :--- |
| `id` | `String(36)` | No | Primary key (UUIDv4) |
| `run_id` | `String(36)` | No | Foreign key → `runs.id` (`ON DELETE CASCADE`) |
| `sequence` | `Integer` | No | Monotonic 1-based sequence within a run |
| `event_type` | `String(64)` | No | Structured event name (e.g., `model_call_succeeded`) |
| `timestamp` | `DateTime(tz)` | No | Event UTC timestamp |
| `call_id` | `String(64)` | Yes | Correlates retries/timeouts for a single model call |
| `duration_ms` | `Float` | Yes | Latency for call or tool execution |
| `attempt` | `Integer` | Yes | 1-based retry attempt counter |
| `token_usage` | `JSON` | Yes | `prompt_tokens`, `completion_tokens`, `total_tokens` |
| `payload` | `JSON` | No | Recursively redacted & length-bounded JSON payload |

Indexes: `ix_trace_events_run_id`, `ix_trace_events_event_type`, composite `ix_trace_events_run_seq (run_id, sequence)`.

### `provider_configs`
Singleton configuration row (`id = 1`) created lazily by `RunRepository.get_or_create_provider_config()`. Stores only non-secret settings (`provider_name`, `model_name`, `default_timeout_seconds`, `default_max_retries`, `updated_at`). API keys are **never** stored in the database.

---

## 3. Repository Pattern (`backend/app/db/repository.py`)

`RunRepository` centralizes all DB queries:
- `create_run()`, `mark_running()`, `finish_run()` (redacts `error_message`)
- `add_trace_event()`
- `get_run()`, `list_runs(task_type, status, limit <= 100)`, `get_traces(run_id)`
- `delete_run()` (cascades to `trace_events`)
- `get_or_create_provider_config()`, `update_provider_config()`

SQLite connections automatically receive `check_same_thread=False` in `backend/app/db/database.py` so the FastAPI request thread and worker pool threads can share the database file safely.

---

## 4. Alembic Migrations

Migration file: `backend/alembic/versions/0001_initial_schema.py` (`revision = "0001_initial"`).

`backend/alembic.ini` configures:
- `prepend_sys_path = .` so `alembic/env.py` reliably imports `app.db` in Docker, CI, and local shells.
- Explicit `qualname = sqlalchemy.engine` and `qualname = alembic` entries under `[logger_sqlalchemy]` and `[logger_alembic]` for Python `logging.config.fileConfig()`.
- `DATABASE_URL` env override in `backend/alembic/env.py` takes precedence over the default SQLite URL in `alembic.ini`.

Run migrations manually from `backend/`:
```bash
# SQLite (default)
alembic upgrade head

# PostgreSQL
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/reasoning_assessment alembic upgrade head
```

In Docker Compose, the backend container runs `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000` on startup.
