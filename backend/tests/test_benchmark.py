import pytest

from app.errors import ValidationBudgetError
from app.tasks.benchmark import run_benchmark
from app.tasks.benchmark_data import BENCHMARK_ITEMS


def test_benchmark_20_items_three_modes_success(make_client):
    assert len(BENCHMARK_ITEMS) == 20
    client, _, tracer = make_client()
    result = run_benchmark(client, limit=20, samples=5, temperature=0.8)
    assert result["items_evaluated"] == 20
    assert result["results_label"] == "deterministic_fake_provider"
    for mode in ("plain", "structured", "consistency"):
        summary = result["summary"][mode]
        assert summary["total"] == 20
        assert 0.0 <= summary["accuracy"] <= 1.0
        assert summary["mean_latency_ms"] >= 0.0
        assert summary["median_latency_ms"] >= 0.0
    # In our deterministic fake provider, consistency >= structured >= plain
    assert result["summary"]["consistency"]["accuracy"] >= result["summary"]["plain"]["accuracy"]
    assert any(e["event_type"] == "benchmark_completed" for e in tracer.events)


def test_benchmark_failure_budget_rejected(test_settings):
    from app.config import Settings
    from app.providers.fake_provider import DeterministicFakeProvider
    from app.providers.guarded import GuardedProviderClient
    from app.tracing.tracer import TraceRecorder

    tight_settings = Settings(max_token_budget=10, max_output_tokens=512)
    client = GuardedProviderClient(
        provider=DeterministicFakeProvider(),
        settings=tight_settings,
        tracer=TraceRecorder("tight-bench"),
    )
    # Benchmark catches per-item failures and records them cleanly without crashing
    res = run_benchmark(client, limit=2, samples=3)
    assert res["summary"]["plain"]["failures"] == 2
    assert res["summary"]["structured"]["failures"] == 2
