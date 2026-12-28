import pytest

from app.errors import OutputValidationError
from app.tasks.consistency import normalize_answer, run_self_consistency


def test_consistency_success_default_n5_temp08(make_client):
    client, provider, tracer = make_client()
    result = run_self_consistency(client, "What is 17 * 23 + 9?", samples=5, temperature=0.8)
    assert provider.call_count == 5
    assert result["samples_requested"] == 5
    assert result["valid_samples"] == 5
    assert result["temperature"] == 0.8
    assert result["answer"] == "400"
    assert result["vote_spread"] == {"400": 4, "401": 1}
    assert result["confidence"] == 0.8
    assert result["is_tie"] is False
    assert any(e["event_type"] == "consistency_vote_summary" for e in tracer.events)


def test_consistency_tie_policy_is_deterministic(make_client):
    client, _, _ = make_client(force_tie=True)
    result = run_self_consistency(client, "What is 17 * 23 + 9?", samples=5, temperature=0.8)
    assert result["is_tie"] is True
    assert len(result["tied_answers"]) == 2
    assert result["answer"] == sorted(result["tied_answers"])[0]
    assert result["confidence"] == 0.4


def test_consistency_failure_all_samples_invalid(make_client):
    client, _, _ = make_client(force_invalid_schema=True)
    with pytest.raises(OutputValidationError, match="All 5 self-consistency samples failed"):
        run_self_consistency(client, "What is 2 + 2?", samples=5, temperature=0.8)


def test_normalize_answer_variants():
    assert normalize_answer(" $42.00 ") == "42"
    assert normalize_answer("1,200") == "1200"
    assert normalize_answer("  Yes ") == "yes"
