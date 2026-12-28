from contextlib import asynccontextmanager
import logging

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.auth.deps import seed_default_users
from app.db.database import Base, SessionLocal, engine
from app.db import models as _models  # noqa: F401

logger = logging.getLogger(__name__)
_CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = SessionLocal()
    try:
        # Ensure tables exist on fresh serverless Postgres databases; Alembic
        # remains the primary migration tool for local/Docker/CI environments.
        Base.metadata.create_all(bind=engine)
        seed_default_users(db)
    except Exception as exc:
        logger.warning("Skipping DB init/seeding during startup: %s", exc)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Topic 3 — Reasoning in Code Assessment Console",
    version="1.1.0",
    description="Full-stack RBAC assessment console for Structured Reasoning, Self-Consistency, ReAct, Verifier, and 20-item Benchmark.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
