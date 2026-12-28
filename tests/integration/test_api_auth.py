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


def test_security_headers_and_docs_disabled_by_default(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log", app_pin="")
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("referrer-policy") == "same-origin"
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404

        for asset in ("/", "/app.js", "/styles.css"):
            static_resp = client.get(asset)
            assert static_resp.status_code == 200
            assert static_resp.headers.get("cache-control") == "no-cache"


def test_cookie_secure_flag_and_csrf_origin_validation(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(
        data_dir=data_dir,
        save_folder=save_dir,
        log_file=data_dir / "app.log",
        app_pin="246810",
        app_secret="test-secret-key",
        cookie_secure=True,
    )
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app, base_url="https://testserver") as client:
        login = client.post("/api/auth/login", json={"pin": "246810"})
        assert login.status_code == 200
        set_cookie = login.headers.get("set-cookie", "").lower()
        assert "secure" in set_cookie

        # Cross-origin mutation with session cookie must be rejected
        bad_origin = client.post("/api/record/stop", headers={"Origin": "https://evil.example"})
        assert bad_origin.status_code == 403

        # Same-origin mutation passes
        good_origin = client.post("/api/record/stop", headers={"Origin": "https://testserver"})
        assert good_origin.status_code == 200


def test_bearer_auth_rate_limited(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(
        data_dir=data_dir,
        save_folder=save_dir,
        log_file=data_dir / "app.log",
        app_pin="246810",
        app_secret="test-secret-key",
    )
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app) as client:
        statuses = [
            client.get("/api/status", headers={"Authorization": "Bearer wrongpin"}).status_code
            for _ in range(6)
        ]
        assert statuses[:5] == [401, 401, 401, 401, 401]
        assert statuses[5] == 429


def test_config_default_host_loops_back_when_pin_empty(monkeypatch):
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("APP_PIN", raising=False)
    cfg_no_pin = AppSettings.from_env()
    assert cfg_no_pin.host == "127.0.0.1"
    assert cfg_no_pin.cookie_secure is False
    assert cfg_no_pin.enable_api_docs is False

    monkeypatch.setenv("APP_PIN", "123456")
    cfg_with_pin = AppSettings.from_env()
    assert cfg_with_pin.host == "0.0.0.0"


def test_upstream_errors_do_not_leak_exception_details(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log", app_pin="")

    def boom_list_vods(_slug):
        raise RuntimeError("secret-internal-url: http://10.0.0.99:9000/token=abc")

    def boom_list_res(_url):
        raise RuntimeError("secret-upstream-trace")

    fake_kick.list_vods = boom_list_vods
    fake_kick.list_resolutions = boom_list_res
    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)

    with TestClient(app) as client:
        vod_resp = client.get("/api/vod/list?channel=rezaauditore")
        assert vod_resp.status_code == 502
        assert "secret-internal-url" not in vod_resp.text

        res_resp = client.get("/api/vod/resolutions?url=https://kick.com/rezaauditore")
        assert res_resp.status_code == 502
        assert "secret-upstream-trace" not in res_resp.text
