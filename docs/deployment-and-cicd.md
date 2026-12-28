# Deployment & CI/CD Pipeline

This guide covers local development, Docker Compose (local build & image-based deploy), environment configuration, and the single GitHub Actions CI/CD workflow supporting **Staging** and **Production**.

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

## 2. Full-Stack Docker Compose (Local Build)

Services defined in `docker-compose.yml`:
1. **`db`** (`postgres:16-alpine`) — persistent `pgdata` volume, `pg_isready` healthcheck, port `5432`.
2. **`backend`** (`backend/Dockerfile`) — runs `alembic upgrade head` against PostgreSQL then `exec uvicorn`, non-root `appuser`, `/api/v1/health` healthcheck, port `8000`.
3. **`frontend`** (`frontend/Dockerfile`) — multi-stage build (`VITE_API_BASE_URL=/`) served by `nginx:1.27-alpine`, proxies `/api/` to `backend:8000`, `/healthz` healthcheck, port `5173:80`.

```bash
docker compose up --build -d --wait
docker compose ps
docker compose logs -f
docker compose down          # keep pgdata volume
docker compose down -v       # wipe pgdata volume
```

### Image Sizes (Observed Local Build)
- `topic3-reasoning-assessment-backend:latest`: ~`348 MB`
- `topic3-reasoning-assessment-frontend:latest`: ~`73.8 MB`

---

## 3. Staging & Production Compose (`docker-compose.deploy.yml`)

Remote servers do **not** rebuild source code. They pull pre-built, immutable GHCR images using `docker-compose.deploy.yml`:
- `BACKEND_IMAGE`: `ghcr.io/<owner>/<repo>-backend`
- `FRONTEND_IMAGE`: `ghcr.io/<owner>/<repo>-frontend`
- `IMAGE_TAG`: immutable `sha-<7char>` or release tag (e.g. `v1.0.0`)
- Backend binds to `127.0.0.1:8000` by default (`BACKEND_BIND_ADDR`); frontend serves on `0.0.0.0` (`FRONTEND_PORT`: `5173` staging / `80` production).

---

## 4. Environment Variables

### Application & Compose Variables
| Variable | Default | Scope | Description |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | `development` (`production`/`staging` in deploy) | Backend | Runtime environment label |
| `DATABASE_URL` | `sqlite:///./reasoning_assessment.db` | Backend | SQLAlchemy URL (Compose builds `postgresql+psycopg://...`) |
| `MODEL_PROVIDER` | `fake` | Backend | `"fake"` (offline) or `"openai"` (live API) |
| `OPENAI_API_KEY` | *(empty)* | Backend only | Required only when `MODEL_PROVIDER=openai` |
| `OPENAI_MODEL` | `gpt-4o-mini` | Backend | Default model name |
| `MAX_INPUT_CHARS` / `MAX_TOKEN_BUDGET` / `MAX_OUTPUT_TOKENS` | `2000` / `4096` / `512` | Backend | Hard input/token caps |
| `MAX_SAMPLES` / `MAX_REACT_STEPS` / `MAX_RETRIES` | `10` / `8` / `3` | Backend | Hard iteration/retry caps |
| `AUTH_SECRET_KEY` | ephemeral dev secret | Backend only | HS256 JWT signing secret (**required** in staging/prod SSH deploy) |
| `AUTH_TOKEN_TTL_MINUTES` | `480` | Backend | JWT access token lifetime in minutes |
| `SEED_DEMO_USERS` | `true` (`false` in prod deploy) | Backend | Seed demo `admin`/`assessor`/`viewer` accounts on startup |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Backend | Comma-separated allowed CORS origins |
| `CALL_TIMEOUT_SECONDS` | `15.0` | Backend | Per-call timeout cap (seconds) |
| `VITE_API_BASE_URL` | `/` (Docker build arg) | Frontend build | Base API URL compiled into Vite bundle (`/` uses Nginx proxy) |

### GitHub Environments Setup (Secrets & Variables)

Create two environments in **GitHub → Settings → Environments**:
1. **`staging`** — auto-deploys on pushes to `main` (and `v*` tags).
2. **`production`** — runs right after `staging` on pushes to `main`, `v*` tags, or `workflow_dispatch`. Enable **Required reviewers** in GitHub Environment settings if you want manual approval gating before production runs.

