from __future__ import annotations

import hashlib
import hmac
import logging
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import HTTPException, Request, Response, status

from record_stream.core.config import AppSettings

logger = logging.getLogger("record_stream.auth")

SESSION_COOKIE_NAME = "record_stream_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600


class PinAuthManager:
    def __init__(self, settings: AppSettings, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self.settings = settings
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        if not self.auth_required:
            logger.warning("APP_PIN kosong: dashboard berjalan dalam mode terbuka (tanpa autentikasi).")

    @property
    def auth_required(self) -> bool:
        return bool(self.settings.app_pin)

    def _sign(self, payload: str) -> str:
        return hmac.new(
            self.settings.app_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def create_session_token(self) -> str:
        exp = int(time.time()) + SESSION_TTL_SECONDS
        payload = f"{self.settings.app_user}:{exp}"
        sig = self._sign(payload)
        return f"{payload}:{sig}"

    def verify_session_token(self, token: Optional[str]) -> bool:
        if not token:
            return False
        parts = token.split(":")
        if len(parts) != 3:
            return False
        user, exp_str, sig = parts
        try:
            exp = int(exp_str)
        except ValueError:
            return False
        if exp < int(time.time()):
            return False
        payload = f"{user}:{exp_str}"
        expected = self._sign(payload)
        return hmac.compare_digest(sig, expected)

    def verify_pin(self, pin: str) -> bool:
        if not self.auth_required:
            return True
        return hmac.compare_digest(pin or "", self.settings.app_pin)

    def _prune_failures(self, client_ip: str, now: float) -> deque[float]:
        # Periodically drop expired IP buckets so the map cannot grow unbounded
        for ip in list(self._failures):
            bucket = self._failures[ip]
            while bucket and now - bucket[0] > self.window_seconds:
                bucket.popleft()
            if not bucket and ip != client_ip:
                del self._failures[ip]
        return self._failures[client_ip]

    def check_rate_limit(self, client_ip: str) -> None:
        now = time.monotonic()
        bucket = self._prune_failures(client_ip, now)
        if len(bucket) >= self.max_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Terlalu banyak percobaan gagal. Coba lagi nanti.",
            )

    def record_failure(self, client_ip: str) -> None:
        self._failures[client_ip].append(time.monotonic())

    def reset_failures(self, client_ip: str) -> None:
        self._failures.pop(client_ip, None)

    def set_session_cookie(self, response: Response) -> None:
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=self.create_session_token(),
            httponly=True,
            samesite="lax",
            path="/",
            max_age=SESSION_TTL_SECONDS,
        )

    def clear_session_cookie(self, response: Response) -> None:
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")

    def is_authenticated(self, request: Request) -> bool:
        if not self.auth_required:
            return True
        cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
        if self.verify_session_token(cookie_token):
            return True
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[len("Bearer ") :].strip()
            if self.verify_pin(token):
                return True
        return False

    def current_user(self, request: Request) -> Optional[str]:
        if not self.auth_required:
            return "local"
        return self.settings.app_user if self.is_authenticated(request) else None

    def require_auth(self, request: Request) -> None:
        if not self.is_authenticated(request):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Autentikasi diperlukan.",
            )
