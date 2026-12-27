from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

SLUG_RE = re.compile(r"^[a-z0-9_-]+$")
KICK_HOSTS = {"kick.com", "www.kick.com"}
ALLOWED_RECORDING_EXTS = {".mp4", ".ts"}
UUID_RE = re.compile(r"^[a-zA-Z0-9-]+$")


def normalize_kick_channel_slug(raw: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise ValueError("Channel atau URL Kick wajib diisi.")

    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or parsed.netloc.lower() not in KICK_HOSTS:
            raise ValueError("URL harus berasal dari kick.com.")
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 1:
            raise ValueError("URL channel Kick harus berbentuk https://kick.com/<slug>.")
        slug = parts[0].lower()
    else:
        slug = value.lower()

    if not SLUG_RE.fullmatch(slug):
        raise ValueError("Slug channel Kick tidak valid.")
    return slug


def validate_public_http_url(url: str) -> str:
    # SSRF defense: resolve hostname and require every address to be globally routable
    value = (url or "").strip()
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL harus memakai skema http/https dan hostname yang valid.")
    hostname = parsed.hostname.strip().lower()
    if hostname in {"localhost"} or hostname.endswith(".local"):
        raise ValueError("Host internal/loopback tidak diizinkan.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ValueError(f"Hostname tidak dapat di-resolve: {hostname}") from exc
        if not infos:
            raise ValueError(f"Hostname tidak memiliki alamat IP: {hostname}")
        addresses = {ipaddress.ip_address(info[4][0]) for info in infos}
    else:
        addresses = {ip_literal}

    for addr in addresses:
        if not addr.is_global:
            raise ValueError("URL menuju IP privat, loopback, atau non-global tidak diizinkan.")
    return value


def is_valid_m3u8_url(url: str) -> bool:
    value = (url or "").strip()
    if not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and parsed.path.lower().endswith(".m3u8")


def parse_kick_vod_url(url: str) -> tuple[str, str]:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or parsed.netloc.lower() not in KICK_HOSTS:
        raise ValueError("URL VOD harus berasal dari kick.com.")
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 3 and parts[1].lower() == "videos" and SLUG_RE.fullmatch(parts[0].lower()) and UUID_RE.fullmatch(parts[2]):
        return parts[0].lower(), parts[2]
    raise ValueError("URL VOD Kick harus berbentuk https://kick.com/<slug>/videos/<id>.")


def normalize_kick_target(raw: str, mode: str) -> str:
    value = (raw or "").strip()
    if not value:
        raise ValueError("URL target wajib diisi.")
    if is_valid_m3u8_url(value):
        return validate_public_http_url(value)
    if mode == "live":
        slug = normalize_kick_channel_slug(value)
        return f"https://kick.com/{slug}"
    if mode == "vod":
        slug, video_id = parse_kick_vod_url(value)
        return f"https://kick.com/{slug}/videos/{video_id}"
    raise ValueError(f"Mode perekaman tidak valid: {mode}")


def sanitize_filename(filename: str) -> str:
    name = (filename or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name or Path(name).name != name:
        raise ValueError("Nama file tidak valid.")
    if Path(name).suffix.lower() not in ALLOWED_RECORDING_EXTS:
        raise ValueError("Ekstensi file rekaman harus .mp4 atau .ts.")
    return name


def resolve_safe_recording_path(save_folder: Path, filename: str) -> Path:
    safe_name = sanitize_filename(filename)
    base = save_folder.resolve()
    target = (base / safe_name).resolve()
    if target.parent != base:
        raise ValueError("Path file di luar direktori rekaman.")
    return target
