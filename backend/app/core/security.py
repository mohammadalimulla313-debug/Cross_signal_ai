"""Security controls: safe file paths, SSRF guard, rate limiter, and optional auth hook."""

from __future__ import annotations

import ipaddress
import re
import socket
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, Optional
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request, status

from ..config import get_settings
from .exceptions import RateLimitExceededError, ValidationFailedError

SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory segments and unsafe characters from an uploaded filename."""
    base = Path(filename or "upload.txt").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "upload.txt"
    prefix = uuid.uuid4().hex[:10]
    return f"{prefix}_{cleaned[:100]}"


def resolve_safe_path(base_dir: str | Path, relative_name: str) -> Path:
    """Resolve a path inside base_dir and reject path traversal attempts."""
    base = Path(base_dir).resolve()
    target = (base / Path(relative_name).name).resolve()
    if base not in target.parents and target != base:
        raise ValidationFailedError("Unsafe path detected")
    return target


def validate_public_url_for_enrichment(raw_url: str) -> str:
    """Validate URL format and block private/loopback/link-local SSRF targets."""
    candidate = (raw_url or "").strip()
    if not candidate:
        raise ValidationFailedError("URL cannot be empty")
    if not re.match(r"^https?://", candidate, re.IGNORECASE):
        candidate = f"http://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValidationFailedError("Only HTTP/HTTPS URLs with a valid hostname are permitted")

    host = parsed.hostname.lower().strip(".")
    if host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or host.endswith(".local"):
        raise ValidationFailedError("Local or internal hostnames cannot be queried externally")

    # Check literal IP addresses first
    try:
        ip_obj = ipaddress.ip_address(host)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
        ):
            raise ValidationFailedError("Private or reserved IP ranges are blocked")
    except ValueError:
        # Hostname — try DNS resolution if available, block private resolutions
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
            for info in infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                if (
                    resolved_ip.is_private
                    or resolved_ip.is_loopback
                    or resolved_ip.is_link_local
                    or resolved_ip.is_reserved
                ):
                    raise ValidationFailedError("Resolved IP belongs to a blocked private range")
        except socket.gaierror:
            # Unresolvable hostnames can still be queried against threat intel feeds safely
            pass

    return candidate


class SlidingWindowRateLimiter:
    """Lightweight per-client sliding window rate limiter for expensive operations."""

    def __init__(self, max_calls: int = 30, window_seconds: int = 60) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.max_calls:
            raise RateLimitExceededError()
        bucket.append(now)


EXPENSIVE_RATE_LIMITER = SlidingWindowRateLimiter(max_calls=40, window_seconds=60)


def rate_limit_expensive(request: Request) -> None:
    client_host = request.client.host if request.client else "local"
    EXPENSIVE_RATE_LIMITER.check(f"{client_host}:{request.url.path}")


def verify_optional_auth(authorization: Optional[str] = Header(default=None)) -> None:
    """Enforce Bearer token only when API_AUTH_TOKEN is configured in environment."""
    settings = get_settings()
    expected = settings.api_auth_token.strip()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API token")
