from __future__ import annotations

import logging
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from record_stream.core.logging_setup import is_spam_line

logger = logging.getLogger("record_stream.process")

QUALITY_RE = re.compile(r"Opening stream:\s+([^\s]+)\s+\(")
SEGMENT_COMPLETE_RE = re.compile(r"Segment\s+(\d+)\s+complete")
DEBUG_LINE_RE = re.compile(r"\[debug\]", re.IGNORECASE)


def stop_process_group(proc: subprocess.Popen[str], timeout_seconds: float = 5.0) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.1)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        pass


QUALITY_FALLBACKS = {
    "1080p": "1080p,1080p60,best",
    "720p": "720p,720p60,480p,best",
    "1080p60": "1080p60,1080p,best",
    "720p60": "720p60,720p,480p,best",
    "480p": "480p,720p60,360p,best",
    "360p": "360p,480p,160p,best",
    "160p": "160p,worst",
}


class ProcessRunner:
    """Runs streamlink into .ts and losslessly remuxes to .mp4 via ffmpeg."""

    def __init__(
        self,
        streamlink_bin: str = "streamlink",
        ffmpeg_bin: str = "ffmpeg",
        max_reconnects: int = 2,
    ) -> None:
        self.streamlink_bin = streamlink_bin
        self.ffmpeg_bin = ffmpeg_bin
        self.max_reconnects = max(0, int(max_reconnects))
        self._lock = threading.Lock()
        self._active_proc: Optional[subprocess.Popen[str]] = None
        self._stop_requested = False

    def request_stop(self) -> None:
        with self._lock:
            self._stop_requested = True
            proc = self._active_proc
        if proc is not None:
            stop_process_group(proc)

    def _build_streamlink_cmd(
        self,
        stream_url: str,
        quality: str,
        output_ts: Path,
        mode: str = "live",
        hls_start_offset: Optional[str] = None,
        hls_duration: Optional[str] = None,
    ) -> list[str]:
        cmd = [
            self.streamlink_bin,
            "--force",
        ]
        if mode == "vod":
            cmd.extend(["--loglevel", "debug"])
        if hls_start_offset:
            cmd.extend(["--hls-start-offset", hls_start_offset])
        if hls_duration:
            cmd.extend(["--hls-duration", hls_duration])
        q = (quality or "best").strip()
        cmd.extend([
            "--output",
            str(output_ts),
            stream_url,
            QUALITY_FALLBACKS.get(q.lower(), q),
        ])
        return cmd

    def record_stream(
        self,
        stream_url: str,
        quality: str,
        output_ts: Path,
        stop_event: threading.Event,
        mode: str = "live",
        on_pid: Optional[Callable[[int], None]] = None,
        on_quality: Optional[Callable[[str], None]] = None,
        on_segment: Optional[Callable[[int], None]] = None,
        hls_start_offset: Optional[str] = None,
        hls_duration: Optional[str] = None,
    ) -> tuple[bool, list[Path], Optional[str]]:
        """Record stream to .ts (with bounded reconnect segments for live drops).

        Returns (success, created_ts_paths, error_message).
        """
        with self._lock:
            self._stop_requested = False

        output_ts.parent.mkdir(parents=True, exist_ok=True)
        created_paths: list[Path] = []
        max_attempts = 1 + (self.max_reconnects if mode == "live" else 0)
        last_error: Optional[str] = None

        for attempt in range(max_attempts):
            if stop_event.is_set() or self._stop_requested:
                break
            seg_path = (
                output_ts
                if attempt == 0
                else output_ts.with_name(f"{output_ts.stem}_part{attempt + 1}{output_ts.suffix}")
            )
            cmd = self._build_streamlink_cmd(
                stream_url,
                quality,
                seg_path,
                mode=mode,
                hls_start_offset=hls_start_offset,
                hls_duration=hls_duration,
            )
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
                bufsize=1,
            )
            with self._lock:
                self._active_proc = proc
            if on_pid:
                on_pid(proc.pid)

            reader = threading.Thread(
                target=self._drain_output,
                args=(proc, on_quality, on_segment),
                daemon=True,
            )
            reader.start()

            while proc.poll() is None:
                if stop_event.is_set() or self._stop_requested:
                    stop_process_group(proc)
                    break
                time.sleep(0.2)

            reader.join(timeout=2.0)
            with self._lock:
                self._active_proc = None

            if seg_path.exists() and seg_path.stat().st_size > 0:
                created_paths.append(seg_path)

            rc = proc.returncode
            if stop_event.is_set() or self._stop_requested:
                return bool(created_paths), created_paths, None
            if rc == 0 and created_paths:
                return True, created_paths, None
            last_error = f"streamlink keluar dengan kode {rc}."
            if attempt + 1 < max_attempts:
                logger.warning("Stream terputus (%s), mencoba reconnect %d/%d", last_error, attempt + 1, self.max_reconnects)
                time.sleep(2.0)

        return False, created_paths, last_error or "Gagal merekam stream."

    def _drain_output(
        self,
        proc: subprocess.Popen[str],
        on_quality: Optional[Callable[[str], None]] = None,
        on_segment: Optional[Callable[[int], None]] = None,
    ) -> None:
        if proc.stdout is None:
            return
        completed_segments: set[int] = set()
        for raw in proc.stdout:
            line = raw.rstrip("\r\n")
            if not line:
                continue
            match = QUALITY_RE.search(line)
            if match and on_quality:
                on_quality(match.group(1))
            seg_match = SEGMENT_COMPLETE_RE.search(line)
            if seg_match and on_segment:
                seg_num = int(seg_match.group(1))
                if seg_num not in completed_segments:
                    completed_segments.add(seg_num)
                    on_segment(len(completed_segments))
            if not DEBUG_LINE_RE.search(line) and not is_spam_line(line):
                logger.info("streamlink: %s", line)

    def remux_to_mp4(self, ts_path: Path, mp4_path: Path) -> None:
        mp4_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(ts_path),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(mp4_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"ffmpeg remux gagal (kode {result.returncode}).")
