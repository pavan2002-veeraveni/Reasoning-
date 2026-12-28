"""Single-command CLI runner for all five Topic 3 assessment tasks.

Usage examples (from backend/):
  python -m cli.run_task structured --question "What is 17 * 23 + 9?"
  python -m cli.run_task consistency --question "What is 25% of 240?" --samples 5
  python -m cli.run_task react --question "Compute 14 * 9 using a tool."
  python -m cli.run_task verifier --question "What is 17 * 23 + 9?"
  python -m cli.run_task benchmark --limit 20
"""
import argparse
import json
from pathlib import Path
import uuid

from app.config import get_settings
from app.providers.guarded import GuardedProviderClient
from app.services.runner import build_provider
from app.tasks.benchmark import run_benchmark
from app.tasks.consistency import run_self_consistency
from app.tasks.react import run_react
from app.tasks.structured import run_structured
from app.tasks.verifier import run_verifier
from app.tracing.tracer import TraceRecorder


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Topic 3 Reasoning Assessment tasks.")
    parser.add_argument("task", choices=["structured", "consistency", "react", "verifier", "benchmark"])
    parser.add_argument("--question", default="What is 17 * 23 + 9?")
    parser.add_argument("--provider", choices=["fake", "openai"], default=None)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--trace-out", default=None, help="Optional path to save sanitized JSON trace.")
    args = parser.parse_args()

    settings = get_settings()
    provider_name = args.provider or settings.model_provider
    provider = build_provider(provider_name, settings)
    run_id = f"cli-{args.task}-{str(uuid.uuid4())[:8]}"
    tracer = TraceRecorder(run_id=run_id)
    client = GuardedProviderClient(provider=provider, settings=settings, tracer=tracer)

    if args.task == "structured":
        result = run_structured(client, args.question, model=settings.openai_model)
    elif args.task == "consistency":
        result = run_self_consistency(
            client, args.question, samples=args.samples, temperature=args.temperature, model=settings.openai_model
        )
    elif args.task == "react":
        result = run_react(client, args.question, max_steps=args.max_steps, model=settings.openai_model)
    elif args.task == "verifier":
        result = run_verifier(client, args.question, model=settings.openai_model)
    else:
        result = run_benchmark(client, limit=args.limit, samples=args.samples, temperature=args.temperature, model=settings.openai_model)

    print(json.dumps({"run_id": run_id, "result": result}, indent=2))

    if args.trace_out:
        out_path = Path(args.trace_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps({"run_id": run_id, "task": args.task, "result": result, "events": tracer.events}, indent=2),
            encoding="utf-8",
        )
        print(f"Saved sanitized trace to {out_path}")


if __name__ == "__main__":
    main()
