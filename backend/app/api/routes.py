from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_permission
from app.auth.permissions import (
    allowed_tasks_for_role,
    can_delete_run,
    can_view_run,
    has_permission,
    permissions_for_role,
)
from app.auth.security import create_access_token, hash_password, verify_password
from app.config import get_settings
from app.db.database import SessionLocal, get_db
from app.db.models import User
from app.db.repository import RunRepository, UserRepository
from app.errors import AssessmentError
from app.schemas.api import (
    LoginRequest,
    ProviderConfigResponse,
    ProviderConfigUpdate,
    RegisterRequest,
    RunCreateRequest,
    RunResponse,
    TokenResponse,
    TraceEventResponse,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services.runner import submit_run
from app.tasks.benchmark_data import BENCHMARK_ITEMS

router = APIRouter(prefix="/api/v1")


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        is_active=user.is_active,
        permissions=permissions_for_role(user.role),
        allowed_tasks=allowed_tasks_for_role(user.role),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _issue_token_response(user: User) -> TokenResponse:
    settings = get_settings()
    token = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        secret_key=settings.auth_secret_key,
        ttl_minutes=settings.auth_token_ttl_minutes,
    )
    return TokenResponse(
        access_token=token,
        expires_in_seconds=settings.auth_token_ttl_minutes * 60,
        user=_to_user_response(user),
    )


def _to_run_response(run) -> RunResponse:
    return RunResponse(
        id=run.id,
        task_type=run.task_type,
        status=run.status,
        created_by_user_id=run.created_by_user_id,
        input_metadata=run.input_metadata,
        settings=run.settings,
        result_json=run.result_json,
        error_code=run.error_code,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_ms=run.duration_ms,
        created_at=run.created_at,
    )


@router.get("/health")
def health():
    settings = get_settings()
    return {
        "status": "ok",
        "provider_default": settings.model_provider,
        "openai_api_key_configured": settings.openai_api_key_configured,
        "auth_enabled": True,
        "demo_users_seeded": settings.seed_demo_users,
    }


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    repo = UserRepository(db)
    user = repo.get_by_email(body.email)
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail={"error_code": "invalid_credentials", "message": "Invalid email or password."},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail={"error_code": "account_disabled", "message": "This account has been deactivated."},
        )
    return _issue_token_response(user)


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    repo = UserRepository(db)
    if repo.get_by_email(body.email):
        raise HTTPException(
            status_code=409,
            detail={"error_code": "email_exists", "message": "An account with this email already exists."},
        )
    # Self-registration always receives the least-privilege 'viewer' role.
    user = repo.create_user(
        email=body.email,
        full_name=body.full_name,
        role="viewer",
        password_hash=hash_password(body.password),
    )
    return _issue_token_response(user)


@router.get("/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_response(current_user)


# ---------------------------------------------------------------------------
# User & Role Management (Admin Only)
# ---------------------------------------------------------------------------

@router.get("/users", response_model=list[UserResponse])
def list_users(
    _admin: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    repo = UserRepository(db)
    return [_to_user_response(u) for u in repo.list_users()]


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    body: UserCreateRequest,
    _admin: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    repo = UserRepository(db)
    if repo.get_by_email(body.email):
        raise HTTPException(
            status_code=409,
            detail={"error_code": "email_exists", "message": "An account with this email already exists."},
        )
    user = repo.create_user(
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        password_hash=hash_password(body.password),
    )
    return _to_user_response(user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    body: UserUpdateRequest,
    admin: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    repo = UserRepository(db)
    user = repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "User not found"})
    if user.id == admin.id:
        if body.role is not None and body.role != "admin":
            raise HTTPException(
                status_code=400,
                detail={"error_code": "self_demotion_blocked", "message": "You cannot remove your own admin role."},
            )
        if body.is_active is False:
            raise HTTPException(
                status_code=400,
                detail={"error_code": "self_deactivation_blocked", "message": "You cannot deactivate your own account."},
            )
    updated = repo.update_user(
        user,
        full_name=body.full_name,
        role=body.role,
        is_active=body.is_active,
        password_hash=hash_password(body.password) if body.password else None,
    )
    return _to_user_response(updated)


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    admin: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    repo = UserRepository(db)
    user = repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "User not found"})
    if user.id == admin.id:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "self_delete_blocked", "message": "You cannot delete your own account."},
        )
    repo.delete_user(user)
    return {"deleted": True, "user_id": user_id}


# ---------------------------------------------------------------------------
# Provider Configuration
# ---------------------------------------------------------------------------

