from fastapi.testclient import TestClient

from app.api import routes
from app.auth.deps import seed_default_users
from app.db.database import get_db
from app.main import app


def test_api_end_to_end_run_and_traces(db_session_factory, monkeypatch):
    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    with db_session_factory() as db:
        seed_default_users(db)

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(routes, "SessionLocal", db_session_factory)
    client = TestClient(app)

    try:
        # Health is public
        r = client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert r.json()["auth_enabled"] is True

        # Protected endpoints require auth
        unauth = client.post(
            "/api/v1/runs",
            json={"task_type": "structured", "question": "What is 17 * 23 + 9?"},
        )
        assert unauth.status_code == 401

        # Login as seeded admin
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.com", "password": "Admin@1234"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create structured run synchronously
        r = client.post(
            "/api/v1/runs",
            headers=headers,
            json={
                "task_type": "structured",
                "question": "What is 17 * 23 + 9?",
                "run_sync": True,
            },
        )
        assert r.status_code == 202
        data = r.json()
        assert data["status"] == "succeeded"
        assert data["result_json"]["answer"] == "400"
        run_id = data["id"]

        # Fetch traces
        tr = client.get(f"/api/v1/runs/{run_id}/traces", headers=headers)
        assert tr.status_code == 200
        events = tr.json()
        assert len(events) >= 3

        # Reject blank question
        bad = client.post(
            "/api/v1/runs",
            headers=headers,
            json={"task_type": "structured", "question": "   ", "run_sync": True},
        )
        assert bad.status_code == 422

        # Delete run
        dl = client.delete(f"/api/v1/runs/{run_id}", headers=headers)
        assert dl.status_code == 200
        assert dl.json()["deleted"] is True
    finally:
        app.dependency_overrides.clear()
