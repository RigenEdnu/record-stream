from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx

from record_stream.adapters.ia_uploader import InternetArchiveUploader, build_identifier
from record_stream.core.config import AppSettings
from record_stream.core.coordinator import WorkerCoordinator
from record_stream.core.state_store import StateStore


def test_build_identifier_matches_archive_format() -> None:
    dt = datetime(2026, 12, 26, 18, 30, 27, tzinfo=timezone.utc)
    ident = build_identifier("", Path("kick_rezaauditore_live.mp4"), channel_slug="rezaauditore", recorded_at=dt)
    assert ident == "kick-stream-rezaauditore-20261226-183027"
    assert build_identifier("kick archive!", Path("reza_live 2026.mp4")) == "kick-archive--reza_live-2026"
    assert build_identifier("", Path("simple_vod.mp4")) == "simple_vod"


def test_uploader_disabled_without_both_keys(tmp_path: Path) -> None:
    sample = tmp_path / "rec.mp4"
    sample.write_bytes(b"video")

    assert not InternetArchiveUploader("", "").enabled
    assert not InternetArchiveUploader("access", "").enabled
    assert InternetArchiveUploader("", "").enqueue_async([sample]) is None


def test_uploader_puts_file_with_matching_ia_metadata_and_optional_delete(tmp_path: Path) -> None:
    sample = tmp_path / "kick_rezaauditore_live_20261226_140421.mp4"
    sample.write_bytes(b"fake-mp4-data")
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["auto_bucket"] = request.headers.get("x-amz-auto-make-bucket")
        captured["collection"] = request.headers.get("x-archive-meta-collection")
        captured["creator"] = request.headers.get("x-archive-meta-creator")
        captured["date"] = request.headers.get("x-archive-meta-date")
        captured["title"] = request.headers.get("x-archive-meta-title")
        captured["description"] = request.headers.get("x-archive-meta-description")
        captured["mediatype"] = request.headers.get("x-archive-meta-mediatype")
        captured["body"] = request.read()
        return httpx.Response(200, text="ok")

    transport = httpx.MockTransport(handler)
    uploader = InternetArchiveUploader(
        access_key="acc123",
        secret_key="sec456",
        delete_after_upload=True,
        http_client_factory=lambda: httpx.Client(transport=transport),
    )

    dt = datetime(2026, 12, 26, 18, 30, 27, tzinfo=timezone.utc)
    url = uploader.upload_file(
        sample,
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore",
        recorded_at=dt,
    )

    assert url == "https://archive.org/details/kick-stream-rezaauditore-20261226-183027"
    assert captured["method"] == "PUT"
    assert captured["url"] == (
        "https://s3.us.archive.org/kick-stream-rezaauditore-20261226-183027/"
        "kick_rezaauditore_live_20261226_140421.mp4"
    )
    assert captured["auth"] == "LOW acc123:sec456"
    assert captured["auto_bucket"] == "1"
    assert captured["mediatype"] == "movies"
    assert captured["creator"] == "Kick Recorder"
    assert captured["collection"] == "opensource"
    assert captured["date"] == "2026-12-26"
    assert captured["title"] == "Arsip Rekaman Kick Stream rezaauditore - 26 December 2026"
    assert captured["description"] == "Pengunggahan otomatis hasil rekaman dari https://kick.com/rezaauditore."
    assert captured["body"] == b"fake-mp4-data"
    assert not sample.exists()


class _FakeRunner:
    def record_stream(self, stream_url, quality, output_ts, stop_event, mode, on_pid, on_quality, on_segment=None):
        output_ts.write_bytes(b"ts-data")
        on_pid(12345)
        on_quality(quality)
        return True, [output_ts], None

    def remux_to_mp4(self, ts_path: Path, mp4_path: Path) -> None:
        mp4_path.write_bytes(b"mp4-data")

    def request_stop(self) -> None:
        pass


class _FakeUploader:
    enabled = True

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def enqueue_async(self, paths: list[Path], title: str = "", channel_slug: str = "", source_url: str = "", recorded_at=None):
        self.calls.append(
            {
                "paths": list(paths),
                "title": title,
                "channel_slug": channel_slug,
                "source_url": source_url,
                "recorded_at": recorded_at,
            }
        )
        return None


def test_coordinator_triggers_ia_auto_upload_on_complete(tmp_path: Path) -> None:
    cfg = AppSettings(data_dir=tmp_path / "data", save_folder=tmp_path / "rec", log_file=tmp_path / "data/app.log")
    store = StateStore(cfg.data_dir)
    uploader = _FakeUploader()
    coord = WorkerCoordinator(
        settings=cfg,
        store=store,
        process_runner=_FakeRunner(),
        disk_probe=lambda _p: SimpleNamespace(total=100 * 1024**3, used=10 * 1024**3, free=90 * 1024**3),
        ia_uploader=uploader,
    )

    coord.start_vod_job(
        channel_slug="rezaauditore",
        source_url="https://kick.com/rezaauditore/videos/1",
        stream_url="https://example.com/playlist.m3u8",
        quality="480p",
        output_format="mp4",
        title="Test VOD",
        wait=True,
    )

    assert len(uploader.calls) == 1
    call = uploader.calls[0]
    assert len(call["paths"]) == 1
    assert call["paths"][0].suffix == ".mp4"
    assert call["paths"][0].exists()
    assert call["title"] == "Test VOD"
    assert call["channel_slug"] == "rezaauditore"
    assert call["source_url"] == "https://kick.com/rezaauditore/videos/1"
    assert call["recorded_at"] is not None


def test_uploader_reports_progress_during_upload_and_resets_after(tmp_path: Path) -> None:
    sample = tmp_path / "progress_test.mp4"
    payload = b"x" * (1024 * 1024 + 256 * 1024)
    sample.write_bytes(payload)
    seen_bytes: list[int] = []
    snapshots: list[dict] = []
    uploader: InternetArchiveUploader

    def handler(request: httpx.Request) -> httpx.Response:
        snap = uploader.get_status()
        if snap is not None:
            snapshots.append(snap)
        return httpx.Response(200, text="ok")

    transport = httpx.MockTransport(handler)
    uploader = InternetArchiveUploader(
        access_key="acc123",
        secret_key="sec456",
        http_client_factory=lambda: httpx.Client(transport=transport),
    )

    chunks = list(uploader._file_chunks(sample, on_chunk=seen_bytes.append))
    assert len(chunks) == 2
    assert seen_bytes == [1024 * 1024, len(payload)]

    assert uploader.get_status() is None
    uploader.upload_file(sample, channel_slug="rezaauditore")

    assert snapshots
    assert snapshots[0]["channel_slug"] == "rezaauditore"
    assert snapshots[0]["total_bytes"] == len(payload)
    assert snapshots[0]["uploaded_bytes"] == len(payload)
    assert snapshots[0]["progress_pct"] == 100.0
    assert uploader.get_status() is None
