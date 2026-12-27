from __future__ import annotations

from fastapi.testclient import TestClient

from record_stream.core.config import AppSettings
from record_stream.web.app import create_app


def test_open_mode_when_app_pin_unset(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log", app_pin="")
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app) as client:
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json() == {"auth_required": False, "authenticated": True, "user": "local"}
        assert client.get("/api/status").status_code == 200


def test_pin_auth_cookie_bearer_logout_and_rate_limit(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(
        data_dir=data_dir,
        save_folder=save_dir,
        log_file=data_dir / "app.log",
        app_pin="246810",
        app_user="admin",
        app_secret="test-secret-key",
    )
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app) as client:
        # Public endpoints work
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/me").json() == {
            "auth_required": True,
            "authenticated": False,
            "user": None,
        }
        # Protected route rejected
        assert client.get("/api/status").status_code == 401

        # Bearer fallback works
        bearer = client.get("/api/status", headers={"Authorization": "Bearer 246810"})
        assert bearer.status_code == 200

        # Login sets HttpOnly cookie
        login = client.post("/api/auth/login", json={"pin": "246810"})
        assert login.status_code == 200
        set_cookie = login.headers.get("set-cookie", "").lower()
        assert "record_stream_session=" in set_cookie
        assert "httponly" in set_cookie
        assert client.get("/api/status").status_code == 200

        # Logout clears session
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/status").status_code == 401

        # Brute-force rate limit triggers 429 after repeated failures
        statuses = [client.post("/api/auth/login", json={"pin": "000000"}).status_code for _ in range(6)]
        assert 401 in statuses
        assert 429 in statuses
