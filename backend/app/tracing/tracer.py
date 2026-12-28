import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Callable, Optional
import uuid


SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{10,}", re.IGNORECASE),
    re.compile(r"(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[^'\"\s,}]+", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Remove credential-like patterns before persisting or logging."""
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def sanitize_payload(obj: Any) -> Any:
    """Recursively redact secrets and bound overly long strings in trace payloads."""
    if isinstance(obj, str):
        clean = redact_secrets(obj)
        if len(clean) > 600:
            return clean[:600] + "...[truncated]"
        return clean
    if isinstance(obj, dict):
        sanitized = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if any(s in key_lower for s in ("api_key", "secret", "password", "authorization")):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = sanitize_payload(v)
        return sanitized
    if isinstance(obj, list):
        return [sanitize_payload(item) for item in obj[:50]]
    return obj


def prompt_metadata(text: str) -> dict[str, Any]:
    """Return privacy-preserving prompt metadata instead of raw user content."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    est_tokens = max(1, (len(text) + 3) // 4)
    return {
        "prompt_sha256": digest,
        "char_length": len(text),
        "estimated_tokens": est_tokens,
    }


class TraceRecorder:
    """Collects structured, sanitized JSON trace events correlated by run_id."""

    def __init__(
        self,
        run_id: str,
        sink: Optional[Callable[[dict[str, Any]], None]] = None,
    ):
        self.run_id = run_id
        self._sink = sink
        self._seq = 0
        self.events: list[dict[str, Any]] = []

    def record(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        call_id: Optional[str] = None,
        duration_ms: Optional[float] = None,
        attempt: Optional[int] = None,
        token_usage: Optional[dict[str, int]] = None,
    ) -> dict[str, Any]:
        self._seq += 1
        event = {
            "id": str(uuid.uuid4()),
            "run_id": self.run_id,
            "sequence": self._seq,
            "event_type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "call_id": call_id,
            "duration_ms": round(duration_ms, 2) if duration_ms is not None else None,
            "attempt": attempt,
            "token_usage": token_usage,
            "payload": sanitize_payload(payload),
        }
        self.events.append(event)
        if self._sink is not None:
            self._sink(event)
        return event
