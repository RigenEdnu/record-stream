from __future__ import annotations

from fastapi.testclient import TestClient

from record_stream.core.config import AppSettings
from record_stream.web.app import create_app


def _make_app(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok, app_pin: str = ""):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(
        data_dir=data_dir,
        save_folder=save_dir,
        log_file=data_dir / "app.log",
        app_pin=app_pin,
        app_user="admin",
        app_secret="test-secret-key",
    )
    return create_app(
        settings=settings,
        kick_client=fake_kick,
        process_runner=fake_runner,
        disk_probe=fake_disk_ok,
    )


def test_reorder_channels_updates_priorities_atomically(
    tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok
):
    app = _make_app(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok)
    with TestClient(app) as client:
        assert client.post("/api/channels", json={"url_or_slug": "westcol", "quality": "720p"}).status_code == 201
        assert client.post("/api/channels", json={"url_or_slug": "xqc", "quality": "1080p60"}).status_code == 201

        res = client.put("/api/channels/reorder", json={"order": ["  XQC ", "westcol", "rezaauditore"]})
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        items = body["items"]
        assert [(i["slug"], i["priority"]) for i in items] == [
            ("xqc", 1),
            ("westcol", 2),
            ("rezaauditore", 3),
            ("gimankladesh", 4),
        ]

        persisted = client.get("/api/channels").json()["items"]
        assert [(i["slug"], i["priority"]) for i in persisted] == [
            ("xqc", 1),
            ("westcol", 2),
            ("rezaauditore", 3),
            ("gimankladesh", 4),
        ]


def test_reorder_channels_rejects_empty_duplicate_and_unknown(
    tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok
):
    app = _make_app(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok)
    with TestClient(app) as client:
        empty = client.put("/api/channels/reorder", json={"order": []})
        assert empty.status_code == 400

        blank = client.put("/api/channels/reorder", json={"order": ["rezaauditore", "   "]})
        assert blank.status_code == 400

        dup = client.put("/api/channels/reorder", json={"order": ["rezaauditore", "REZAauditore"]})
        assert dup.status_code == 400

        unknown = client.put("/api/channels/reorder", json={"order": ["rezaauditore", "tidak_ada"]})
        assert unknown.status_code == 400

        # Order remains untouched after rejected calls
        items = client.get("/api/channels").json()["items"]
        assert [(i["slug"], i["priority"]) for i in items] == [
            ("rezaauditore", 1),
            ("gimankladesh", 2),
        ]


def test_reorder_channels_requires_auth_when_pin_set(
    tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok
):
    app = _make_app(tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok, app_pin="135790")
    with TestClient(app) as client:
        unauth = client.put("/api/channels/reorder", json={"order": ["gimankladesh", "rezaauditore"]})
        assert unauth.status_code == 401

        assert client.post("/api/auth/login", json={"pin": "135790"}).status_code == 200
        ok = client.put("/api/channels/reorder", json={"order": ["gimankladesh", "rezaauditore"]})
        assert ok.status_code == 200
        assert [(i["slug"], i["priority"]) for i in ok.json()["items"]] == [
            ("gimankladesh", 1),
            ("rezaauditore", 2),
        ]
