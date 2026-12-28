from pathlib import Path
import re
import pytest

from app.config import Settings
from app.errors import ProviderClientError, ProviderTimeoutError, ValidationBudgetError
from app.providers.base import CallOptions
from app.providers.fake_provider import DeterministicFakeProvider
from app.providers.guarded import GuardedProviderClient
from app.tracing.tracer import TraceRecorder, redact_secrets


def test_guardrail_timeout_fires(test_settings):
    provider = DeterministicFakeProvider(sleep_seconds=0.35)
    tracer = TraceRecorder("timeout-test")
    client = GuardedProviderClient(
        provider=provider,
        settings=test_settings,
        tracer=tracer,
        max_retries=0,
        timeout_seconds=0.05,
    )
    with pytest.raises(ProviderTimeoutError, match="timed out"):
        client.call_raw([{"role": "user", "content": "hi"}], CallOptions(timeout_seconds=0.05))
    assert any(e["event_type"] == "model_call_timeout" for e in tracer.events)


def test_guardrail_retry_exponential_backoff_recovers(test_settings):
    provider = DeterministicFakeProvider(fail_times_transient=2)
    tracer = TraceRecorder("retry-test")
    client = GuardedProviderClient(
        provider=provider,
        settings=test_settings,
        tracer=tracer,
        max_retries=2,
        base_backoff_seconds=0.01,
    )
    resp = client.call_raw([{"role": "user", "content": "What is 2+2?"}], CallOptions(task_hint="plain"))
    assert resp.content
    retries = [e for e in tracer.events if e["event_type"] == "model_call_retry_scheduled"]
    assert len(retries) == 2
    assert retries[1]["payload"]["backoff_seconds"] > retries[0]["payload"]["backoff_seconds"]


def test_guardrail_client_error_is_not_retried(test_settings):
    provider = DeterministicFakeProvider(force_client_error=True)
    tracer = TraceRecorder("no-retry-client")
    client = GuardedProviderClient(provider=provider, settings=test_settings, tracer=tracer, max_retries=3)
    with pytest.raises(ProviderClientError):
        client.call_raw([{"role": "user", "content": "hi"}], CallOptions())
    assert provider.call_count == 1


def test_guardrail_token_budget_rejection():
    tight = Settings(max_token_budget=50, max_output_tokens=64)
    tracer = TraceRecorder("budget-test")
    client = GuardedProviderClient(provider=DeterministicFakeProvider(), settings=tight, tracer=tracer)
    with pytest.raises(ValidationBudgetError, match="exceeds budget"):
        client.call_raw([{"role": "user", "content": "x" * 400}], CallOptions(max_output_tokens=64))
    assert any(e["event_type"] == "budget_rejected" for e in tracer.events)


def test_guardrail_secret_redaction_and_repo_hygiene():
    leaked = "Authorization: Bearer sk-abc1234567890xyz api_key=supersecret123"
    cleaned = redact_secrets(leaked)
    assert "sk-abc1234567890xyz" not in cleaned
    assert "supersecret123" not in cleaned

    # Scan backend/app source files to ensure no real OpenAI keys are committed
    app_dir = Path(__file__).resolve().parents[1] / "app"
    secret_re = re.compile(r"sk-(?!replace)[A-Za-z0-9]{20,}")
    for py_file in app_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert not secret_re.search(text), f"Potential secret found in {py_file}"
