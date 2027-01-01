from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from record_stream.core.coordinator import ConflictError, InsufficientDiskError
from record_stream.core.logging_setup import read_filtered_logs
from record_stream.core.recordings import ActiveFileError
from record_stream.core.validators import normalize_kick_channel_slug, normalize_kick_target

logger = logging.getLogger("record_stream.routes")


class LoginRequest(BaseModel):
    pin: str = ""


class ChannelCreateRequest(BaseModel):
    url_or_slug: str
    priority: Optional[int] = Field(default=None, ge=1)
    quality: str = "480p"
    output_format: Literal["mp4", "ts"] = "mp4"
    enabled: bool = True


class ChannelUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    quality: Optional[str] = None
    output_format: Optional[Literal["mp4", "ts"]] = None
    priority: Optional[int] = Field(default=None, ge=1)


class ChannelReorderRequest(BaseModel):
    order: list[str]


class MonitorStartRequest(BaseModel):
    check_interval_seconds: Optional[int] = Field(default=None, ge=10)


class MonitorStopRequest(BaseModel):
    stop_recording: bool = False


class RecordStartRequest(BaseModel):
    mode: Literal["live", "vod"] = "live"
    url: str
    quality: str = "480p"
    output_format: Literal["mp4", "ts"] = "mp4"
    split_parts: int = Field(default=1, ge=1, le=6)


class QueueEntryInput(BaseModel):
    vod_url: str
    title: str = "Kick VOD"
    channel_slug: str = "direct"


class QueueSubmitRequest(BaseModel):
    items: list[QueueEntryInput]
    quality: str = "480p"
    output_format: Literal["mp4", "ts"] = "mp4"


def require_api_auth(request: Request) -> None:
    request.app.state.auth.require_auth(request)


router = APIRouter(prefix="/api")


# --- 1. Health & Auth ---


@router.get("/health")
def health() -> dict:
    return {"ok": True, "status": "healthy"}


@router.get("/auth/me")
def auth_me(request: Request) -> dict:
    auth = request.app.state.auth
    return {
        "auth_required": auth.auth_required,
        "authenticated": auth.is_authenticated(request),
        "user": auth.current_user(request),
    }


@router.post("/auth/login")
def auth_login(body: LoginRequest, request: Request, response: Response) -> dict:
    auth = request.app.state.auth
    client_ip = request.client.host if request.client else "unknown"
    auth.check_rate_limit(client_ip)
    if not auth.verify_pin(body.pin):
        auth.record_failure(client_ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="PIN salah.")
    auth.reset_failures(client_ip)
    auth.set_session_cookie(response)
    return {"ok": True, "user": auth.settings.app_user}


@router.post("/auth/logout", dependencies=[Depends(require_api_auth)])
def auth_logout(request: Request, response: Response) -> dict:
    request.app.state.auth.clear_session_cookie(response)
    return {"ok": True}


# --- 2. Dashboard Status & Channels Monitor ---


@router.get("/status", dependencies=[Depends(require_api_auth)])
def get_status(request: Request) -> dict:
    store = request.app.state.store
    coord = request.app.state.coordinator
    monitor = request.app.state.monitor
    qr = request.app.state.queue_runner

    state = store.load_monitor_state()
    job = coord.active_job
    active_payload = None
    if job is not None:
        file_bytes = 0
        out_name = None
        for candidate in (job.temp_ts_path, job.output_path):
            if candidate:
                p = Path(candidate)
                if p.exists():
                    file_bytes = p.stat().st_size
                    out_name = p.name
                    break
        duration_seconds = 0
        if job.started_at is not None:
            from record_stream.core.models import utc_now

            duration_seconds = max(0, int((utc_now() - job.started_at).total_seconds()))
        bitrate_kbps = (
            round((file_bytes * 8 / 1000) / duration_seconds, 1)
            if duration_seconds > 0 and file_bytes > 0
            else 0.0
        )
        active_payload = {
            "job_id": job.job_id,
            "mode": job.mode,
            "channel_slug": job.channel_slug,
            "title": job.title,
            "requested_quality": job.requested_quality,
            "actual_quality": job.actual_quality or job.requested_quality,
            "output_format": job.output_format,
            "state": job.state.value,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "duration_seconds": duration_seconds,
            "file_size_mb": round(file_bytes / (1024**2), 2),
            "bitrate_kbps": bitrate_kbps,
            "output_filename": out_name,
            "progress_pct": job.progress_pct,
            "completed_segments": job.completed_segments,
            "total_segments": job.total_segments,
            "split_parts": job.split_parts,
            "current_part": job.current_part,
        }

    ia_uploader = getattr(request.app.state, "ia_uploader", None)
    upload_payload = ia_uploader.get_status() if ia_uploader and hasattr(ia_uploader, "get_status") else None

    return {
        "worker_state": coord.worker_state(),
        "monitor": {
            "enabled": state.monitor_enabled,
            "paused_for_vod": coord.paused_for_vod,
            "check_interval_seconds": state.check_interval_seconds,
            "last_scan_at": monitor.last_scan_at.isoformat() if monitor.last_scan_at else None,
        },
        "active_job": active_payload,
        "active_upload": upload_payload,
        "disk": coord.get_disk_stats(),
        "queue_summary": qr.summary(),
    }


