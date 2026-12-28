from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import ProviderConfig, Run, TraceEvent
from app.tracing.tracer import redact_secrets


class RunRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_run(
        self,
        *,
        run_id: str,
        task_type: str,
        input_metadata: dict[str, Any],
        settings: dict[str, Any],
    ) -> Run:
        run = Run(
            id=run_id,
            task_type=task_type,
            status="queued",
            input_metadata=input_metadata,
            settings=settings,
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run

    def mark_running(self, run_id: str) -> Optional[Run]:
        run = self.db.get(Run, run_id)
        if not run:
            return None
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(run)
        return run

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        result_json: Optional[dict[str, Any]] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        duration_ms: Optional[float] = None,
    ) -> Optional[Run]:
        run = self.db.get(Run, run_id)
        if not run:
            return None
        run.status = status
        run.result_json = result_json
        run.error_code = error_code
        run.error_message = redact_secrets(error_message) if error_message else None
        run.finished_at = datetime.now(timezone.utc)
        run.duration_ms = round(duration_ms, 2) if duration_ms is not None else None
        self.db.commit()
        self.db.refresh(run)
        return run

    def add_trace_event(self, event: dict[str, Any]) -> TraceEvent:
        ts = event.get("timestamp")
        parsed_ts = datetime.fromisoformat(ts) if isinstance(ts, str) else datetime.now(timezone.utc)
        te = TraceEvent(
            id=event["id"],
            run_id=event["run_id"],
            sequence=event["sequence"],
            event_type=event["event_type"],
            timestamp=parsed_ts,
            call_id=event.get("call_id"),
            duration_ms=event.get("duration_ms"),
            attempt=event.get("attempt"),
            token_usage=event.get("token_usage"),
            payload=event.get("payload", {}),
        )
        self.db.add(te)
        self.db.commit()
        return te

    def get_run(self, run_id: str) -> Optional[Run]:
        return self.db.get(Run, run_id)

    def list_runs(
        self,
        *,
        task_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[Run]:
        stmt = select(Run).order_by(desc(Run.created_at)).limit(min(limit, 100))
        if task_type:
            stmt = stmt.where(Run.task_type == task_type)
        if status:
            stmt = stmt.where(Run.status == status)
        return list(self.db.scalars(stmt).all())

    def get_traces(self, run_id: str) -> list[TraceEvent]:
        stmt = (
            select(TraceEvent)
            .where(TraceEvent.run_id == run_id)
            .order_by(TraceEvent.sequence.asc())
        )
        return list(self.db.scalars(stmt).all())

    def delete_run(self, run_id: str) -> bool:
        run = self.db.get(Run, run_id)
        if not run:
            return False
        self.db.delete(run)
        self.db.commit()
        return True

    def get_or_create_provider_config(self, default_provider: str, default_model: str) -> ProviderConfig:
        cfg = self.db.get(ProviderConfig, 1)
        if not cfg:
            cfg = ProviderConfig(
                id=1,
                provider_name=default_provider,
                model_name=default_model,
            )
            self.db.add(cfg)
            self.db.commit()
            self.db.refresh(cfg)
        return cfg

    def update_provider_config(
        self,
        *,
        provider_name: str,
        model_name: str,
        default_timeout_seconds: float,
        default_max_retries: int,
    ) -> ProviderConfig:
        cfg = self.db.get(ProviderConfig, 1)
        if not cfg:
            cfg = ProviderConfig(id=1)
            self.db.add(cfg)
        cfg.provider_name = provider_name
        cfg.model_name = model_name
        cfg.default_timeout_seconds = default_timeout_seconds
        cfg.default_max_retries = default_max_retries
        cfg.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(cfg)
        return cfg
