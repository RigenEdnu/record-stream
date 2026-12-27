from __future__ import annotations

import httpx

from record_stream.adapters.kick_client import KickClient


def _mock_client(handler) -> KickClient:
    transport = httpx.MockTransport(handler)
    return KickClient(transport=transport)


def test_get_channel_live_status_and_id():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://kick.com/api/v2/channels/rezaauditore"
        return httpx.Response(
            200,
            json={
                "id": 12345,
                "slug": "rezaauditore",
                "playback_url": "https://fa723fc1b171.playback.live-video.net/live/master.m3u8",
                "livestream": {
                    "id": 999,
                    "is_live": True,
                    "session_title": "Malam Santai",
                },
            },
        )

    client = _mock_client(handler)
    info = client.get_channel_info("rezaauditore")
    assert info.channel_id == 12345
    assert info.is_live is True
    assert info.title == "Malam Santai"
    assert info.playback_url.endswith("master.m3u8")


def test_list_vods_detects_sub_only_and_duration_label():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "id": 1,
                    "session_title": "VOD Public",
                    "duration": 3725000,
                    "created_at": "2026-12-20T10:00:00Z",
                    "views": 1200,
                    "is_mature": False,
                    "video": {"uuid": "019abc00-0000-7000-8000-000000000001"},
                    "source": "",
                    "thumbnail": {"src": "https://img.example.com/1.jpg"},
                },
                {
                    "id": 2,
                    "session_title": "VOD Sub Only",
                    "duration": 185000,
                    "created_at": "2026-12-21T10:00:00Z",
                    "views": 300,
                    "subscribers_only": True,
                    "video": {"uuid": "019abc00-0000-7000-8000-000000000002"},
                },
            ],
        )

    client = _mock_client(handler)
    items = client.list_vods("rezaauditore")
    assert len(items) == 2
    assert items[0].video_id == "019abc00-0000-7000-8000-000000000001"
    assert items[0].duration_seconds == 3725
    assert items[0].duration_label == "01:02:05"
    assert items[0].is_sub_only is False
    assert items[1].duration_label == "03:05"
    assert items[1].is_sub_only is True


def test_resolve_vod_stream_url_uses_web_kick_for_uuidv7():
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://kick.com/api/v2/channels/rezaauditore":
            return httpx.Response(200, json={"id": 555, "slug": "rezaauditore", "livestream": None})
        if url == "https://web.kick.com/api/v1/channels/555/videos/019abc00-0000-7000-8000-000000000001":
            return httpx.Response(
                200,
                json={"data": {"recording_url": "https://stream.example.com/vod/master.m3u8"}},
            )
        return httpx.Response(404)

    client = _mock_client(handler)
    resolved = client.resolve_vod_stream_url(
        "https://kick.com/rezaauditore/videos/019abc00-0000-7000-8000-000000000001"
    )
    assert resolved == "https://stream.example.com/vod/master.m3u8"


def test_list_resolutions_blocks_ssrf_redirect(monkeypatch):
    import pytest

    def fake_getaddrinfo(host, port, type=0):
        if host == "cdn.example.com":
            return [(2, 1, 6, "", ("93.184.216.34", port))]
        return [(2, 1, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr("record_stream.core.validators.socket.getaddrinfo", fake_getaddrinfo)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8080/internal.m3u8"})

    client = _mock_client(handler)
    with pytest.raises(ValueError):
        client.list_resolutions("https://cdn.example.com/master.m3u8")
