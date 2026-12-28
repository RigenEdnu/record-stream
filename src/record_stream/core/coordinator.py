from __future__ import annotations

import logging
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from record_stream.adapters.ia_uploader import InternetArchiveUploader
from record_stream.adapters.process_runner import ProcessRunner
from record_stream.core.config import AppSettings
from record_stream.core.models import JobMode, JobState, OutputFormat, RecordingJob, utc_now
from record_stream.core.state_store import StateStore

logger = logging.getLogger("record_stream.coordinator")


class ConflictError(RuntimeError):
    """Raised when a recording request conflicts with an active worker."""


class InsufficientDiskError(RuntimeError):
    """Raised when free disk space is below the configured safety threshold."""


class WorkerCoordinator:
    def __init__(
        self,
        settings: AppSettings,
        store: StateStore,
        process_runner: ProcessRunner,
        disk_probe: Optional[Callable[[Path], object]] = None,
        ia_uploader: Optional[InternetArchiveUploader] = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.process_runner = process_runner
        self._disk_probe = disk_probe or shutil.disk_usage
        self.ia_uploader = ia_uploader

        self._lock = threading.Lock()
        self._active_job: Optional[RecordingJob] = None
        self._last_job: Optional[RecordingJob] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._cancel_for_preempt = False
        self._manual_stop = False
        self._paused_for_vod = False
        self._release_vod_pause_on_finish = False
        self._active_files: set[str] = set()

    @property
    def active_job(self) -> Optional[RecordingJob]:
        with self._lock:
            return self._active_job.model_copy(deep=True) if self._active_job else None

    @property
    def last_job(self) -> Optional[RecordingJob]:
        with self._lock:
            return self._last_job.model_copy(deep=True) if self._last_job else None

    @property
    def paused_for_vod(self) -> bool:
        with self._lock:
            return self._paused_for_vod

    def set_paused_for_vod(self, paused: bool) -> None:
        with self._lock:
            self._paused_for_vod = bool(paused)

    @property
    def active_filenames(self) -> set[str]:
        with self._lock:
            return set(self._active_files)

    def worker_state(self) -> str:
        with self._lock:
            if self._active_job is None:
                return "idle"
            if self._stop_event.is_set() and self._active_job.state == JobState.RECORDING:
                return "stopping"
            return self._active_job.state.value

    def get_disk_stats(self) -> dict:
        self.settings.save_folder.mkdir(parents=True, exist_ok=True)
        usage = self._disk_probe(self.settings.save_folder)
        total_gb = round(usage.total / (1024**3), 2)
        used_gb = round(usage.used / (1024**3), 2)
        free_gb = round(usage.free / (1024**3), 2)
        used_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
        save_bytes = sum(
            p.stat().st_size for p in self.settings.save_folder.iterdir() if p.is_file()
        )
        return {
            "total_gb": total_gb,
            "used_gb": used_gb,
            "free_gb": free_gb,
            "used_pct": used_pct,
            "min_free_disk_gb": self.settings.min_free_disk_gb,
            "save_folder_mb": round(save_bytes / (1024**2), 2),
        }

    def check_disk_space(self) -> None:
        stats = self.get_disk_stats()
        if stats["free_gb"] < self.settings.min_free_disk_gb:
            raise InsufficientDiskError(
                f"Ruang disk tidak cukup ({stats['free_gb']} GB tersisa, minimal {self.settings.min_free_disk_gb} GB)."
            )

    def should_preempt_for(self, candidate_priority: int) -> bool:
        with self._lock:
            job = self._active_job
            if job is None:
                return False
            if job.mode != "live" or job.channel_priority is None:
                return False
            return candidate_priority < job.channel_priority

    def ensure_can_start_vod(self) -> None:
        with self._lock:
            job = self._active_job
            if job is not None and job.mode == "live":
                raise ConflictError(f"Sedang merekam live channel {job.channel_slug}.")
            if job is not None and job.mode == "vod":
                raise ConflictError("Sedang merekam VOD lain.")

    def _make_filename_stem(self, channel_slug: str, mode: JobMode) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{channel_slug}_{mode}_{stamp}"

    def _save_snapshot(self, job: Optional[RecordingJob]) -> None:
        state = self.store.load_monitor_state()
        state.active_job_snapshot = (
            {
                "job_id": job.job_id,
                "mode": job.mode,
                "channel_slug": job.channel_slug,
                "state": job.state.value,
                "pid": job.pid,
                "temp_ts_path": job.temp_ts_path,
                "output_path": job.output_path,
            }
            if job is not None
            else None
        )
        self.store.save_monitor_state(state)

    def start_live_job(
        self,
        channel_slug: str,
        source_url: str,
        stream_url: str,
        quality: str,
        output_format: OutputFormat,
        title: str = "",
        channel_priority: Optional[int] = None,
    ) -> RecordingJob:
        self.check_disk_space()
        with self._lock:
            if self._active_job is not None:
                raise ConflictError(f"Worker sedang aktif ({self._active_job.mode}: {self._active_job.channel_slug}).")
            return self._spawn_job_locked(
                mode="live",
                channel_slug=channel_slug,
                channel_priority=channel_priority,
                source_url=source_url,
                stream_url=stream_url,
                title=title or f"{channel_slug} Live",
                quality=quality,
                output_format=output_format,
            )

    def start_vod_job(
        self,
        channel_slug: str,
        source_url: str,
        stream_url: str,
        quality: str,
        output_format: OutputFormat,
        title: str = "",
        wait: bool = False,
        manage_pause: bool = False,
        total_segments: Optional[int] = None,
        split_parts: int = 1,
        duration_seconds: Optional[float] = None,
    ) -> RecordingJob:
        self.check_disk_space()
        with self._lock:
            if self._active_job is not None:
                if self._active_job.mode == "live":
                    raise ConflictError(f"Sedang merekam live channel {self._active_job.channel_slug}.")
                raise ConflictError("Worker sedang merekam VOD lain.")
            if manage_pause:
                self._paused_for_vod = True
            self._release_vod_pause_on_finish = manage_pause
            job = self._spawn_job_locked(
                mode="vod",
                channel_slug=channel_slug,
                channel_priority=None,
                source_url=source_url,
                stream_url=stream_url,
                title=title or "Kick VOD",
                quality=quality,
                output_format=output_format,
                total_segments=total_segments,
                split_parts=split_parts,
                duration_seconds=duration_seconds,
            )
            thread = self._worker_thread
        if wait and thread is not None:
            thread.join()
            return self.last_job or job
        return job

    def preempt_and_start_live(
        self,
        channel_slug: str,
        source_url: str,
        stream_url: str,
        quality: str,
        output_format: OutputFormat,
        channel_priority: int,
        title: str = "",
    ) -> RecordingJob:
        self.check_disk_space()
        with self._lock:
            job = self._active_job
            if job is not None:
                if job.mode != "live" or job.channel_priority is None or channel_priority >= job.channel_priority:
                    raise ConflictError(f"Tidak dapat melakukan preemption terhadap job {job.channel_slug}.")
                logger.info(
                    "Preemption: menghentikan %s (P%s) untuk %s (P%d)",
                    job.channel_slug,
                    job.channel_priority,
                    channel_slug,
                    channel_priority,
                )
                self._cancel_for_preempt = True
                self._stop_event.set()
                old_thread = self._worker_thread
            else:
                old_thread = None

        if old_thread is not None:
            self.process_runner.request_stop()
            old_thread.join(timeout=10.0)

        return self.start_live_job(
            channel_slug=channel_slug,
            source_url=source_url,
            stream_url=stream_url,
            quality=quality,
            output_format=output_format,
            title=title,
            channel_priority=channel_priority,
        )

    def stop_active_job(self) -> bool:
        with self._lock:
            if self._active_job is None:
                return False
            self._manual_stop = True
            self._stop_event.set()
        self.process_runner.request_stop()
        return True

    def wait_idle(self, timeout: float = 10.0) -> bool:
        with self._lock:
            thread = self._worker_thread
        if thread is None:
            return True
        thread.join(timeout=timeout)
        return not thread.is_alive()

    def _spawn_job_locked(
        self,
        mode: JobMode,
        channel_slug: str,
        channel_priority: Optional[int],
        source_url: str,
        stream_url: str,
        title: str,
        quality: str,
        output_format: OutputFormat,
        total_segments: Optional[int] = None,
        split_parts: int = 1,
        duration_seconds: Optional[float] = None,
    ) -> RecordingJob:
        self.settings.save_folder.mkdir(parents=True, exist_ok=True)
        stem = self._make_filename_stem(channel_slug, mode)
        temp_ts = self.settings.save_folder / f"{stem}.ts"
        final_path = self.settings.save_folder / f"{stem}.{output_format}"

        normalized_total = int(total_segments) if total_segments and total_segments > 0 else None
        effective_parts = (
            max(1, min(6, int(split_parts)))
            if mode == "vod" and duration_seconds and duration_seconds > 0
            else 1
        )
        job = RecordingJob(
            job_id=uuid.uuid4().hex[:10],
            mode=mode,
            channel_slug=channel_slug,
            channel_priority=channel_priority,
            source_url=source_url,
            resolved_stream_url=stream_url,
            title=title,
            requested_quality=quality or "best",
            actual_quality=None,
            output_format=output_format,
            state=JobState.RECORDING,
            temp_ts_path=str(temp_ts),
            output_path=str(final_path),
            progress_pct=0.0 if mode == "vod" and normalized_total else None,
            completed_segments=0,
            total_segments=normalized_total,
            split_parts=effective_parts,
            current_part=1,
            started_at=utc_now(),
        )
        self._stop_event = threading.Event()
        self._cancel_for_preempt = False
        self._manual_stop = False
        self._active_job = job
        self._active_files = {temp_ts.name, final_path.name}
        self._save_snapshot(job)

        target_fn = self._run_split_vod_job if effective_parts > 1 else self._run_job
        target_args = (
            (job, stream_url, stem, effective_parts, float(duration_seconds or 0.0), self._stop_event)
            if effective_parts > 1
            else (job, stream_url, temp_ts, final_path, self._stop_event)
        )
        thread = threading.Thread(
            target=target_fn,
            args=target_args,
            daemon=True,
            name=f"recorder-{job.job_id}",
        )
        self._worker_thread = thread
        thread.start()
        return job.model_copy(deep=True)

    @staticmethod
    def _fmt_hms(seconds: float) -> str:
        total = max(0, int(round(seconds)))
        h, rem = divmod(total, 3600)
        m, s = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    def _run_split_vod_job(
        self,
        job: RecordingJob,
        stream_url: str,
        stem: str,
        split_parts: int,
        duration_seconds: float,
        stop_event: threading.Event,
    ) -> None:
        part_len = duration_seconds / split_parts
        completed_outputs: list[str] = []
        base_title = job.title or "Kick VOD"
        total_segs = job.total_segments
        segs_per_part = max(1, total_segs // split_parts) if total_segs else None

        def on_pid(pid: int) -> None:
            with self._lock:
                if self._active_job and self._active_job.job_id == job.job_id:
                    self._active_job.pid = pid
                    self._save_snapshot(self._active_job)

        def on_quality(actual: str) -> None:
            with self._lock:
                if self._active_job and self._active_job.job_id == job.job_id:
                    self._active_job.actual_quality = actual

        try:
            for part_idx in range(1, split_parts + 1):
                if stop_event.is_set():
                    self._finish_job(job.job_id, JobState.STOPPED, ", ".join(completed_outputs) or None, None)
                    return

                start_s = (part_idx - 1) * part_len
                offset_arg = self._fmt_hms(start_s) if part_idx > 1 else None
                dur_arg = self._fmt_hms(part_len) if part_idx < split_parts else None
                part_ts = self.settings.save_folder / f"{stem}_part{part_idx}.ts"
                part_final = self.settings.save_folder / f"{stem}_part{part_idx}.{job.output_format}"

                with self._lock:
                    self._active_files.update({part_ts.name, part_final.name})
                    if self._active_job and self._active_job.job_id == job.job_id:
                        self._active_job.current_part = part_idx
                        self._active_job.temp_ts_path = str(part_ts)
                        self._active_job.output_path = str(part_final)
                        self._active_job.state = JobState.RECORDING
                        self._active_job.completed_segments = 0
                        self._active_job.progress_pct = round(((part_idx - 1) / split_parts) * 100.0, 1)
                        self._save_snapshot(self._active_job)

                def on_segment(completed: int, idx: int = part_idx) -> None:
                    with self._lock:
                        if self._active_job and self._active_job.job_id == job.job_id:
                            self._active_job.completed_segments = max(0, int(completed))
                            if segs_per_part:
                                frac = min(1.0, completed / segs_per_part)
                                overall = (((idx - 1) + frac) / split_parts) * 100.0
                                self._active_job.progress_pct = round(min(100.0, max(0.0, overall)), 1)

                success, created_paths, error_msg = self.process_runner.record_stream(
                    stream_url=stream_url,
                    quality=job.requested_quality,
                    output_ts=part_ts,
                    stop_event=stop_event,
                    mode="vod",
                    on_pid=on_pid,
                    on_quality=on_quality,
                    on_segment=on_segment,
                    hls_start_offset=offset_arg,
                    hls_duration=dur_arg,
                )

                with self._lock:
                    manual_stop = self._manual_stop

                if manual_stop:
                    self._finish_job(
                        job.job_id,
                        JobState.STOPPED,
                        ", ".join(completed_outputs + [str(p) for p in created_paths]) or None,
                        None,
                    )
                    return

                if not success or not created_paths:
                    self._finish_job(
                        job.job_id,
                        JobState.FAILED,
                        ", ".join(completed_outputs) or None,
                        error_msg or f"Part {part_idx}/{split_parts} gagal direkam.",
                    )
                    return

                out_file = created_paths[0]
                if job.output_format == "mp4":
                    with self._lock:
                        if self._active_job and self._active_job.job_id == job.job_id:
                            self._active_job.state = JobState.REMUXING
                            self._save_snapshot(self._active_job)
                    self.process_runner.remux_to_mp4(created_paths[0], part_final)
                    created_paths[0].unlink(missing_ok=True)
                    out_file = part_final

                completed_outputs.append(str(out_file))

                # Tunggu upload IA part ini selesai (dan file lokal terhapus jika aktif) sebelum part berikut.
                if self.ia_uploader and self.ia_uploader.enabled:
                    self.ia_uploader.upload_file(
                        out_file,
                        title=f"{base_title} (Part {part_idx}/{split_parts})",
                        channel_slug=job.channel_slug,
                        source_url=job.source_url,
                        recorded_at=job.started_at,
                    )

            self._finish_job(job.job_id, JobState.COMPLETED, ", ".join(completed_outputs), None)
        except Exception as exc:
            logger.exception("Error pada split VOD job %s: %s", job.job_id, exc)
            self._finish_job(job.job_id, JobState.FAILED, ", ".join(completed_outputs) or None, str(exc)[:500])

    def _run_job(
        self,
        job: RecordingJob,
        stream_url: str,
        temp_ts: Path,
        final_path: Path,
        stop_event: threading.Event,
    ) -> None:
        def on_pid(pid: int) -> None:
            with self._lock:
                if self._active_job and self._active_job.job_id == job.job_id:
                    self._active_job.pid = pid
                    self._save_snapshot(self._active_job)

        def on_quality(actual: str) -> None:
            with self._lock:
                if self._active_job and self._active_job.job_id == job.job_id:
                    self._active_job.actual_quality = actual

        def on_segment(completed: int) -> None:
            with self._lock:
                if self._active_job and self._active_job.job_id == job.job_id:
                    self._active_job.completed_segments = max(0, int(completed))
                    total = self._active_job.total_segments
                    if total and total > 0:
                        pct = (self._active_job.completed_segments / total) * 100.0
                        self._active_job.progress_pct = round(min(100.0, max(0.0, pct)), 1)

        created_paths: list[Path] = []
        error_msg: Optional[str] = None
        success = False
        try:
            success, created_paths, error_msg = self.process_runner.record_stream(
                stream_url=stream_url,
                quality=job.requested_quality,
                output_ts=temp_ts,
                stop_event=stop_event,
                mode=job.mode,
                on_pid=on_pid,
                on_quality=on_quality,
                on_segment=on_segment,
            )
            with self._lock:
                cancelled = self._cancel_for_preempt
                manual_stop = self._manual_stop

            if cancelled:
                for p in set(created_paths + [temp_ts, final_path]):
                    if p.exists():
                        p.unlink(missing_ok=True)
                self._finish_job(job.job_id, JobState.PREEMPTED, None, "Dihentikan karena preemption channel prioritas lebih tinggi.")
                return

            if not created_paths:
                state = JobState.STOPPED if manual_stop else JobState.FAILED
                self._finish_job(job.job_id, state, None, error_msg)
                return

            # Register all created segments as active while remuxing
            with self._lock:
                self._active_files.update(p.name for p in created_paths)

            output_paths: list[Path] = []
            if job.output_format == "mp4":
                with self._lock:
                    if self._active_job and self._active_job.job_id == job.job_id:
                        self._active_job.state = JobState.REMUXING
                        if self._active_job.mode == "vod" and self._active_job.total_segments:
                            self._active_job.progress_pct = 100.0
                        self._save_snapshot(self._active_job)
                if len(created_paths) == 1:
                    self.process_runner.remux_to_mp4(created_paths[0], final_path)
                    if created_paths[0].exists():
                        created_paths[0].unlink(missing_ok=True)
                    output_paths = [final_path]
                else:
                    # Keep each reconnect segment remuxed separately to avoid unsafe concat
                    for idx, seg in enumerate(created_paths):
                        out_seg = final_path if idx == 0 else final_path.with_name(f"{final_path.stem}_part{idx + 1}.mp4")
                        self.process_runner.remux_to_mp4(seg, out_seg)
                        seg.unlink(missing_ok=True)
                        output_paths.append(out_seg)
            else:
                if len(created_paths) == 1:
                    final_path = created_paths[0]
                    output_paths = [final_path]
                else:
                    # Keep final_path as primary and preserve all reconnect segment names in order
                    final_path = created_paths[0]
                    output_paths = list(created_paths)
                    logger.info(
                        "Multi-segmen TS tersimpan (%d bagian): %s",
                        len(created_paths),
                        ", ".join(p.name for p in created_paths),
                    )
                    output_ref = ", ".join(str(p) for p in created_paths)
                    final_state = JobState.STOPPED if manual_stop else (JobState.COMPLETED if success else JobState.FAILED)
                    self._finish_job(job.job_id, final_state, output_ref, error_msg)
                    if final_state == JobState.COMPLETED and self.ia_uploader and self.ia_uploader.enabled:
                        self.ia_uploader.enqueue_async(
                            output_paths,
                            title=job.title,
                            channel_slug=job.channel_slug,
                            source_url=job.source_url,
                            recorded_at=job.started_at,
                        )
                    return

            final_state = JobState.STOPPED if manual_stop else (JobState.COMPLETED if success else JobState.FAILED)
            self._finish_job(job.job_id, final_state, str(final_path), error_msg)
            if final_state == JobState.COMPLETED and self.ia_uploader and self.ia_uploader.enabled:
                self.ia_uploader.enqueue_async(
                    output_paths,
                    title=job.title,
                    channel_slug=job.channel_slug,
                    source_url=job.source_url,
                    recorded_at=job.started_at,
                )
        except Exception as exc:
            logger.exception("Error pada job perekaman %s: %s", job.job_id, exc)
            self._finish_job(job.job_id, JobState.FAILED, None, str(exc)[:500])

    def _finish_job(
        self,
        job_id: str,
        state: JobState,
        output_path: Optional[str],
        error_message: Optional[str],
    ) -> None:
        with self._lock:
            if self._active_job and self._active_job.job_id == job_id:
                self._active_job.state = state
                self._active_job.ended_at = utc_now()
                self._active_job.output_path = output_path
                self._active_job.error_message = error_message[:500] if error_message else None
                self._last_job = self._active_job.model_copy(deep=True)
                self._active_job = None
            if self._release_vod_pause_on_finish:
                self._paused_for_vod = False
                self._release_vod_pause_on_finish = False
            self._active_files.clear()
            self._save_snapshot(None)
