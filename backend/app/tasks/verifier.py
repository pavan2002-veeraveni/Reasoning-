import json
import time
from typing import Any, Optional

from app.providers.base import CallOptions
from app.providers.guarded import GuardedProviderClient
from app.schemas.reasoning import VerifierOutput
from app.tasks.structured import run_structured

VERIFIER_SYSTEM_PROMPT = (
    "You are a consistency verifier. Judge ONLY whether the proposed answer is logically supported "
    "by the supplied concise reasoning steps. Do not claim universal factual truth; express uncertainty "
    'if steps are incomplete. Reply with strict JSON: {"pass": true|false, "reason": "concise explanation"}.'
)


def run_verifier(
    client: GuardedProviderClient,
    question: str,
    *,
    proposed_steps: Optional[list[str]] = None,
    proposed_answer: Optional[str] = None,
    model: str = "gpt-4o-mini",
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    generated_candidate = False

    if not proposed_steps or not proposed_answer:
        candidate = run_structured(
            client,
            question,
            model=model,
            temperature=0.0,
            max_output_tokens=max_output_tokens,
        )
        proposed_steps = candidate["reasoning_steps"]
        proposed_answer = candidate["answer"]
        generated_candidate = True

    verifier_prompt = (
        f"Question: {question}\n"
        f"Supplied Reasoning Steps: {json.dumps(proposed_steps)}\n"
        f"Proposed Answer: {proposed_answer}\n"
        "Does the proposed answer follow from the supplied steps?"
    )
    messages = [
        {"role": "system", "content": VERIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": verifier_prompt},
    ]
    options = CallOptions(
        model=model,
        temperature=0.0,
        max_output_tokens=min(max_output_tokens, 256),
        json_mode=True,
        task_hint="verifier",
    )
    verdict, resp = client.call_validated(messages, options, VerifierOutput)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    client.tracer.record(
        "verifier_verdict",
        {
            "pass": verdict.pass_check,
            "reason": verdict.reason,
            "generated_candidate": generated_candidate,
            "disclaimer": "Checks step-to-answer consistency only; does not guarantee external factual truth.",
        },
    )

    return {
        "mode": "verifier",
        "answer": proposed_answer,
        "reasoning_steps": proposed_steps,
        "generated_candidate": generated_candidate,
        "verifier": {
            "pass": verdict.pass_check,
            "reason": verdict.reason,
            "disclaimer": "Checks consistency between supplied steps and answer, not universal factual truth.",
        },
        "latency_ms": round(elapsed_ms, 2),
        "model": resp.model,
    }
