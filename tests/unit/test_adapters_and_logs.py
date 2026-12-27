from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from record_stream.adapters.m3u8_parser import parse_master_m3u8_variants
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
        "480p",
    ]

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