@router.get("/channels", dependencies=[Depends(require_api_auth)])
def list_channels(request: Request) -> dict:
    items = [c.model_dump(mode="json") for c in request.app.state.monitor.list_channels()]
    return {"items": items}


@router.post("/channels", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_auth)])
def create_channel(body: ChannelCreateRequest, request: Request) -> dict:
    try:
        slug = normalize_kick_channel_slug(body.url_or_slug)
        ch = request.app.state.monitor.add_channel(
            slug=slug,
            priority=body.priority,
            quality=body.quality,
            output_format=body.output_format,
            enabled=body.enabled,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return {"ok": True, "channel": ch.model_dump(mode="json")}


@router.put("/channels/reorder", dependencies=[Depends(require_api_auth)])
def reorder_channels(body: ChannelReorderRequest, request: Request) -> dict:
    try:
        items = [c.model_dump(mode="json") for c in request.app.state.monitor.reorder_channels(body.order)]
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"ok": True, "items": items}


@router.put("/channels/{slug}", dependencies=[Depends(require_api_auth)])
def update_channel(slug: str, body: ChannelUpdateRequest, request: Request) -> dict:
    updated = request.app.state.monitor.update_channel(
        slug=slug,
        enabled=body.enabled,
        quality=body.quality,
        output_format=body.output_format,
        priority=body.priority,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel tidak ditemukan.")
    return {"ok": True, "channel": updated.model_dump(mode="json")}


@router.post("/monitor/start", dependencies=[Depends(require_api_auth)])
def start_monitor(request: Request, body: Optional[MonitorStartRequest] = None) -> dict:
    interval = body.check_interval_seconds if body else None
    try:
        request.app.state.monitor.start(check_interval_seconds=interval)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"ok": True, "monitor_enabled": True}


@router.post("/monitor/stop", dependencies=[Depends(require_api_auth)])
def stop_monitor(request: Request, body: Optional[MonitorStopRequest] = None) -> dict:
    stop_recording = bool(body.stop_recording) if body else False
    request.app.state.monitor.stop(stop_recording=stop_recording)
    return {"ok": True, "monitor_enabled": False}


# --- 3. Manual Recording Control ---


@router.post("/record/start", dependencies=[Depends(require_api_auth)])
def start_record(body: RecordStartRequest, request: Request) -> dict:
    kick = request.app.state.kick_client
    coord = request.app.state.coordinator
    try:
        target = normalize_kick_target(body.url, body.mode)
        if body.mode == "live":
            if coord.paused_for_vod:
                raise ConflictError("Monitor sedang dijeda untuk proses VOD.")
            if target.lower().endswith(".m3u8"):
                slug = "direct"
                stream_url = target
                title = "Direct HLS Stream"
            else:
                slug = normalize_kick_channel_slug(target)
                info = kick.get_channel_info(slug)
                if not info.is_live:
                    raise ConflictError(f"Channel '{slug}' sedang offline.")
                stream_url = info.playback_url or target
                title = info.title or f"{slug} Live"
            job = coord.start_live_job(
                channel_slug=slug,
                source_url=target,
                stream_url=stream_url,
                quality=body.quality,
                output_format=body.output_format,
                title=title,
                channel_priority=None,
            )
        else:
            slug = "direct" if target.lower().endswith(".m3u8") else target.split("/")[3].lower()
            stream_url = kick.resolve_vod_stream_url(target)
            playlist_info = (
                kick.get_vod_playlist_info(stream_url, body.quality)
                if hasattr(kick, "get_vod_playlist_info")
                else {}
            )
            total_segments = playlist_info.get("total_segments") or (
                kick.get_vod_total_segments(stream_url, body.quality)
                if hasattr(kick, "get_vod_total_segments")
                else None
            )
            duration_seconds = playlist_info.get("duration_seconds")
            job = coord.start_vod_job(
                channel_slug=slug,
                source_url=target,
                stream_url=stream_url,
                quality=body.quality,
                output_format=body.output_format,
                title="Kick VOD",
                wait=False,
                manage_pause=True,
                total_segments=total_segments,
                split_parts=body.split_parts,
                duration_seconds=duration_seconds,
            )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except InsufficientDiskError as exc:
        raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail=str(exc))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gagal mengambil informasi stream dari Kick.",
        )
    return {"ok": True, "job": job.model_dump(mode="json")}


