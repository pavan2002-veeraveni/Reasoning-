from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
import json
import time
from typing import Type, TypeVar
import uuid

from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.errors import (
    OutputValidationError,
    ProviderClientError,
    ProviderTimeoutError,
    TransientProviderError,
    ValidationBudgetError,
)
from app.providers.base import CallOptions, ModelProvider, ProviderResponse
from app.tracing.tracer import TraceRecorder, prompt_metadata

T = TypeVar("T", bound=BaseModel)


def estimate_tokens(messages: list[dict[str, str]]) -> int:
    total_chars = sum(len(m.get("content", "")) for m in messages)
    return max(1, (total_chars + 3) // 4)


class GuardedProviderClient:
    """Wraps any ModelProvider with token budget, timeout, capped exponential retry, and strict validation."""

    def __init__(
        self,
        provider: ModelProvider,
        settings: Settings,
        tracer: TraceRecorder,
        *,
        max_retries: int | None = None,
        timeout_seconds: float | None = None,
        base_backoff_seconds: float = 0.15,
    ):
        self.provider = provider
        self.settings = settings
        self.tracer = tracer
        self.max_retries = settings.max_retries if max_retries is None else min(max_retries, settings.max_retries)
        self.timeout_seconds = (
            settings.call_timeout_seconds
            if timeout_seconds is None
            else min(timeout_seconds, settings.call_timeout_seconds)
        )
        self.base_backoff_seconds = base_backoff_seconds

    def call_raw(self, messages: list[dict[str, str]], options: CallOptions) -> ProviderResponse:
        call_id = str(uuid.uuid4())[:12]
        est_input_tokens = estimate_tokens(messages)
        projected_total = est_input_tokens + options.max_output_tokens

        if projected_total > self.settings.max_token_budget:
            self.tracer.record(
                "budget_rejected",
                {
                    "estimated_input_tokens": est_input_tokens,
                    "requested_output_tokens": options.max_output_tokens,
                    "projected_total": projected_total,
                    "max_token_budget": self.settings.max_token_budget,
                },
                call_id=call_id,
            )
            raise ValidationBudgetError(
                f"Projected token usage ({projected_total}) exceeds budget ({self.settings.max_token_budget})."
            )

        user_msg = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        self.tracer.record(
            "model_call_started",
            {
                "provider": self.provider.name,
                "model": options.model,
                "temperature": options.temperature,
                "task_hint": options.task_hint,
                "prompt_meta": prompt_metadata(user_msg),
            },
            call_id=call_id,
        )

        effective_timeout = min(options.timeout_seconds, self.timeout_seconds)
        last_exc: Exception | None = None

        for attempt in range(1, self.max_retries + 2):
            t0 = time.perf_counter()
            pool = ThreadPoolExecutor(max_workers=1)
            try:
                fut = pool.submit(self.provider.generate, messages, options)
                resp = fut.result(timeout=effective_timeout)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                self.tracer.record(
                    "model_call_succeeded",
                    {
                        "provider": self.provider.name,
                        "model": resp.model,
                        "response_chars": len(resp.content),
                    },
                    call_id=call_id,
                    duration_ms=elapsed_ms,
                    attempt=attempt,
                    token_usage={
                        "prompt_tokens": resp.prompt_tokens,
                        "completion_tokens": resp.completion_tokens,
                        "total_tokens": resp.total_tokens,
                    },
                )
                return resp

            except FuturesTimeout:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                last_exc = ProviderTimeoutError(
                    f"Model call timed out after {effective_timeout:.2f}s (attempt {attempt})."
                )
                self.tracer.record(
                    "model_call_timeout",
                    {"timeout_seconds": effective_timeout, "will_retry": attempt <= self.max_retries},
                    call_id=call_id,
                    duration_ms=elapsed_ms,
                    attempt=attempt,
                )
                if attempt <= self.max_retries:
                    backoff = self.base_backoff_seconds * (2 ** (attempt - 1))
                    self.tracer.record(
                        "model_call_retry_scheduled",
                        {"reason": "timeout", "backoff_seconds": round(backoff, 3), "next_attempt": attempt + 1},
                        call_id=call_id,
                        attempt=attempt,
                    )
                    time.sleep(backoff)
                    continue
                raise last_exc

            except TransientProviderError as exc:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                last_exc = exc
                self.tracer.record(
                    "model_call_transient_error",
                    {"error": exc.message, "will_retry": attempt <= self.max_retries},
                    call_id=call_id,
                    duration_ms=elapsed_ms,
                    attempt=attempt,
                )
                if attempt <= self.max_retries:
                    backoff = self.base_backoff_seconds * (2 ** (attempt - 1))
                    self.tracer.record(
                        "model_call_retry_scheduled",
                        {"reason": "transient_error", "backoff_seconds": round(backoff, 3), "next_attempt": attempt + 1},
                        call_id=call_id,
                        attempt=attempt,
                    )
                    time.sleep(backoff)
                    continue
                raise exc

            except ProviderClientError as exc:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                self.tracer.record(
                    "model_call_client_error",
                    {"error": exc.message, "retried": False},
                    call_id=call_id,
                    duration_ms=elapsed_ms,
                    attempt=attempt,
                )
                raise exc
            finally:
                # Non-blocking shutdown so timed-out provider calls return promptly
                pool.shutdown(wait=False, cancel_futures=True)

        raise last_exc or TransientProviderError("Provider call failed after retries")

    def call_validated(
        self,
        messages: list[dict[str, str]],
        options: CallOptions,
        schema: Type[T],
    ) -> tuple[T, ProviderResponse]:
        resp = self.call_raw(messages, options)
        try:
            parsed_json = json.loads(resp.content)
        except json.JSONDecodeError as exc:
            self.tracer.record(
                "output_quarantined",
                {
                    "reason": "invalid_json",
                    "error": str(exc),
                    "preview": resp.content[:120],
                },
            )
            raise OutputValidationError(f"Model returned invalid JSON: {exc.msg}") from exc

        try:
            validated = schema.model_validate(parsed_json)
        except ValidationError as exc:
            self.tracer.record(
                "output_quarantined",
                {
                    "reason": "schema_validation_failed",
                    "schema": schema.__name__,
                    "error_count": len(exc.errors()),
                    "errors": [e.get("msg", "") for e in exc.errors()[:5]],
                },
            )
            raise OutputValidationError(
                f"Model output failed {schema.__name__} validation ({len(exc.errors())} errors)."
            ) from exc

        self.tracer.record(
            "output_validated",
            {"schema": schema.__name__, "valid": True},
        )
        return validated, resp