| Environment | Required Secrets (SSH target) | Optional Secrets | Optional Variables |
| :--- | :--- | :--- | :--- |
| **`staging`** | `STAGING_SSH_HOST`, `STAGING_SSH_USER`, `STAGING_SSH_KEY` | `STAGING_SSH_PORT` (`22`), `STAGING_OPENAI_API_KEY`, `STAGING_POSTGRES_USER`, `STAGING_POSTGRES_PASSWORD` | `STAGING_URL`, `STAGING_DEPLOY_PATH` (`/opt/reasoning-staging`), `STAGING_MODEL_PROVIDER` (`fake`), `STAGING_OPENAI_MODEL`, `STAGING_POSTGRES_DB`, `STAGING_FRONTEND_PORT` (`5173`), `STAGING_BACKEND_PORT` (`8000`) |
| **`production`** | `PROD_SSH_HOST`, `PROD_SSH_USER`, `PROD_SSH_KEY` | `PROD_SSH_PORT` (`22`), `PROD_OPENAI_API_KEY`, `PROD_POSTGRES_USER`, `PROD_POSTGRES_PASSWORD` | `PROD_URL`, `PROD_DEPLOY_PATH` (`/opt/reasoning-production`), `PROD_MODEL_PROVIDER` (`fake`), `PROD_OPENAI_MODEL`, `PROD_POSTGRES_DB`, `PROD_FRONTEND_PORT` (`80`), `PROD_BACKEND_PORT` (`8000`) |

> When SSH secrets are not yet configured, `deploy-staging` and `deploy-production` emit a clear GitHub Actions notice and skip the remote SSH step while keeping CI/CD green.

---

## 5. Single CI/CD Workflow (`.github/workflows/ci-cd.yml`)

```mermaid
flowchart LR
    S["secret-hygiene"] --> D["docker-build-and-smoke"]
    B["backend-ci (SQLite + Postgres 16 + pytest + CLI)"] --> D
    F["frontend-ci (npm ci + tsc + vite build)"] --> D
    D --> P["publish (GHCR: sha-<7>, branch, semver, latest)"]
    P --> ST["deploy-staging (env: staging)"]
    ST --> PR["deploy-production (env: production, approval gate)"]
```

### Trigger Matrix
| Event | `secret-hygiene` / `backend-ci` / `frontend-ci` / `docker-build-and-smoke` | `publish` | `deploy-staging` | `deploy-production` |
| :--- | :---: | :---: | :---: | :---: |
| **PR to `main`** | ✓ | — | — | — |
| **Push to `main`** | ✓ | ✓ | ✓ | ✓ |
| **Push tag `v*`** | ✓ | ✓ | ✓ | ✓ (gated by `production` env) |
| **`workflow_dispatch`** (`target_env=staging`) | ✓ | ✓ *(if no `image_tag`)* | ✓ | — |
| **`workflow_dispatch`** (`target_env=production`) | ✓ | ✓ *(if no `image_tag`)* | — | ✓ |
| **`workflow_dispatch`** (`target_env=staging-and-production`) | ✓ | ✓ *(if no `image_tag`)* | ✓ | ✓ |

### Rollback Procedure
To roll back Production (or Staging) without rebuilding images:
1. Open **Actions → CI/CD Pipeline → Run workflow**.
2. Set `target_env` to `production` (or `staging`).
3. Enter a previous immutable GHCR tag in `image_tag` (for example `sha-c9edad9` or `v1.0.0`).
4. `publish` is skipped automatically, and the target environment pulls and restarts that exact image tag.

---

## 6. Troubleshooting Notes

| Issue | Cause | Fix Applied / Action |
| :--- | :--- | :--- |
| `ModuleNotFoundError: No module named 'app'` during `alembic upgrade head` | Working dir missing from `sys.path` | `prepend_sys_path = .` set in `backend/alembic.ini` |
| `KeyError: 'qualname'` in `alembic/env.py` `fileConfig()` | Missing `qualname` on logger sections | Added `qualname = sqlalchemy.engine` and `qualname = alembic` to `backend/alembic.ini` |
| `tsc` fails with `error TS2339: Property 'env' does not exist on type 'ImportMeta'` | Missing Vite client types | Added `frontend/src/vite-env.d.ts` (`/// <reference types="vite/client" />`) |
| `tsc` fails reading parent `node_modules/@types` | Unscoped type root resolution | Set `"typeRoots": ["./node_modules/@types"]` in `frontend/tsconfig.json` |
| `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified` | Docker Desktop daemon is stopped | Start Docker Desktop and re-run `docker compose up --build -d --wait` |
