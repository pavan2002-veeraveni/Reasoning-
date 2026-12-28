import time
from typing import Any

from app.providers.base import CallOptions
from app.providers.guarded import GuardedProviderClient
from app.schemas.reasoning import StructuredReasoningOutput

STRUCTURED_SYSTEM_PROMPT = (
    "Return a strict JSON object with exactly two keys: "
    '{"reasoning_steps": ["concise checkable step 1", "..."], "answer": "final answer"}. '
    "Keep reasoning_steps concise and verifiable. Do not include extra keys."
)


def run_structured(
    client: GuardedProviderClient,
    question: str,
    *,
    model: str = "gpt-4o-mini",
    temperature: float = 0.0,
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    messages = [
        {"role": "system", "content": STRUCTURED_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    options = CallOptions(
        model=model,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        json_mode=True,
        task_hint="structured",
    )
    validated, resp = client.call_validated(messages, options, StructuredReasoningOutput)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "mode": "structured",
        "answer": validated.answer,
        "reasoning_steps": validated.reasoning_steps,
        "validation_status": "valid",
        "latency_ms": round(elapsed_ms, 2),
        "model": resp.model,
        "token_usage": {
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "total_tokens": resp.total_tokens,
        },
    }
