from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Optional

from record_stream.adapters.kick_client import KickClient
from record_stream.core.coordinator import ConflictError, InsufficientDiskError, WorkerCoordinator
from record_stream.core.models import MonitoredChannel, MonitoredChannelConfig, utc_now
from record_stream.core.state_store import StateStore

logger = logging.getLogger("record_stream.monitor")


class MonitorService:
    def __init__(
        self,
        store: StateStore,
        kick_client: KickClient,
        coordinator: WorkerCoordinator,
    ) -> None:
        self.store = store
        self.kick_client = kick_client
        self.coordinator = coordinator

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._runtime_status: dict[str, dict] = {}
        self._last_scan_at: Optional[datetime] = None

    @property
    def last_scan_at(self) -> Optional[datetime]:
        with self._lock:
            return self._last_scan_at

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self, check_interval_seconds: Optional[int] = None) -> None:
        state = self.store.load_monitor_state()
        enabled_channels = [c for c in state.channels if c.enabled]
        if not enabled_channels:
            raise ValueError("Tidak ada channel berstatus enabled untuk dipantau.")
        if check_interval_seconds is not None:
            state.check_interval_seconds = max(10, int(check_interval_seconds))
        state.monitor_enabled = True
        self.store.save_monitor_state(state)

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event = threading.Event()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="kick-monitor")
            self._thread.start()
        logger.info("Monitor live dimulai (interval=%ds).", state.check_interval_seconds)

    def stop(self, stop_recording: bool = False) -> None:
        state = self.store.load_monitor_state()
        state.monitor_enabled = False
        self.store.save_monitor_state(state)

        with self._lock:
            self._stop_event.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)
        if stop_recording:
            self.coordinator.stop_active_job()
        logger.info("Monitor live dihentikan (stop_recording=%s).", stop_recording)

    def list_channels(self) -> list[MonitoredChannel]:
        state = self.store.load_monitor_state()
        with self._lock:
            runtime = dict(self._runtime_status)
        items: list[MonitoredChannel] = []
        for cfg in sorted(state.channels, key=lambda c: c.priority):
            meta = runtime.get(cfg.slug, {})
            items.append(
                MonitoredChannel(
                    **cfg.model_dump(),
                    url=f"https://kick.com/{cfg.slug}",
                    is_live=bool(meta.get("is_live", False)),
                    last_checked_at=meta.get("last_checked_at"),
                    last_error=meta.get("last_error"),
                )
            )
        return items

    def update_channel(
        self,
        slug: str,
        *,
        enabled: Optional[bool] = None,
        quality: Optional[str] = None,
        output_format: Optional[str] = None,
        priority: Optional[int] = None,
    ) -> Optional[MonitoredChannel]:
        state = self.store.load_monitor_state()
        target: Optional[MonitoredChannelConfig] = next(
            (c for c in state.channels if c.slug == slug.lower()),
            None,
        )
        if target is None:
            return None

        if enabled is not None:
            target.enabled = enabled
        if quality is not None and quality.strip():
            target.quality = quality.strip()
        if output_format in ("mp4", "ts"):
            target.output_format = output_format  # type: ignore[assignment]
        if priority is not None and priority >= 1 and priority != target.priority:
            other = next((c for c in state.channels if c.priority == priority and c.slug != target.slug), None)
            if other is not None:
                other.priority, target.priority = target.priority, priority
            else:
                target.priority = priority

        state.channels.sort(key=lambda c: c.priority)
        self.store.save_monitor_state(state)
        return next((c for c in self.list_channels() if c.slug == target.slug), None)

    def add_channel(
        self,
        slug: str,
        priority: Optional[int] = None,
        quality: str = "480p",
        output_format: str = "mp4",
        enabled: bool = True,
    ) -> MonitoredChannel:
        state = self.store.load_monitor_state()
        if any(c.slug == slug for c in state.channels):
            raise ConflictError(f"Channel '{slug}' sudah terdaftar.")
        next_priority = priority if priority and priority >= 1 else (max((c.priority for c in state.channels), default=0) + 1)
        if any(c.priority == next_priority for c in state.channels):
            next_priority = max((c.priority for c in state.channels), default=0) + 1
        fmt = output_format if output_format in ("mp4", "ts") else "mp4"
        cfg = MonitoredChannelConfig(
            slug=slug,
            display_name=slug,
            priority=next_priority,
            enabled=enabled,
            quality=quality or "480p",
            output_format=fmt,  # type: ignore[arg-type]
        )
        state.channels.append(cfg)
        state.channels.sort(key=lambda c: c.priority)
        self.store.save_monitor_state(state)
        return next(c for c in self.list_channels() if c.slug == slug)

    def reorder_channels(self, order: list[str]) -> list[MonitoredChannel]:
        if not order:
            raise ValueError("Daftar urutan channel tidak boleh kosong.")
        normalized: list[str] = []
        for s in order:
            if not isinstance(s, str) or not s.strip():
                raise ValueError("Daftar urutan channel mengandung nilai kosong.")
            normalized.append(s.strip().lower())
        if len(set(normalized)) != len(normalized):
            raise ValueError("Daftar urutan channel mengandung duplikat.")

        state = self.store.load_monitor_state()
        by_slug = {c.slug.lower(): c for c in sorted(state.channels, key=lambda c: c.priority)}
        unknown = [s for s in normalized if s not in by_slug]
        if unknown:
            raise ValueError(f"Slug channel tidak dikenal: {', '.join(unknown)}.")

        ordered = [by_slug[s] for s in normalized]
        seen = set(normalized)
        ordered.extend(c for c in sorted(state.channels, key=lambda c: c.priority) if c.slug.lower() not in seen)

        for idx, cfg in enumerate(ordered, start=1):
            cfg.priority = idx

        state.channels = ordered
        self.store.save_monitor_state(state)
        return self.list_channels()

    def scan_once(self) -> Optional[str]:
        """Check enabled channels in priority order and start/preempt if needed."""
        state = self.store.load_monitor_state()
        now = utc_now()
        with self._lock:
            self._last_scan_at = now

        if self.coordinator.paused_for_vod:
            return None

        enabled = sorted((c for c in state.channels if c.enabled), key=lambda c: c.priority)
        live_candidates: list[tuple[MonitoredChannelConfig, str, str]] = []

        for cfg in enabled:
            try:
                info = self.kick_client.get_channel_info(cfg.slug)
                with self._lock:
                    self._runtime_status[cfg.slug] = {
                        "is_live": info.is_live,
                        "last_checked_at": now,
                        "last_error": None,
                    }
                if info.is_live:
                    stream_url = info.playback_url or f"https://kick.com/{cfg.slug}"
                    live_candidates.append((cfg, stream_url, info.title))
            except Exception as exc:
                logger.warning("Gagal cek status channel %s: %s", cfg.slug, exc)
                with self._lock:
                    self._runtime_status[cfg.slug] = {
                        "is_live": False,
                        "last_checked_at": now,
                        "last_error": str(exc)[:200],
                    }

        if not live_candidates:
            return None

        best_cfg, stream_url, title = live_candidates[0]
        active = self.coordinator.active_job
        try:
            if active is None:
                self.coordinator.start_live_job(
                    channel_slug=best_cfg.slug,
                    source_url=f"https://kick.com/{best_cfg.slug}",
                    stream_url=stream_url,
                    quality=best_cfg.quality,
                    output_format=best_cfg.output_format,
                    title=title,
                    channel_priority=best_cfg.priority,
                )
                return best_cfg.slug
            if self.coordinator.should_preempt_for(best_cfg.priority):
                self.coordinator.preempt_and_start_live(
                    channel_slug=best_cfg.slug,
                    source_url=f"https://kick.com/{best_cfg.slug}",
                    stream_url=stream_url,
                    quality=best_cfg.quality,
                    output_format=best_cfg.output_format,
                    channel_priority=best_cfg.priority,
                    title=title,
                )
                return best_cfg.slug
        except (ConflictError, InsufficientDiskError) as exc:
            logger.warning("Lewati auto-record %s: %s", best_cfg.slug, exc)
        return None

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.scan_once()
            except Exception as exc:
                logger.exception("Error pada loop monitor: %s", exc)
            state = self.store.load_monitor_state()
            self._stop_event.wait(timeout=max(10, state.check_interval_seconds))
