# Deployment & CI/CD Pipeline

This guide covers local development, the full-stack Docker Compose deployment, environment configuration, and the single GitHub Actions CI/CD workflow.

---

## 1. Local Development (Without Docker)

### Backend (SQLite + Offline Provider)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend (Vite Dev Server)
```bash
cd frontend
npm install
npm run dev
# Opens at http://localhost:5173 (calls http://localhost:8000 by default)
```

---

## 2. Full-Stack Docker Compose Deployment

Services defined in `docker-compose.yml`:
1. **`db`** (`postgres:16-alpine`) — persistent `pgdata` volume, `pg_isready` healthcheck, port `5432`.
2. **`backend`** (`backend/Dockerfile`) — runs `alembic upgrade head` against PostgreSQL then `exec uvicorn`, non-root `appuser`, `/api/v1/health` healthcheck, port `8000`.
3. **`frontend`** (`frontend/Dockerfile`) — multi-stage build (`VITE_API_BASE_URL=/`) served by `nginx:1.27-alpine`, proxies `/api/` to `backend:8000`, `/healthz` healthcheck, port `5173:80`.

### Common Commands
```bash
# Build and start all services, waiting until every healthcheck passes
docker compose up --build -d --wait

# Check container health & published ports
docker compose ps

# Follow logs across all services
docker compose logs -f

# Stop services (preserve PostgreSQL volume)
docker compose down

# Stop services and wipe PostgreSQL data
docker compose down -v
```

### Endpoints When Running in Docker
- Web Console: `http://localhost:5173/`
- Nginx-proxied API: `http://localhost:5173/api/v1/health`
- Direct Backend API: `http://localhost:8000/api/v1/health`
- Swagger UI: `http://localhost:8000/docs`

### Image Sizes (Observed Local Build)
- `topic3-reasoning-assessment-backend:latest`: ~`348 MB`
- `topic3-reasoning-assessment-frontend:latest`: ~`73.8 MB`

---

## 3. Environment Variables

Copy `.env.example` to `.env` to override defaults (never commit `.env`):

| Variable | Default | Scope | Description |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `development` (`production` in Compose) | Backend | Runtime environment label |
| `DATABASE_URL` | `sqlite:///./reasoning_assessment.db` | Backend | SQLAlchemy URL (Compose builds `postgresql+psycopg://...`) |
| `MODEL_PROVIDER` | `fake` | Backend | `"fake"` (offline) or `"openai"` (live API) |
| `OPENAI_API_KEY` | *(empty)* | Backend only | Required only when `MODEL_PROVIDER=openai` |
| `OPENAI_MODEL` | `gpt-4o-mini` | Backend | Default model name |
| `MAX_INPUT_CHARS` | `2000` | Backend | Maximum prompt length |
| `MAX_TOKEN_BUDGET` | `4096` | Backend | Max projected prompt + completion tokens per call |
| `MAX_OUTPUT_TOKENS` | `512` | Backend | Max output tokens cap |
| `MAX_SAMPLES` | `10` | Backend | Max self-consistency sample count |
| `MAX_REACT_STEPS` | `8` | Backend | Hard ReAct iteration cap |
| `MAX_RETRIES` | `3` | Backend | Max retry attempts for transient/timeout failures |
| `CALL_TIMEOUT_SECONDS` | `15.0` | Backend | Per-call timeout cap (seconds) |
| `MAX_BENCHMARK_CONCURRENCY` | `4` | Backend | Configured concurrency cap |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `postgres` / `postgres` / `reasoning_assessment` | Compose DB | PostgreSQL credentials and DB name |
| `POSTGRES_PORT` / `BACKEND_PORT` / `FRONTEND_PORT` | `5432` / `8000` / `5173` | Compose host | Host port mappings |
| `VITE_API_BASE_URL` | `/` (Docker build arg) | Frontend build | Base API URL compiled into Vite bundle (`/` uses Nginx proxy) |

---

## 4. Single CI/CD Workflow (`.github/workflows/ci-cd.yml`)

One unified workflow handles security checks, unit/integration testing, migrations, frontend build, full-stack Docker smoke testing, and GHCR image publishing.

### Pipeline Graph

```mermaid
flowchart LR
    S["secret-hygiene"] --> D["docker-build-and-smoke"]
    B["backend-ci (SQLite + Postgres 16 + pytest + CLI)"] --> D
    F["frontend-ci (npm ci + tsc + vite build)"] --> D
    D --> P["publish (GHCR: main & v* tags only)"]
```

### Triggers & Controls
- **`push`** to `main` and `v*` tags (runs full CI + CD publish)
- **`pull_request`** to `main` (runs CI + Docker smoke tests; skips `publish`)
- **`workflow_dispatch`** (manual trigger)
- **Concurrency:** cancels superseded in-progress runs per ref
- **Least-privilege permissions:** `contents: read` globally; `packages: write` granted strictly to `publish`

### Job Breakdown
1. **`secret-hygiene`:** Fails if any `sk-[A-Za-z0-9]{20,}` pattern (excluding `sk-replace`) exists in `backend/app` or `frontend/src`.
2. **`backend-ci`:** Uses Python `3.11` and a `postgres:16-alpine` service container. Runs `alembic upgrade head` on both SQLite and PostgreSQL 16, executes `pytest -v`, and runs the CLI `structured` smoke check.
3. **`frontend-ci`:** Uses Node `20`, runs `npm ci` and `npm run build` (`tsc && vite build`) with `VITE_API_BASE_URL=/`.
4. **`docker-build-and-smoke`:** Validates `docker compose config --quiet`, builds images, starts the stack with `docker compose up -d --wait`, verifies `/api/v1/health`, frontend HTTP `200`, Nginx proxy `/api/v1/health`, submits and polls a `structured` run to `succeeded` with non-empty traces, prints logs on failure, and always tears down with `docker compose down -v --remove-orphans`.
5. **`publish`:** Lowercases `github.repository`, logs in to `ghcr.io` with `GITHUB_TOKEN`, generates tags via `docker/metadata-action@v5` (`branch`, `semver`, `sha`, `latest` on default branch), and pushes both backend and frontend images with GitHub Actions layer caching (`type=gha`).

---

## 5. Troubleshooting Notes

| Issue | Cause | Fix Applied / Action |
| :--- | :--- | :--- |
| `ModuleNotFoundError: No module named 'app'` during `alembic upgrade head` | Working dir missing from `sys.path` | `prepend_sys_path = .` set in `backend/alembic.ini` |
| `KeyError: 'qualname'` in `alembic/env.py` `fileConfig()` | Missing `qualname` on logger sections | Added `qualname = sqlalchemy.engine` and `qualname = alembic` to `backend/alembic.ini` |
| `tsc` fails with `error TS2339: Property 'env' does not exist on type 'ImportMeta'` | Missing Vite client types | Added `frontend/src/vite-env.d.ts` (`/// <reference types="vite/client" />`) |
| `tsc` fails reading parent `node_modules/@types` | Unscoped type root resolution | Set `"typeRoots": ["./node_modules/@types"]` in `frontend/tsconfig.json` |
| `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified` | Docker Desktop daemon is stopped | Start Docker Desktop and re-run `docker compose up --build -d --wait` |
