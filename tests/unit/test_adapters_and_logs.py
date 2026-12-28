from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from record_stream.adapters.m3u8_parser import (
    count_m3u8_segments,
    parse_master_m3u8_variant_url,
    parse_master_m3u8_variants,
)
from record_stream.adapters.process_runner import ProcessRunner
from record_stream.core.logging_setup import is_spam_line, read_filtered_logs


def test_parse_master_m3u8_variants_orders_and_dedupes() -> None:
    playlist = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720,FRAME-RATE=60.0
720p60.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080,FRAME-RATE=60.0
1080p60.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1200000,RESOLUTION=852x480,FRAME-RATE=30.0
480p.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1100000,RESOLUTION=852x480,FRAME-RATE=29.97
480p_alt.m3u8
"""
    assert parse_master_m3u8_variants(playlist) == ["best", "1080p60", "720p60", "480p", "worst"]


def test_parse_master_m3u8_variants_empty_or_invalid() -> None:
    assert parse_master_m3u8_variants("") == ["best", "worst"]
    assert parse_master_m3u8_variants("#EXTM3U\n#EXTINF:6,\nseg.ts\n") == ["best", "worst"]


def test_read_filtered_logs_strips_spam_and_limits_tail(tmp_path: Path) -> None:
    log_file = tmp_path / "app.log"
    lines = [
        "2026-12-27 [INFO] start monitor",
        "[download] 12.3% of 100MiB",
        "frame= 120 fps=30 q=28.0 size= 1024kB time=00:00:04.00",
        "Opening 'https://cdn.example/segment_1.ts' for reading",
        "Added segment 42",
        "2026-12-27 [INFO] job finished",
    ]
    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert is_spam_line(lines[1]) is True
    assert is_spam_line(lines[0]) is False
    assert read_filtered_logs(log_file, lines=10) == [
        "2026-12-27 [INFO] start monitor",
        "2026-12-27 [INFO] job finished",
    ]


def test_process_runner_build_cmd_and_remux(tmp_path: Path, monkeypatch) -> None:
    runner = ProcessRunner(streamlink_bin="streamlink-custom", ffmpeg_bin="ffmpeg-custom", max_reconnects=1)
    ts_path = tmp_path / "sample.ts"
    mp4_path = tmp_path / "out" / "sample.mp4"

    cmd = runner._build_streamlink_cmd("https://kick.com/rezaauditore", "480p", ts_path)
    assert cmd == [
        "streamlink-custom",
        "--force",
        "--output",
        str(ts_path),
        "https://kick.com/rezaauditore",
        "480p,720p60,360p,best",
    ]

    cmd_720p = runner._build_streamlink_cmd("https://kick.com/rezaauditore", "720p", ts_path)
    assert cmd_720p[-1] == "720p,720p60,480p,best"

    mock_run = MagicMock(return_value=MagicMock(returncode=0, stderr=""))
    monkeypatch.setattr("record_stream.adapters.process_runner.subprocess.run", mock_run)
    runner.remux_to_mp4(ts_path, mp4_path)
    called_cmd = mock_run.call_args[0][0]
    assert called_cmd[0] == "ffmpeg-custom"
    assert "-c" in called_cmd and "copy" in called_cmd
    assert "+faststart" in called_cmd
    assert mp4_path.parent.exists()


def test_process_runner_remux_error_raises(tmp_path: Path, monkeypatch) -> None:
    runner = ProcessRunner()
    monkeypatch.setattr(
        "record_stream.adapters.process_runner.subprocess.run",
        MagicMock(return_value=MagicMock(returncode=1, stderr="bad ts")),
    )
    try:
        runner.remux_to_mp4(tmp_path / "a.ts", tmp_path / "a.mp4")
        raise AssertionError("Expected RuntimeError")
    except RuntimeError as exc:
        assert "bad ts" in str(exc)


def test_parse_variant_url_and_count_vod_segments() -> None:
    master = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720,FRAME-RATE=60.0
720p60/playlist.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=1200000,RESOLUTION=852x480,FRAME-RATE=30.0
480p/playlist.m3u8
"""
    assert parse_master_m3u8_variant_url(master, "best") == "720p60/playlist.m3u8"
    assert parse_master_m3u8_variant_url(master, "480p") == "480p/playlist.m3u8"
    assert parse_master_m3u8_variant_url(master, "worst") == "480p/playlist.m3u8"
    assert parse_master_m3u8_variant_url(master, "360p") == "720p60/playlist.m3u8"

    vod_playlist = """#EXTM3U
#EXTINF:6.0,
seg0.ts
#EXTINF:6.0,
seg1.ts
#EXTINF:3.5,
seg2.ts
#EXT-X-ENDLIST
"""
    live_playlist = """#EXTM3U
#EXTINF:6.0,
seg0.ts
"""
    assert count_m3u8_segments(vod_playlist) == 3
    assert count_m3u8_segments(live_playlist) is None


def test_process_runner_vod_cmd_and_segment_progress(tmp_path: Path) -> None:
    import io
    from types import SimpleNamespace

    runner = ProcessRunner(streamlink_bin="streamlink-custom")
    ts_path = tmp_path / "vod.ts"
    cmd = runner._build_streamlink_cmd("https://example.com/vod.m3u8", "480p", ts_path, mode="vod")
    assert "--loglevel" in cmd and "debug" in cmd

    seen_counts: list[int] = []
    seen_quality: list[str] = []
    fake_stdout = io.StringIO(
        "\n".join(
            [
                "[cli][info] Opening stream: 480p (hls)",
                "[stream.hls][debug] Segment 0 complete",
                "[stream.hls][debug] Segment 0 complete",
                "[stream.hls][debug] Segment 1 complete",
            ]
        )
        + "\n"
    )
    runner._drain_output(
        SimpleNamespace(stdout=fake_stdout),
        on_quality=seen_quality.append,
        on_segment=seen_counts.append,
    )
    assert seen_quality == ["480p"]
    assert seen_counts == [1, 2]
