from __future__ import annotations

import pytest

from record_stream.core.validators import (
    is_valid_m3u8_url,
    normalize_kick_channel_slug,
    normalize_kick_target,
    sanitize_filename,
    resolve_safe_recording_path,
    validate_public_http_url,
)


def test_normalize_kick_channel_slug_accepts_slug_and_url():
    assert normalize_kick_channel_slug("RezaAuditore") == "rezaauditore"
    assert normalize_kick_channel_slug("https://kick.com/gimankladesh") == "gimankladesh"
    assert normalize_kick_channel_slug("https://www.kick.com/user_01?ref=1") == "user_01"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "https://twitch.tv/rezaauditore",
        "https://kick.com/",
        "https://kick.com/a/videos/123",
        "../etc/passwd",
        "bad slug!",
    ],
)
def test_normalize_kick_channel_slug_rejects_invalid(bad):
    with pytest.raises(ValueError):
        normalize_kick_channel_slug(bad)


def test_normalize_kick_target_live_vod_and_m3u8(monkeypatch):
    monkeypatch.setattr(
        "record_stream.core.validators.socket.getaddrinfo",
        lambda host, port, type=0: [(2, 1, 6, "", ("93.184.216.34", port))],
    )
    assert normalize_kick_target("https://kick.com/rezaauditore", "live") == "https://kick.com/rezaauditore"
    assert normalize_kick_target("rezaauditore", "live") == "https://kick.com/rezaauditore"
    assert (
        normalize_kick_target("https://kick.com/rezaauditore/videos/019abc-def", "vod")
        == "https://kick.com/rezaauditore/videos/019abc-def"
    )
    assert (
        normalize_kick_target("https://stream.example.com/master.m3u8?tok=1", "vod")
        == "https://stream.example.com/master.m3u8?tok=1"
    )


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1/live.m3u8",
        "http://localhost/live.m3u8",
        "http://169.254.169.254/latest/meta-data/live.m3u8",
        "http://10.0.0.5/live.m3u8",
        "http://192.168.1.10/live.m3u8",
        "http://[::1]/live.m3u8",
    ],
)
def test_validate_public_http_url_blocks_non_global_ips(bad_url):
    with pytest.raises(ValueError):
        validate_public_http_url(bad_url)


def test_validate_public_http_url_blocks_dns_resolving_to_private_ip(monkeypatch):
    monkeypatch.setattr(
        "record_stream.core.validators.socket.getaddrinfo",
        lambda host, port, type=0: [(2, 1, 6, "", ("127.0.0.1", port))],
    )
    with pytest.raises(ValueError):
        normalize_kick_target("https://evil.example.com/master.m3u8", "live")


def test_normalize_kick_target_rejects_non_kick_non_m3u8():
    with pytest.raises(ValueError):
        normalize_kick_target("https://youtube.com/watch?v=123", "vod")
    with pytest.raises(ValueError):
        normalize_kick_target("file:///etc/passwd", "live")


def test_is_valid_m3u8_url():
    assert is_valid_m3u8_url("https://cdn.example.com/live/master.m3u8?sig=abc")
    assert not is_valid_m3u8_url("http://")
    assert not is_valid_m3u8_url("https://kick.com/rezaauditore")


def test_sanitize_filename_and_safe_path(tmp_path):
    assert sanitize_filename("rezaauditore_live_20261227.mp4") == "rezaauditore_live_20261227.mp4"
    with pytest.raises(ValueError):
        sanitize_filename("../secret.mp4")
    with pytest.raises(ValueError):
        sanitize_filename("sub/file.mp4")
    with pytest.raises(ValueError):
        sanitize_filename("file.txt")

    target = resolve_safe_recording_path(tmp_path, "clip.mp4")
    assert target == (tmp_path / "clip.mp4").resolve()
