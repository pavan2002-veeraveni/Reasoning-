import collections
import re
import time
from typing import Any

from app.errors import OutputValidationError
from app.providers.base import CallOptions
from app.providers.guarded import GuardedProviderClient
from app.schemas.reasoning import StructuredReasoningOutput
from app.tasks.structured import STRUCTURED_SYSTEM_PROMPT

TIE_POLICY = "lexicographical_normalized_answer"


def normalize_answer(raw: str) -> str:
    """Normalize answer strings for consistent majority voting."""
    s = raw.strip().lower()
    s = s.replace("$", "").replace(",", "")
    s = re.sub(r"\s+", " ", s)
    # Normalize trailing .0 on numeric strings (e.g. '42.0' -> '42')
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def run_self_consistency(
    client: GuardedProviderClient,
    question: str,
    *,
    samples: int = 5,
    temperature: float = 0.8,
    model: str = "gpt-4o-mini",
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    votes: collections.Counter[str] = collections.Counter()
    sample_records: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0

    for i in range(samples):
        messages = [
            {"role": "system", "content": STRUCTURED_SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ]
        options = CallOptions(
            model=model,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            json_mode=True,
            sample_index=i,
            task_hint="consistency",
        )
        try:
            validated, resp = client.call_validated(messages, options, StructuredReasoningOutput)
            norm = normalize_answer(validated.answer)
            votes[norm] += 1
            valid_count += 1
            sample_records.append(
                {
                    "sample_index": i,
                    "status": "valid",
                    "raw_answer": validated.answer,
                    "normalized_answer": norm,
                    "reasoning_steps": validated.reasoning_steps,
                    "total_tokens": resp.total_tokens,
                }
            )
        except OutputValidationError as exc:
            invalid_count += 1
            sample_records.append(
                {
                    "sample_index": i,
                    "status": "invalid",
                    "error": exc.message,
                }
            )

    if valid_count == 0:
        raise OutputValidationError(
            f"All {samples} self-consistency samples failed validation."
        )

    # Deterministic tie-breaking: highest count first, then lexicographical normalized answer
    ranked = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
    winner, winner_votes = ranked[0]
    tied_answers = [ans for ans, cnt in ranked if cnt == winner_votes]
    is_tie = len(tied_answers) > 1

    confidence = round(winner_votes / valid_count, 4)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    client.tracer.record(
        "consistency_vote_summary",
        {
            "samples_requested": samples,
            "valid_samples": valid_count,
            "invalid_samples": invalid_count,
            "temperature": temperature,
            "vote_spread": dict(ranked),
            "winner": winner,
            "winner_votes": winner_votes,
            "is_tie": is_tie,
            "tied_answers": tied_answers if is_tie else [],
            "tie_policy": TIE_POLICY,
            "confidence": confidence,
        },
    )

    return {
        "mode": "consistency",
        "answer": winner,
        "confidence": confidence,
        "samples_requested": samples,
        "valid_samples": valid_count,
        "invalid_samples": invalid_count,
        "temperature": temperature,
        "vote_spread": dict(ranked),
        "is_tie": is_tie,
        "tied_answers": tied_answers if is_tie else [],
        "tie_policy": TIE_POLICY,
        "samples": sample_records,
        "latency_ms": round(elapsed_ms, 2),
    }
