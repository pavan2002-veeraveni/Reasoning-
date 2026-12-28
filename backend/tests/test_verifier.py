import pytest

from app.errors import OutputValidationError
from app.tasks.verifier import run_verifier


def test_verifier_success_pass_verdict(make_client):
    client, provider, tracer = make_client()
    result = run_verifier(client, "What is 17 * 23 + 9?")
    # 1 call to generate candidate + 1 distinct second call to verify
    assert provider.call_count == 2
    assert result["generated_candidate"] is True
    assert result["verifier"]["pass"] is True
    assert "support" in result["verifier"]["reason"].lower()
    assert any(e["event_type"] == "verifier_verdict" for e in tracer.events)


def test_verifier_success_fail_verdict_on_unsupported_answer(make_client):
    client, provider, _ = make_client()
    result = run_verifier(
        client,
        "What is 2 + 2?",
        proposed_steps=["Add 2 and 2 to get 4."],
        proposed_answer="999999",
    )
    assert provider.call_count == 1
    assert result["verifier"]["pass"] is False


def test_verifier_failure_invalid_output_schema(make_client):
    client, _, _ = make_client(force_invalid_schema=True)
    with pytest.raises(OutputValidationError):
        run_verifier(
            client,
            "What is 2 + 2?",
            proposed_steps=["Add 2 and 2."],
            proposed_answer="4",
        )
