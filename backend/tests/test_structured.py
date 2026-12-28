import pytest

from app.errors import OutputValidationError
from app.tasks.structured import run_structured


def test_structured_success(make_client):
    client, _, tracer = make_client()
    result = run_structured(client, "What is 17 * 23 + 9?")
    assert result["mode"] == "structured"
    assert result["answer"] == "400"
    assert isinstance(result["reasoning_steps"], list)
    assert len(result["reasoning_steps"]) >= 1
    assert result["validation_status"] == "valid"
    assert any(e["event_type"] == "output_validated" for e in tracer.events)


def test_structured_failure_malformed_json_quarantined(make_client):
    client, _, tracer = make_client(force_malformed_json=True)
    with pytest.raises(OutputValidationError, match="invalid JSON"):
        run_structured(client, "What is 17 * 23 + 9?")
    assert any(e["event_type"] == "output_quarantined" for e in tracer.events)


def test_structured_failure_invalid_schema_quarantined(make_client):
    client, _, tracer = make_client(force_invalid_schema=True)
    with pytest.raises(OutputValidationError, match="StructuredReasoningOutput"):
        run_structured(client, "What is 17 * 23 + 9?")
    assert any(
        e["event_type"] == "output_quarantined" and e["payload"]["reason"] == "schema_validation_failed"
        for e in tracer.events
    )
