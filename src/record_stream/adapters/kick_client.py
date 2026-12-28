from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin

import httpx

from record_stream.adapters.m3u8_parser import (
    count_m3u8_segments,
    get_m3u8_duration_seconds,
    parse_master_m3u8_bandwidths,
    parse_master_m3u8_variant_url,
    parse_master_m3u8_variants,
)
from record_stream.core.models import VodItem
from record_stream.core.validators import (
    is_valid_m3u8_url,
    normalize_kick_channel_slug,
    parse_kick_vod_url,
    validate_public_http_url,
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://kick.com/",
}


@dataclass
class ChannelLiveInfo:
    slug: str
    channel_id: Optional[int]
    is_live: bool
    title: str = ""
    playback_url: Optional[str] = None


def format_duration_label(seconds: int) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _duration_to_seconds(raw_value: object) -> int:
    try:
        val = int(float(raw_value or 0))
    except (TypeError, ValueError):
        return 0
    # Kick API returns duration in milliseconds
    return val // 1000 if val > 10000 else val


class KickClient:
    def __init__(
        self,
        timeout_seconds: float = 15.0,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._transport = transport

    def _client(self, follow_redirects: bool = False) -> httpx.Client:
        return httpx.Client(
            headers=DEFAULT_HEADERS,
            timeout=self._timeout,
            follow_redirects=follow_redirects,
            transport=self._transport,
        )

    def _get_public_url(self, client: httpx.Client, url: str, max_redirects: int = 3) -> httpx.Response:
        # Validate initial target and every redirect hop to prevent SSRF bypass via 3xx
        current = validate_public_http_url(url)
        for _ in range(max_redirects + 1):
            resp = client.get(current, follow_redirects=False)
            if resp.is_redirect:
                location = resp.headers.get("location")
                if not location:
                    raise ValueError("Redirect tidak memiliki header Location.")
                current = validate_public_http_url(urljoin(current, location))
                continue
            return resp
        raise ValueError("Terlalu banyak redirect pada URL stream.")

    def get_channel_info(self, slug_or_url: str) -> ChannelLiveInfo:
        slug = normalize_kick_channel_slug(slug_or_url)
        url = f"https://kick.com/api/v2/channels/{slug}"
        with self._client() as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()

        livestream = data.get("livestream") or {}
        is_live = bool(livestream and livestream.get("is_live", True))
        title = str(livestream.get("session_title") or livestream.get("title") or "")
        playback_url = data.get("playback_url") or livestream.get("playback_url")
        channel_id = data.get("id")
        return ChannelLiveInfo(
            slug=slug,
            channel_id=int(channel_id) if isinstance(channel_id, int) else None,
            is_live=is_live,
            title=title,
            playback_url=str(playback_url) if playback_url else None,
        )

    def list_vods(self, slug_or_url: str) -> list[VodItem]:
        slug = normalize_kick_channel_slug(slug_or_url)
        url = f"https://kick.com/api/v2/channels/{slug}/videos"
        with self._client() as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()

        if isinstance(payload, dict):
            rows = payload.get("data") or payload.get("videos") or []
        elif isinstance(payload, list):
            rows = payload
        else:
            rows = []

        items: list[VodItem] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            video_meta = row.get("video") if isinstance(row.get("video"), dict) else {}
            video_id = str(video_meta.get("uuid") or row.get("uuid") or row.get("id") or "").strip()
            if not video_id:
                continue
            title = str(row.get("session_title") or row.get("title") or f"{slug} VOD").strip()
            duration_seconds = _duration_to_seconds(row.get("duration"))
            thumb = row.get("thumbnail")
            thumb_url = thumb.get("src") if isinstance(thumb, dict) else (thumb if isinstance(thumb, str) else None)
            is_sub_only = bool(
                row.get("subscribers_only")
                or row.get("is_subscribers_only")
                or row.get("is_sub_only")
                or video_meta.get("is_sub_only")
            )
            source = row.get("source")
            recording_url = str(source) if isinstance(source, str) and source.strip() else None
            items.append(
                VodItem(
                    video_id=video_id,
                    channel_slug=slug,
                    title=title,
                    duration_seconds=duration_seconds,
                    duration_label=format_duration_label(duration_seconds),
                    created_at=str(row.get("created_at") or ""),
                    views=max(0, int(row.get("views") or 0)),
                    is_sub_only=is_sub_only,
                    thumbnail_url=thumb_url,
                    vod_url=f"https://kick.com/{slug}/videos/{video_id}",
                    recording_url=recording_url,
                )
            )
        return items

    def resolve_vod_stream_url(self, vod_url: str) -> str:
        if is_valid_m3u8_url(vod_url):
            return vod_url
        slug, video_id = parse_kick_vod_url(vod_url)
        info = self.get_channel_info(slug)
        if info.channel_id is not None:
            web_url = f"https://web.kick.com/api/v1/channels/{info.channel_id}/videos/{video_id}"
            with self._client() as client:
                resp = client.get(web_url)
                if resp.status_code == 200:
                    data = resp.json()
                    rec_url = (data.get("data") or {}).get("recording_url") or data.get("recording_url")
                    if isinstance(rec_url, str) and rec_url.strip():
                        return rec_url.strip()

        # Fallback to v1 video endpoint for legacy UUIDs
        legacy_url = f"https://kick.com/api/v1/video/{video_id}"
        with self._client() as client:
            resp = client.get(legacy_url)
            if resp.status_code == 200:
                data = resp.json()
                source = data.get("source") or (data.get("livestream") or {}).get("source")
                if isinstance(source, str) and source.strip():
                    return source.strip()

        raise RuntimeError(f"Tidak dapat menemukan stream URL untuk VOD {video_id}.")

    def list_resolutions(self, url: str) -> list[str]:
        target = url.strip()
        if not is_valid_m3u8_url(target):
            if "/videos/" in target:
                target = self.resolve_vod_stream_url(target)
            else:
                info = self.get_channel_info(target)
                if not info.playback_url:
                    return ["best", "worst"]
                target = info.playback_url

        validate_public_http_url(target)
        with self._client(follow_redirects=False) as client:
            resp = self._get_public_url(client, target)
            resp.raise_for_status()
            return parse_master_m3u8_variants(resp.text)

    def get_vod_total_segments(self, stream_url: str, quality: str = "best") -> Optional[int]:
        """Fetch HLS playlist and return total segment count for a VOD, or None if unavailable."""
        try:
            target = validate_public_http_url(stream_url.strip())
            with self._client(follow_redirects=False) as client:
                resp = self._get_public_url(client, target)
                resp.raise_for_status()
                text = resp.text
                if "#EXT-X-STREAM-INF" in text:
                    variant_uri = parse_master_m3u8_variant_url(text, quality)
                    if not variant_uri:
                        return None
                    media_url = validate_public_http_url(urljoin(str(resp.url), variant_uri))
                    media_resp = self._get_public_url(client, media_url)
                    media_resp.raise_for_status()
                    text = media_resp.text
                return count_m3u8_segments(text)
        except Exception:
            return None

    def get_vod_playlist_info(self, stream_url: str, quality: str = "best") -> dict[str, object]:
        """Return total duration, segment count, and per-quality size estimates for a VOD."""
        target = validate_public_http_url(stream_url.strip())
        with self._client(follow_redirects=False) as client:
            resp = self._get_public_url(client, target)
            resp.raise_for_status()
            text = resp.text
            variants = parse_master_m3u8_bandwidths(text) if "#EXT-X-STREAM-INF" in text else []
            media_text = text
            if "#EXT-X-STREAM-INF" in text:
                variant_uri = parse_master_m3u8_variant_url(text, quality)
                if not variant_uri:
                    return {"duration_seconds": None, "total_segments": None, "estimates": []}
                media_url = validate_public_http_url(urljoin(str(resp.url), variant_uri))
                media_resp = self._get_public_url(client, media_url)
                media_resp.raise_for_status()
                media_text = media_resp.text
            duration_s = get_m3u8_duration_seconds(media_text)
            total_segments = count_m3u8_segments(media_text)
            estimates = []
            for v in variants:
                bw = int(v["bandwidth_bps"])
                est_mb = round((bw / 8.0) * duration_s / (1024 * 1024), 1) if duration_s and bw > 0 else None
                estimates.append({
                    "quality": v["quality"],
                    "bandwidth_kbps": round(bw / 1000.0, 1) if bw > 0 else None,
                    "is_average": bool(v["is_average"]),
                    "estimated_mb": est_mb,
                })
            by_quality = {str(e["quality"]).lower(): e for e in estimates}
            insert_after: list[tuple[str, str]] = [("1080p", "1080p60"), ("720p", "720p60")]
            for alias, source in insert_after:
                if alias not in by_quality and source in by_quality:
                    src = by_quality[source]
                    alias_entry = {
                        "quality": alias,
                        "bandwidth_kbps": src["bandwidth_kbps"],
                        "is_average": src["is_average"],
                        "estimated_mb": src["estimated_mb"],
                        "fallback_quality": src["quality"],
                    }
                    src_idx = estimates.index(src)
                    estimates.insert(src_idx + 1, alias_entry)
            return {
                "duration_seconds": round(duration_s, 1) if duration_s else None,
                "total_segments": total_segments,
                "estimates": estimates,
            }
