# Demo Video Recording Checklist (Loom / YouTube)

1. **Repository & Secret Hygiene (30s)**
   - Show folder structure (`backend/`, `frontend/`, `traces/`, `README.md`).
   - Run `grep -rnE "sk-(?!replace)[A-Za-z0-9]{20,}" backend/app frontend/src` to confirm zero hardcoded secrets.
2. **Offline Automated Tests (45s)**
   - Run `cd backend && pytest -v` and highlight all passing success/failure tests for all 5 tasks and guardrails.
3. **Database Migration & Startup (30s)**
   - Run `alembic upgrade head` and `uvicorn app.main:app --reload --port 8000`.
   - Start frontend (`cd frontend && npm run dev`) and open `http://localhost:5173`.
4. **Live Walkthrough of All 5 Tasks in UI (2m)**
   - Run **Structured Reasoning Summary** -> inspect validated steps & trace timeline.
   - Run **Self-Consistency (n=5, T=0.8)** -> highlight vote spread & confidence.
   - Run **ReAct** -> highlight Thought, allowlisted `calculator` Action, Observation, and `finish`.
   - Run **Verifier** -> highlight distinct second model call & pass/fail reason.
   - Run **Benchmark (20 items)** -> show comparison table (accuracy, mean/median latency).
5. **Trace & Guardrail Evidence (30s)**
   - Open `traces/trace_04_guardrail_failures.json` to show timeout, retry backoff, budget rejection, quarantine, and step-limit events.
