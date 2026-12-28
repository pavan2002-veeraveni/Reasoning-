import pytest

from app.errors import StepLimitReachedError
from app.tasks.react import run_react


def test_react_success_uses_allowlisted_tool_and_finishes(make_client):
    client, _, tracer = make_client()
    result = run_react(client, "Compute 14 * 9 using the calculator.", max_steps=6)
    assert result["mode"] == "react"
    assert result["termination"] == "explicit_finish"
    assert result["answer"] == "126"
    assert result["steps_used"] == 2
    assert result["trajectory"][0]["action"] == "calculator"
    assert result["trajectory"][0]["observation"] == "126"
    assert result["trajectory"][1]["action"] == "finish"
    assert any(e["event_type"] == "react_observation" for e in tracer.events)


def test_react_failure_stops_at_hard_step_limit(make_client):
    client, _, tracer = make_client(force_react_loop_forever=True)
    with pytest.raises(StepLimitReachedError, match="hard cap of 3 steps"):
        run_react(client, "Loop forever", max_steps=3)
    assert any(e["event_type"] == "react_step_limit_reached" for e in tracer.events)


def test_react_informational_question_uses_lookup_fact(make_client):
    client, _, _ = make_client()
    result = run_react(client, "What is the difference between HTTP 401 and 403?", max_steps=6)
    assert result["trajectory"][0]["action"] == "lookup_fact"
    assert "unauthorized" in result["answer"].lower()
    assert "forbidden" in result["answer"].lower()
    assert result["answer"] != "126"