@router.post("/record/stop", dependencies=[Depends(require_api_auth)])
def stop_record(request: Request) -> dict:
    stopped = request.app.state.coordinator.stop_active_job()
    if stopped:
        return {"ok": True, "message": "Perintah stop dikirim."}
    return {"ok": False, "message": "Tidak ada perekaman aktif."}


# --- 4. VOD Explorer & Batch Queue ---


@router.get("/vod/list", dependencies=[Depends(require_api_auth)])
def list_vods(request: Request, channel: str = Query(..., min_length=1)) -> dict:
    try:
        slug = normalize_kick_channel_slug(channel)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    try:
        items = [v.model_dump(mode="json") for v in request.app.state.kick_client.list_vods(slug)]
    except Exception:
        logger.exception("Gagal menghubungi Kick API saat mengambil daftar VOD untuk channel '%s'.", slug)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Gagal menghubungi Kick API.")
    return {"channel": slug, "items": items, "message": f"{len(items)} VOD ditemukan."}


@router.get("/vod/resolutions", dependencies=[Depends(require_api_auth)])
def list_vod_resolutions(request: Request, url: str = Query(..., min_length=1)) -> dict:
    try:
        variants = request.app.state.kick_client.list_resolutions(url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("Gagal membaca resolusi stream dari upstream.")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Gagal membaca resolusi stream.")
    return {"variants": variants}


@router.get("/vod/estimate", dependencies=[Depends(require_api_auth)])
def estimate_vod_size(
    request: Request,
    url: str = Query(..., min_length=1),
    quality: str = Query(default="best"),
) -> dict:
    try:
        target = normalize_kick_target(url, "vod")
        kick = request.app.state.kick_client
        stream_url = kick.resolve_vod_stream_url(target)
        info = kick.get_vod_playlist_info(stream_url, quality)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("Gagal menghitung estimasi ukuran VOD.")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Gagal menghitung estimasi ukuran VOD.")
    return info


@router.get("/queue", dependencies=[Depends(require_api_auth)])
def get_queue(request: Request) -> dict:
    items = [i.model_dump(mode="json") for i in request.app.state.queue_runner.list_items()]
    return {"items": items}


@router.post("/queue/submit", dependencies=[Depends(require_api_auth)])
def submit_queue(body: QueueSubmitRequest, request: Request) -> dict:
    try:
        added = request.app.state.queue_runner.submit(
            raw_items=[item.model_dump() for item in body.items],
            quality=body.quality,
            output_format=body.output_format,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except InsufficientDiskError as exc:
        raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail=str(exc))
    return {"ok": True, "added": len(added), "items": [i.model_dump(mode="json") for i in added]}


@router.delete("/queue/{queue_id}", dependencies=[Depends(require_api_auth)])
def delete_queue_item(queue_id: str, request: Request) -> dict:
    try:
        deleted = request.app.state.queue_runner.delete_item(queue_id)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item antrean tidak ditemukan.")
    return {"ok": True}


@router.post("/queue/clear", dependencies=[Depends(require_api_auth)])
def clear_queue(request: Request) -> dict:
    removed = request.app.state.queue_runner.clear_finished()
    return {"ok": True, "removed": removed}


# --- 5. Local Recordings & Logs ---


@router.get("/recordings", dependencies=[Depends(require_api_auth)])
def list_recordings(request: Request) -> dict:
    items, total_mb = request.app.state.recordings.list_recordings()
    return {"items": [i.model_dump(mode="json") for i in items], "total_mb": total_mb}


@router.get("/recordings/{filename}/download", dependencies=[Depends(require_api_auth)])
def download_recording(filename: str, request: Request) -> FileResponse:
    try:
        target = request.app.state.recordings.get_download_path(filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ActiveFileError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return FileResponse(path=target, filename=target.name, media_type="application/octet-stream")


@router.post("/recordings/{filename}/upload", dependencies=[Depends(require_api_auth)])
def upload_recording(filename: str, request: Request) -> dict:
    ia_uploader = getattr(request.app.state, "ia_uploader", None)
    if not ia_uploader or not ia_uploader.enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internet Archive uploader belum dikonfigurasi.",
        )
    try:
        target = request.app.state.recordings.get_download_path(filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ActiveFileError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    ia_uploader.enqueue_async([target], title=target.stem)
    return {"ok": True, "message": f"Upload IA dijadwalkan untuk {target.name}."}


@router.delete("/recordings/{filename}", dependencies=[Depends(require_api_auth)])
def delete_recording(filename: str, request: Request) -> dict:
    try:
        freed_mb = request.app.state.recordings.delete_recording(filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ActiveFileError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return {"ok": True, "freed_mb": freed_mb}


@router.get("/logs", dependencies=[Depends(require_api_auth)])
def get_logs(request: Request, lines: int = Query(default=100, ge=10, le=300)) -> dict:
    entries = read_filtered_logs(request.app.state.settings.log_file, lines=lines)
    return {"lines": entries}
