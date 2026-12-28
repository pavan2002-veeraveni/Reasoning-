from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

TaskType = Literal["structured", "consistency", "react", "verifier", "benchmark"]
RunStatus = Literal["queued", "running", "succeeded", "failed", "timed_out", "limit_reached"]


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: TaskType
    question: Optional[str] = Field(default=None, max_length=2000)
    samples: int = Field(default=5, ge=1, le=10)
    temperature: float = Field(default=0.8, ge=0.0, le=1.5)
    max_steps: int = Field(default=6, ge=1, le=8)
    timeout_seconds: Optional[float] = Field(default=None, gt=0.05, le=60.0)
    max_retries: Optional[int] = Field(default=None, ge=0, le=5)
    max_output_tokens: int = Field(default=512, ge=32, le=1024)
    # Optional candidate override for verifier task
    proposed_steps: Optional[list[str]] = None
    proposed_answer: Optional[str] = None
    # Benchmark mode controls
    benchmark_limit: int = Field(default=20, ge=1, le=20)
    # Execution mode: async background worker by default
    run_sync: bool = Field(default=False)

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("question cannot be blank")
        return cleaned


class RunResponse(BaseModel):
    id: str
    task_type: str
    status: str
    input_metadata: dict[str, Any]
    settings: dict[str, Any]
    result_json: Optional[dict[str, Any]] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    duration_ms: Optional[float] = None
    created_at: datetime


class TraceEventResponse(BaseModel):
    id: str
    run_id: str
    sequence: int
    event_type: str
    timestamp: datetime
    call_id: Optional[str] = None
    duration_ms: Optional[float] = None
    attempt: Optional[int] = None
    token_usage: Optional[dict[str, Any]] = None
    payload: dict[str, Any]


class ProviderConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_name: Literal["fake", "openai"]
    model_name: str = Field(min_length=1, max_length=64)
    default_timeout_seconds: float = Field(default=15.0, gt=0.1, le=60.0)
    default_max_retries: int = Field(default=3, ge=0, le=5)


class ProviderConfigResponse(BaseModel):
    provider_name: str
    model_name: str
    default_timeout_seconds: float
    default_max_retries: int
    openai_api_key_configured: bool
    updated_at: datetime
