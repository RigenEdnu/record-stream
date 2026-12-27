from __future__ import annotations

from fastapi.testclient import TestClient

from record_stream.adapters.kick_client import ChannelLiveInfo
from record_stream.core.config import AppSettings
from record_stream.core.models import VodItem
from record_stream.web.app import create_app


def test_full_api_workflow_channels_monitor_vod_recordings_logs(
    tmp_env_dirs, fake_kick, fake_runner, fake_disk_ok
):
    data_dir, save_dir = tmp_env_dirs
    settings = AppSettings(data_dir=data_dir, save_folder=save_dir, log_file=data_dir / "app.log", app_pin="")
    fake_kick.channels["rezaauditore"] = ChannelLiveInfo(
        slug="rezaauditore",
        channel_id=10,
        is_live=False,
        title="",
        playback_url=None,
    )
    fake_kick.vods["rezaauditore"] = [
        VodItem(
            video_id="019abc00-0000-7000-8000-000000000001",
            channel_slug="rezaauditore",
            title="VOD Malam",
            duration_seconds=3600,
            duration_label="01:00:00",
            created_at="2026-12-20T10:00:00Z",
            views=100,
            is_sub_only=True,
            vod_url="https://kick.com/rezaauditore/videos/019abc00-0000-7000-8000-000000000001",
        )
    ]

    app = create_app(settings=settings, kick_client=fake_kick, process_runner=fake_runner, disk_probe=fake_disk_ok)
    with TestClient(app) as client:
        # Channels preset & add & priority swap
        ch = client.get("/api/channels").json()["items"]
        assert [c["slug"] for c in ch] == ["rezaauditore", "gimankladesh"]

        swap = client.put("/api/channels/gimankladesh", json={"priority": 1})
        assert swap.status_code == 200
        after_swap = client.get("/api/channels").json()["items"]
        assert [c["slug"] for c in after_swap] == ["gimankladesh", "rezaauditore"]

        add = client.post("/api/channels", json={"url_or_slug": "https://kick.com/creator_baru", "quality": "720p"})
        assert add.status_code == 201
        assert add.json()["channel"]["slug"] == "creator_baru"

        # Monitor start & stop
        assert client.post("/api/monitor/start", json={"check_interval_seconds": 30}).status_code == 200
        assert client.get("/api/status").json()["monitor"]["enabled"] is True
        assert client.post("/api/monitor/stop", json={"stop_recording": False}).status_code == 200
        assert client.get("/api/status").json()["monitor"]["enabled"] is False

        # VOD list & queue submit
        vods = client.get("/api/vod/list?channel=rezaauditore")
        assert vods.status_code == 200
        assert vods.json()["items"][0]["is_sub_only"] is True

        res = client.get("/api/vod/resolutions?url=https://kick.com/rezaauditore/videos/019abc00-0000-7000-8000-000000000001")
        assert res.status_code == 200
        assert "480p" in res.json()["variants"]

        submit = client.post(
            "/api/queue/submit",
            json={
                "items": [
                    {
                        "vod_url": "https://kick.com/rezaauditore/videos/019abc00-0000-7000-8000-000000000001",
                        "title": "VOD Malam",
                        "channel_slug": "rezaauditore",
                    }
                ],
                "quality": "480p",
                "output_format": "mp4",
            },
        )
        assert submit.status_code == 200
        assert submit.json()["added"] == 1
        app.state.queue_runner.wait_idle(timeout=5.0)
        q_items = client.get("/api/queue").json()["items"]
        assert q_items[0]["status"] == "completed"
        assert client.post("/api/queue/clear").status_code == 200
        assert client.get("/api/queue").json()["items"] == []

        # Local recordings listing, download, delete
        recs = client.get("/api/recordings").json()["items"]
        assert len(recs) == 1
        fname = recs[0]["filename"]
        dl = client.get(f"/api/recordings/{fname}/download")
        assert dl.status_code == 200
        assert "attachment" in dl.headers.get("content-disposition", "").lower()
        assert client.delete(f"/api/recordings/{fname}").status_code == 200
        assert client.get("/api/recordings").json()["items"] == []

        # Filtered logs endpoint
        (data_dir / "app.log").write_text(
            "2026-12-27 INFO startup ok\n[download] 12.3% of 100MiB\n2026-12-27 INFO ready\n",
            encoding="utf-8",
        )
        logs = client.get("/api/logs?lines=50").json()["lines"]
        assert any("startup ok" in line for line in logs)
        assert not any("[download]" in line for line in logs)
