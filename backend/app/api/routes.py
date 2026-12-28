from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.database import SessionLocal, get_db
from app.db.repository import RunRepository
from app.errors import AssessmentError
from app.schemas.api import (
    ProviderConfigResponse,
    ProviderConfigUpdate,
    RunCreateRequest,
    RunResponse,
    TraceEventResponse,
)
from app.services.runner import submit_run
from app.tasks.benchmark_data import BENCHMARK_ITEMS

router = APIRouter(prefix="/api/v1")


def _to_run_response(run) -> RunResponse:
    return RunResponse(
        id=run.id,
        task_type=run.task_type,
        status=run.status,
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
    }


@router.get("/config", response_model=ProviderConfigResponse)
def get_provider_config(db: Session = Depends(get_db)):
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
def update_provider_config(body: ProviderConfigUpdate, db: Session = Depends(get_db)):
    settings = get_settings()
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


@router.post("/runs", response_model=RunResponse, status_code=202)
def create_run(body: RunCreateRequest, db: Session = Depends(get_db)):
    try:
        run = submit_run(db, body, session_factory=SessionLocal)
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
    db: Session = Depends(get_db),
):
    repo = RunRepository(db)
    runs = repo.list_runs(task_type=task_type, status=status, limit=limit)
    return [_to_run_response(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(run_id: str, db: Session = Depends(get_db)):
    repo = RunRepository(db)
    run = repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
    return _to_run_response(run)


@router.get("/runs/{run_id}/traces", response_model=list[TraceEventResponse])
def get_run_traces(run_id: str, db: Session = Depends(get_db)):
    repo = RunRepository(db)
    if not repo.get_run(run_id):
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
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
def delete_run(run_id: str, db: Session = Depends(get_db)):
    repo = RunRepository(db)
    if not repo.delete_run(run_id):
        raise HTTPException(status_code=404, detail={"error_code": "not_found", "message": "Run not found"})
    return {"deleted": True, "run_id": run_id}


@router.get("/benchmark/items")
def get_benchmark_items():
    return [
        {
            "id": item.id,
            "category": item.category,
            "question": item.question,
            "expected_answer": item.expected_answer,
        }
        for item in BENCHMARK_ITEMS
    ]
