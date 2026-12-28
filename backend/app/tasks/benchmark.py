import statistics
import time
from typing import Any

from app.providers.base import CallOptions
from app.providers.guarded import GuardedProviderClient
from app.schemas.reasoning import PlainAnswerOutput
from app.tasks.benchmark_data import BENCHMARK_ITEMS
from app.tasks.consistency import normalize_answer, run_self_consistency
from app.tasks.structured import run_structured

PLAIN_SYSTEM_PROMPT = 'Return strict JSON with only the final answer: {"answer": "..."}.'


def _run_plain(
    client: GuardedProviderClient,
    question: str,
    *,
    model: str,
    max_output_tokens: int,
) -> tuple[str, float]:
    t0 = time.perf_counter()
    messages = [
        {"role": "system", "content": PLAIN_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    options = CallOptions(
        model=model,
        temperature=0.0,
        max_output_tokens=min(max_output_tokens, 128),
        json_mode=True,
        task_hint="plain",
    )
    validated, _ = client.call_validated(messages, options, PlainAnswerOutput)
    return validated.answer, (time.perf_counter() - t0) * 1000.0


def run_benchmark(
    client: GuardedProviderClient,
    *,
    limit: int = 20,
    samples: int = 5,
    temperature: float = 0.8,
    model: str = "gpt-4o-mini",
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    items = BENCHMARK_ITEMS[: max(1, min(limit, len(BENCHMARK_ITEMS)))]
    modes = ("plain", "structured", "consistency")
    stats: dict[str, dict[str, Any]] = {
        m: {"correct": 0, "total": len(items), "failures": 0, "latencies_ms": []}
        for m in modes
    }
    item_results: list[dict[str, Any]] = []

    for item in items:
        expected_norm = normalize_answer(item.expected_answer)
        row: dict[str, Any] = {
            "id": item.id,
            "category": item.category,
            "expected": item.expected_answer,
            "modes": {},
        }

        for mode in modes:
            try:
                if mode == "plain":
                    ans, lat = _run_plain(client, item.question, model=model, max_output_tokens=max_output_tokens)
                elif mode == "structured":
                    res = run_structured(client, item.question, model=model, temperature=0.0, max_output_tokens=max_output_tokens)
                    ans, lat = res["answer"], res["latency_ms"]
                else:
                    res = run_self_consistency(
                        client,
                        item.question,
                        samples=samples,
                        temperature=temperature,
                        model=model,
                        max_output_tokens=max_output_tokens,
                    )
                    ans, lat = res["answer"], res["latency_ms"]

                correct = normalize_answer(ans) == expected_norm
                if correct:
                    stats[mode]["correct"] += 1
                stats[mode]["latencies_ms"].append(lat)
                row["modes"][mode] = {
                    "answer": ans,
                    "correct": correct,
                    "latency_ms": round(lat, 2),
                }
            except Exception as exc:
                stats[mode]["failures"] += 1
                row["modes"][mode] = {
                    "answer": None,
                    "correct": False,
                    "error": str(exc),
                }

        item_results.append(row)

    summary: dict[str, Any] = {}
    for mode in modes:
        s = stats[mode]
        lats = s["latencies_ms"]
        summary[mode] = {
            "correct": s["correct"],
            "total": s["total"],
            "accuracy": round(s["correct"] / s["total"], 4) if s["total"] else 0.0,
            "failures": s["failures"],
            "mean_latency_ms": round(statistics.mean(lats), 2) if lats else 0.0,
            "median_latency_ms": round(statistics.median(lats), 2) if lats else 0.0,
        }

    total_ms = (time.perf_counter() - t0) * 1000.0
    client.tracer.record(
        "benchmark_completed",
        {
            "provider": client.provider.name,
            "items_evaluated": len(items),
            "summary": summary,
            "note": "Deterministic offline fake provider results" if client.provider.name == "fake" else "Live model results (variable)",
        },
        duration_ms=total_ms,
    )

    return {
        "mode": "benchmark",
        "provider": client.provider.name,
        "results_label": "deterministic_fake_provider" if client.provider.name == "fake" else "live_model_variable",
        "items_evaluated": len(items),
        "summary": summary,
        "items": item_results,
        "latency_ms": round(total_ms, 2),
    }
