import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db.database import Base
from app.providers.fake_provider import DeterministicFakeProvider
from app.providers.guarded import GuardedProviderClient
from app.tracing.tracer import TraceRecorder


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        database_url="sqlite:///:memory:",
        model_provider="fake",
        openai_model="gpt-4o-mini",
        max_input_chars=2000,
        max_token_budget=4096,
        max_output_tokens=512,
        max_samples=10,
        max_react_steps=8,
        max_retries=2,
        call_timeout_seconds=2.0,
    )


@pytest.fixture
def make_client(test_settings):
    def _factory(**provider_kwargs):
        provider = DeterministicFakeProvider(**provider_kwargs)
        tracer = TraceRecorder(run_id="test-run")
        client = GuardedProviderClient(
            provider=provider,
            settings=test_settings,
            tracer=tracer,
            base_backoff_seconds=0.01,
        )
        return client, provider, tracer

    return _factory


@pytest.fixture
def db_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)
    return TestingSessionLocal
