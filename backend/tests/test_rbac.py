from fastapi.testclient import TestClient
import pytest

from app.api import routes
from app.auth.deps import seed_default_users
from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.database import get_db
from app.errors import AuthenticationError
from app.main import app


def _make_auth_client(db_session_factory, monkeypatch):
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
    return TestClient(app)


def _login(client: TestClient, email: str, password: str) -> tuple[dict[str, str], dict]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def test_password_hashing_and_jwt_validation(monkeypatch):
    import app.auth.security as sec

    hashed = hash_password("S3curePass!")
    assert hashed != "S3curePass!"
    assert verify_password("S3curePass!", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    token = create_access_token(
        user_id="u-1",
        email="a@example.com",
        role="admin",
        secret_key="test-secret-key",
        ttl_minutes=5,
    )
    claims = decode_access_token(token, secret_key="test-secret-key")
    assert claims["sub"] == "u-1"
    assert claims["role"] == "admin"

    # Wrong secret rejected
    with pytest.raises(AuthenticationError):
        decode_access_token(token, secret_key="wrong-secret")

    # Tampered signature rejected
    with pytest.raises(AuthenticationError):
        decode_access_token(token + "tampered", secret_key="test-secret-key")

    # Expired token rejected
    real_time = sec.time.time
    monkeypatch.setattr(sec.time, "time", lambda: real_time() + 10 * 60)
    with pytest.raises(AuthenticationError, match="expired"):
        decode_access_token(token, secret_key="test-secret-key")


def test_role_based_access_control(db_session_factory, monkeypatch):
    client = _make_auth_client(db_session_factory, monkeypatch)
    try:
        admin_hdr, admin_user = _login(client, "admin@example.com", "Admin@1234")
        assessor_hdr, assessor_user = _login(client, "assessor@example.com", "Assessor@1234")
        viewer_hdr, viewer_user = _login(client, "viewer@example.com", "Viewer@1234")

        assert admin_user["role"] == "admin"
        assert "benchmark" in admin_user["allowed_tasks"]
        assert "benchmark" not in assessor_user["allowed_tasks"]
        assert viewer_user["allowed_tasks"] == []

        # Self-registration always creates least-privilege viewer
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "new@example.com", "full_name": "New User", "password": "Password123"},
        )
        assert reg.status_code == 201
        assert reg.json()["user"]["role"] == "viewer"

        # Viewer is strictly read-only
        assert client.get("/api/v1/runs", headers=viewer_hdr).status_code == 200
        assert client.get("/api/v1/config", headers=viewer_hdr).status_code == 200
        assert (
            client.post(
                "/api/v1/runs",
                headers=viewer_hdr,
                json={"task_type": "structured", "question": "2 + 2"},
            ).status_code
            == 403
        )
        assert (
            client.put(
                "/api/v1/config",
                headers=viewer_hdr,
                json={
                    "provider_name": "fake",
                    "model_name": "gpt-4o-mini",
                    "default_timeout_seconds": 15,
                    "default_max_retries": 3,
                },
            ).status_code
            == 403
        )
        assert client.get("/api/v1/users", headers=viewer_hdr).status_code == 403

        # Admin creates a run (assessor must NOT see or delete it)
        admin_run = client.post(
            "/api/v1/runs",
            headers=admin_hdr,
            json={"task_type": "structured", "question": "3 * 7", "run_sync": True},
        )
        assert admin_run.status_code == 202
        admin_run_id = admin_run.json()["id"]

        # Admin can launch benchmark; assessor cannot
        bench_denied = client.post(
            "/api/v1/runs",
            headers=assessor_hdr,
            json={"task_type": "benchmark", "benchmark_limit": 2, "run_sync": True},
        )
        assert bench_denied.status_code == 403

        bench_ok = client.post(
            "/api/v1/runs",
            headers=admin_hdr,
            json={"task_type": "benchmark", "benchmark_limit": 2, "run_sync": True},
        )
        assert bench_ok.status_code == 202
        assert bench_ok.json()["status"] == "succeeded"

        # Assessor isolation on admin's run
        assert client.get(f"/api/v1/runs/{admin_run_id}", headers=assessor_hdr).status_code == 403
        assert client.delete(f"/api/v1/runs/{admin_run_id}", headers=assessor_hdr).status_code == 403

        # Assessor can create, view, and delete own run
        own_run = client.post(
            "/api/v1/runs",
            headers=assessor_hdr,
            json={"task_type": "structured", "question": "4 + 5", "run_sync": True},
        )
        assert own_run.status_code == 202
        own_run_id = own_run.json()["id"]
        assert client.get(f"/api/v1/runs/{own_run_id}", headers=viewer_hdr).status_code == 200
        assert client.delete(f"/api/v1/runs/{own_run_id}", headers=viewer_hdr).status_code == 403
        assert client.delete(f"/api/v1/runs/{own_run_id}", headers=assessor_hdr).status_code == 200

        # Admin user management & self-protection
        users = client.get("/api/v1/users", headers=admin_hdr)
        assert users.status_code == 200
        assert len(users.json()) == 4

        assert (
            client.patch(
                f"/api/v1/users/{admin_user['id']}",
                headers=admin_hdr,
                json={"role": "viewer"},
            ).status_code
            == 400
        )
        assert client.delete(f"/api/v1/users/{admin_user['id']}", headers=admin_hdr).status_code == 400

        # Admin promotes newly registered user to assessor
        new_id = reg.json()["user"]["id"]
        promoted = client.patch(
            f"/api/v1/users/{new_id}",
            headers=admin_hdr,
            json={"role": "assessor"},
        )
        assert promoted.status_code == 200
        assert promoted.json()["role"] == "assessor"

        # Admin cannot enable openai when OPENAI_API_KEY is unset
        bad_cfg = client.put(
            "/api/v1/config",
            headers=admin_hdr,
            json={
                "provider_name": "openai",
                "model_name": "gpt-4o-mini",
                "default_timeout_seconds": 15,
                "default_max_retries": 3,
            },
        )
        assert bad_cfg.status_code == 400
        assert bad_cfg.json()["detail"]["error_code"] == "openai_key_missing"

        # Deactivated user cannot log in
        disabled = client.patch(
            f"/api/v1/users/{new_id}",
            headers=admin_hdr,
            json={"is_active": False},
        )
        assert disabled.status_code == 200
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "new@example.com", "password": "Password123"},
        )
        assert bad_login.status_code == 403
    finally:
        app.dependency_overrides.clear()