@router.get("/config", response_model=ProviderConfigResponse)
def get_provider_config(
    _user: User = Depends(require_permission("config:read")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    repo = RunRepository(db)
    cfg = repo.get_or_create_provider_config(settings.model_provider, settings.openai_model)
    return ProviderConfigResponse(
        provider_name=cfg.provider_name,
        model_name=cfg.model_name,
        default_timeout_seconds=cfg.default_timeout_seconds,
        default_max_retries=cfg.default_max_retries,
        openai_api_key_configured=settings.openai_api_key_configured,
        updated_at=cfg.updated_at,
    )


@router.put("/config", response_model=ProviderConfigResponse)
def update_provider_config(
    body: ProviderConfigUpdate,
    _admin: User = Depends(require_permission("config:write")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if body.provider_name == "openai" and not settings.openai_api_key_configured:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "openai_key_missing",
                "message": "Cannot enable 'openai' provider because OPENAI_API_KEY is not configured on the server.",
            },
        )
    repo = RunRepository(db)
    cfg = repo.update_provider_config(
        provider_name=body.provider_name,
        model_name=body.model_name,
        default_timeout_seconds=body.default_timeout_seconds,
        default_max_retries=body.default_max_retries,
    )
    return ProviderConfigResponse(
        provider_name=cfg.provider_name,
        model_name=cfg.model_name,
        default_timeout_seconds=cfg.default_timeout_seconds,
        default_max_retries=cfg.default_max_retries,
        openai_api_key_configured=settings.openai_api_key_configured,
        updated_at=cfg.updated_at,
    )


# ---------------------------------------------------------------------------
# Runs & Traces (Role-Scoped)
# ---------------------------------------------------------------------------

@router.post("/runs", response_model=RunResponse, status_code=202)
def create_run(
    body: RunCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    required_perm = "runs:create_benchmark" if body.task_type == "benchmark" else "runs:create_reasoning"
    if not has_permission(current_user.role, required_perm):
        raise HTTPException(
            status_code=403,
            detail={
                "error_code": "forbidden",
                "message": f"Role '{current_user.role}' cannot launch '{body.task_type}' tasks.",
            },
        )
    try:
        run = submit_run(
            db,
            body,
            session_factory=SessionLocal,
            created_by_user_id=current_user.id,
        )
        return _to_run_response(run)
    except AssessmentError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"error_code": exc.error_code, "message": exc.message},
        ) from exc


@router.get("/runs", response_model=list[RunResponse])
def list_runs(
    task_type: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = RunRepository(db)
    owner_filter = None if has_permission(current_user.role, "runs:read_all") else current_user.id
    runs = repo.list_runs(
        task_type=task_type,
        status=status,
        owner_user_id=owner_filter,
        limit=limit,
    )
    return [_to_run_response(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = RunRepository(db)
    run = repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
    if not can_view_run(current_user.id, current_user.role, run.created_by_user_id):
        raise HTTPException(
            status_code=403,
            detail={"error_code": "forbidden", "message": "You do not have access to this run."},
        )
    return _to_run_response(run)


@router.get("/runs/{run_id}/traces", response_model=list[TraceEventResponse])
def get_run_traces(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = RunRepository(db)
    run = repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
    if not can_view_run(current_user.id, current_user.role, run.created_by_user_id):
        raise HTTPException(
            status_code=403,
            detail={"error_code": "forbidden", "message": "You do not have access to traces for this run."},
        )
    traces = repo.get_traces(run_id)
    return [
        TraceEventResponse(
            id=t.id,
            run_id=t.run_id,
            sequence=t.sequence,
            event_type=t.event_type,
            timestamp=t.timestamp,
            call_id=t.call_id,
            duration_ms=t.duration_ms,
            attempt=t.attempt,
            token_usage=t.token_usage,
            payload=t.payload,
        )
        for t in traces
    ]


@router.delete("/runs/{run_id}")
def delete_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = RunRepository(db)
    run = repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
    if not can_delete_run(current_user.id, current_user.role, run.created_by_user_id):
        raise HTTPException(
            status_code=403,
            detail={
                "error_code": "forbidden",
                "message": f"Role '{current_user.role}' cannot delete this run.",
            },
        )
    repo.delete_run(run_id)
    return {"deleted": True, "run_id": run_id}


@router.get("/benchmark/items")
def get_benchmark_items(_user: User = Depends(get_current_user)):
    return [
        {
            "id": item.id,
            "category": item.category,
            "question": item.question,
            "expected_answer": item.expected_answer,
        }
        for item in BENCHMARK_ITEMS
    ]
