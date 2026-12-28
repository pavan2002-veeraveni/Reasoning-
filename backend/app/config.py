import os
import secrets
from dataclasses import dataclass

# Ephemeral fallback when AUTH_SECRET_KEY is not set in local dev/tests.
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or "sqlite:///./reasoning_assessment.db"
    model_provider: str = os.getenv("MODEL_PROVIDER", "fake")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # Authentication & RBAC
    auth_secret_key: str = os.getenv("AUTH_SECRET_KEY", _EPHEMERAL_DEV_SECRET)
    auth_token_ttl_minutes: int = int(os.getenv("AUTH_TOKEN_TTL_MINUTES", "480"))
    seed_demo_users: bool = os.getenv("SEED_DEMO_USERS", "true").lower() in ("1", "true", "yes")

    # Hard Guardrail Caps
    max_input_chars: int = int(os.getenv("MAX_INPUT_CHARS", "2000"))
    max_token_budget: int = int(os.getenv("MAX_TOKEN_BUDGET", "4096"))
    max_output_tokens: int = int(os.getenv("MAX_OUTPUT_TOKENS", "512"))
    max_samples: int = int(os.getenv("MAX_SAMPLES", "10"))
    max_react_steps: int = int(os.getenv("MAX_REACT_STEPS", "8"))
    max_retries: int = int(os.getenv("MAX_RETRIES", "3"))
    call_timeout_seconds: float = float(os.getenv("CALL_TIMEOUT_SECONDS", "15.0"))
    max_benchmark_concurrency: int = int(os.getenv("MAX_BENCHMARK_CONCURRENCY", "4"))

    @property
    def openai_api_key_configured(self) -> bool:
        val = os.getenv("OPENAI_API_KEY", "").strip()
        return bool(val) and not val.startswith("sk-replace")

    def get_openai_api_key(self) -> str:
        """Read API key strictly from server environment at runtime."""
        return os.getenv("OPENAI_API_KEY", "").strip()


def get_settings() -> Settings:
    return Settings()
