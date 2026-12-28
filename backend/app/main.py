from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

app = FastAPI(
    title="Topic 3 — Reasoning in Code Assessment Console",
    version="1.0.0",
    description="Full-stack assessment console for Structured Reasoning, Self-Consistency, ReAct, Verifier, and 20-item Benchmark.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
