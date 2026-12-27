from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import pytest

from record_stream.adapters.kick_client import ChannelLiveInfo
from record_stream.core.models import VodItem


class FakeKickClient:
    def __init__(self) -> None:
        self.channels: dict[str, ChannelLiveInfo] = {}
        self.vods: dict[str, list[VodItem]] = {}
        self.resolved_urls: dict[str, str] = {}

    def get_channel_info(self, slug_or_url: str) -> ChannelLiveInfo:
        slug = slug_or_url.rstrip("/").split("/")[-1].lower()
        return self.channels.get(
            slug,
            ChannelLiveInfo(slug=slug, channel_id=1, is_live=False, title="", playback_url=None),
        )

    def list_vods(self, slug_or_url: str) -> list[VodItem]:
        slug = slug_or_url.rstrip("/").split("/")[-1].lower()
        return list(self.vods.get(slug, []))

    def resolve_vod_stream_url(self, vod_url: str) -> str:
        if vod_url in self.resolved_urls:
            return self.resolved_urls[vod_url]
        return f"https://stream.example.com/resolved/{vod_url.split('/')[-1]}.m3u8"

    def list_resolutions(self, url: str) -> list[str]:
        return ["best", "1080p60", "720p60", "480p", "worst"]

    def get_vod_total_segments(self, stream_url: str, quality: str = "best") -> Optional[int]:
        return None


@dataclass
class FakeProcessRunner:
    calls: list[tuple[str, str, Path, str]] = field(default_factory=list)
    remux_calls: list[tuple[Path, Path]] = field(default_factory=list)
    on_start: Optional[Callable[[str, Path, object], None]] = None
    should_fail_urls: set[str] = field(default_factory=set)
    detected_quality: str = "480p"

    def request_stop(self) -> None:
        return None

    def record_stream(
        self,
        stream_url: str,
        quality: str,
        output_ts: Path,
        stop_event,
        mode: str = "live",
        on_pid=None,
        on_quality=None,
        on_segment=None,
    ):
        self.calls.append((stream_url, quality, output_ts, mode))
        if on_pid:
            on_pid(4242)
        if on_quality:
            on_quality(self.detected_quality)
        if stream_url in self.should_fail_urls:
            return False, [], "Simulated download failure"
        output_ts.parent.mkdir(parents=True, exist_ok=True)
        output_ts.write_bytes(b"fake-ts-data" * 100)
        if self.on_start:
            self.on_start(stream_url, output_ts, stop_event)
        return True, [output_ts], None

    def remux_to_mp4(self, ts_path: Path, mp4_path: Path) -> None:
        self.remux_calls.append((ts_path, mp4_path))
        mp4_path.parent.mkdir(parents=True, exist_ok=True)
        mp4_path.write_bytes(ts_path.read_bytes())


@pytest.fixture
def tmp_env_dirs(tmp_path: Path) -> tuple[Path, Path]:
    data_dir = tmp_path / "data"
    save_dir = tmp_path / "recordings"
    data_dir.mkdir(parents=True, exist_ok=True)
    save_dir.mkdir(parents=True, exist_ok=True)
    return data_dir, save_dir


@pytest.fixture
def fake_kick() -> FakeKickClient:
    return FakeKickClient()


@pytest.fixture
def fake_runner() -> FakeProcessRunner:
    return FakeProcessRunner()


@pytest.fixture
def fake_disk_ok():
    return lambda _path: shutil._ntuple_diskusage(total=100 * 1024**3, used=20 * 1024**3, free=80 * 1024**3)
