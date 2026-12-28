from concurrent.futures import ThreadPoolExecutor
import os
import time
from typing import Any, Callable, Optional
import uuid

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.database import SessionLocal
from app.db.repository import RunRepository
from app.errors import AssessmentError, StepLimitReachedError, ValidationBudgetError
from app.providers.base import ModelProvider
from app.providers.fake_provider import DeterministicFakeProvider
from app.providers.guarded import GuardedProviderClient
from app.providers.openai_provider import OpenAIProvider
from app.schemas.api import RunCreateRequest
from app.tasks.benchmark import run_benchmark
from app.tasks.consistency import run_self_consistency
from app.tasks.react import run_react
from app.tasks.structured import run_structured
from app.tasks.verifier import run_verifier
from app.tracing.tracer import TraceRecorder, prompt_metadata

# Bounded in-process background worker pool for single-process MVP
_WORKER_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="reasoning-worker")


def build_provider(provider_name: str, settings: Settings) -> ModelProvider:
    if provider_name == "openai":
        return OpenAIProvider(api_key=settings.get_openai_api_key())
    return DeterministicFakeProvider()


def validate_request_caps(req: RunCreateRequest, settings: Settings) -> None:
    if req.task_type != "benchmark":
        if not req.question:
            raise ValidationBudgetError("question is required for non-benchmark tasks.")
        if len(req.question) > settings.max_input_chars:
            raise ValidationBudgetError(
                f"question exceeds max_input_chars ({settings.max_input_chars})."
            )
    if req.samples > settings.max_samples:
        raise ValidationBudgetError(f"samples exceeds cap ({settings.max_samples}).")
    if req.max_steps > settings.max_react_steps:
        raise ValidationBudgetError(f"max_steps exceeds cap ({settings.max_react_steps}).")
    if req.max_output_tokens > settings.max_output_tokens:
        raise ValidationBudgetError(
            f"max_output_tokens exceeds cap ({settings.max_output_tokens})."
        )


def execute_run_job(
    run_id: str,
    req: RunCreateRequest,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    settings: Optional[Settings] = None,
    provider_override: Optional[ModelProvider] = None,
) -> None:
    cfg = settings or get_settings()
    db = session_factory()
    repo = RunRepository(db)
    t0 = time.perf_counter()

    try:
        repo.mark_running(run_id)
        provider_cfg = repo.get_or_create_provider_config(cfg.model_provider, cfg.openai_model)
        provider = provider_override or build_provider(provider_cfg.provider_name, cfg)

        tracer = TraceRecorder(run_id=run_id, sink=repo.add_trace_event)
        tracer.record(
            "run_started",
            {
                "task_type": req.task_type,
                "provider": provider.name,
                "model": provider_cfg.model_name,
            },
        )

        client = GuardedProviderClient(
            provider=provider,
            settings=cfg,
            tracer=tracer,
            max_retries=req.max_retries if req.max_retries is not None else provider_cfg.default_max_retries,
            timeout_seconds=req.timeout_seconds if req.timeout_seconds is not None else provider_cfg.default_timeout_seconds,
        )

        model = provider_cfg.model_name
        if req.task_type == "structured":
            result = run_structured(
                client,
                req.question or "",
                model=model,
                temperature=0.0,
                max_output_tokens=req.max_output_tokens,
            )
        elif req.task_type == "consistency":
            result = run_self_consistency(
                client,
                req.question or "",
                samples=req.samples,
                temperature=req.temperature,
                model=model,
                max_output_tokens=req.max_output_tokens,
            )
        elif req.task_type == "react":
            result = run_react(
                client,
                req.question or "",
                max_steps=req.max_steps,
                model=model,
                max_output_tokens=req.max_output_tokens,
            )
        elif req.task_type == "verifier":
            result = run_verifier(
                client,
                req.question or "",
                proposed_steps=req.proposed_steps,
                proposed_answer=req.proposed_answer,
                model=model,
                max_output_tokens=req.max_output_tokens,
            )
        elif req.task_type == "benchmark":
            result = run_benchmark(
                client,
                limit=req.benchmark_limit,
                samples=req.samples,
                temperature=req.temperature,
                model=model,
                max_output_tokens=req.max_output_tokens,
            )
        else:
            raise ValidationBudgetError(f"Unsupported task_type: {req.task_type}")

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        tracer.record("run_succeeded", {"task_type": req.task_type}, duration_ms=elapsed_ms)
        repo.finish_run(
            run_id,
            status="succeeded",
            result_json=result,
            duration_ms=elapsed_ms,
        )

    except StepLimitReachedError as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        repo.finish_run(
            run_id,
            status="limit_reached",
            result_json=exc.details,
            error_code=exc.error_code,
            error_message=exc.message,
            duration_ms=elapsed_ms,
        )
    except AssessmentError as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        repo.finish_run(
            run_id,
            status=exc.run_status,
            error_code=exc.error_code,
            error_message=exc.message,
            duration_ms=elapsed_ms,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        repo.finish_run(
            run_id,
            status="failed",
            error_code="unexpected_error",
            error_message=str(exc),
            duration_ms=elapsed_ms,
        )
    finally:
        db.close()


def submit_run(
    db: Session,
    req: RunCreateRequest,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    settings: Optional[Settings] = None,
    provider_override: Optional[ModelProvider] = None,
    created_by_user_id: Optional[str] = None,
):
    cfg = settings or get_settings()
    validate_request_caps(req, cfg)
    run_id = str(uuid.uuid4())
    repo = RunRepository(db)

    in_meta: dict[str, Any] = {}
    if req.question:
        in_meta = prompt_metadata(req.question)
    else:
        in_meta = {"benchmark_limit": req.benchmark_limit}

    run_settings = {
        "samples": req.samples,
        "temperature": req.temperature,
        "max_steps": req.max_steps,
        "timeout_seconds": req.timeout_seconds or cfg.call_timeout_seconds,
        "max_retries": req.max_retries if req.max_retries is not None else cfg.max_retries,
        "max_output_tokens": req.max_output_tokens,
        "benchmark_limit": req.benchmark_limit,
    }

    run = repo.create_run(
        run_id=run_id,
        task_type=req.task_type,
        input_metadata=in_meta,
        settings=run_settings,
        created_by_user_id=created_by_user_id,
    )

    # On serverless platforms (e.g. Vercel), run inline so the request does not
    # return before the background worker completes.
    if req.run_sync or os.getenv("VERCEL"):
        execute_run_job(
            run_id,
            req,
            session_factory=session_factory,
            settings=cfg,
            provider_override=provider_override,
        )
        db.expire_all()
        return repo.get_run(run_id)

    _WORKER_POOL.submit(
        execute_run_job,
        run_id,
        req,
        session_factory=session_factory,
        settings=cfg,
        provider_override=provider_override,
    )
    return run
