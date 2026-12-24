from __future__ import annotations

import ipaddress
import os
import threading
import time
from collections import deque
from typing import Iterable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

RATE_LIMIT_PER_MINUTE = 60
RATE_LIMIT_WINDOW_SECONDS = 60


def is_hosted_deployment() -> bool:
    return bool(
        os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
        or os.environ.get("RAILWAY_ENVIRONMENT")
        or os.environ.get("RAILWAY_PROJECT_ID")
        or os.environ.get("RAILWAY_SERVICE_ID")
    )


def validate_hosted_proxy_configuration() -> tuple[ipaddress._BaseNetwork, ...]:
    if not is_hosted_deployment():
        return ()

    if os.environ.get("FPL_RAILWAY_CLIENT_IP_VERIFIED", "").strip().lower() != "true":
        raise RuntimeError(
            "Hosted deployment requires verified Railway client-IP behavior: "
            "set FPL_RAILWAY_CLIENT_IP_VERIFIED=true only after confirming "
            "the direct peer and forwarding headers."
        )

    raw = os.environ.get("FPL_TRUSTED_PROXY_CIDRS", "").strip()
    if not raw:
        raise RuntimeError(
            "Hosted deployment requires FPL_TRUSTED_PROXY_CIDRS to identify "
            "Railway clients safely."
        )

    networks = []
    for value in raw.split(","):
        value = value.strip()
        if not value:
            continue
        try:
            networks.append(ipaddress.ip_network(value, strict=False))
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid FPL_TRUSTED_PROXY_CIDRS entry: {value}"
            ) from exc
    if not networks:
        raise RuntimeError(
            "Hosted deployment requires FPL_TRUSTED_PROXY_CIDRS to identify "
            "Railway clients safely."
        )
    return tuple(networks)


def _ip_in_networks(ip: str, networks: Iterable[ipaddress._BaseNetwork]) -> bool:
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(
        address.version == network.version and address in network
        for network in networks
    )


def _is_exempt(path: str) -> bool:
    if path == "/health":
        return True
    if path in {"/", "/docs", "/redoc", "/openapi.json"}:
        return True
    if path.startswith("/assets/") or path.startswith("/docs/"):
        return True
    return "." in path.rsplit("/", 1)[-1]


class SlidingWindowRateLimiter:
    def __init__(
        self,
        limit: int = RATE_LIMIT_PER_MINUTE,
        window: int = RATE_LIMIT_WINDOW_SECONDS,
    ):
        self.limit = limit
        self.window = window
        self._requests: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, client_id: str, now: float | None = None) -> tuple[bool, int, int]:
        now = time.monotonic() if now is None else now
        cutoff = now - self.window
        with self._lock:
            timestamps = self._requests.setdefault(client_id, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= self.limit:
                retry_after = max(1, int(timestamps[0] + self.window - now + 0.999))
                return False, 0, retry_after
            timestamps.append(now)
            return True, self.limit - len(timestamps), 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        enabled: bool,
        trusted_proxy_networks: tuple = (),
        limit: int = RATE_LIMIT_PER_MINUTE,
    ):
        super().__init__(app)
        self.enabled = enabled
        self.trusted_proxy_networks = trusted_proxy_networks
        self.limiter = SlidingWindowRateLimiter(limit=limit)

    def _client_id(self, request: Request) -> str:
        peer = request.client.host if request.client else ""
        if not peer:
            return "unknown"

        if self.trusted_proxy_networks and _ip_in_networks(
            peer, self.trusted_proxy_networks
        ):
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded:
                candidates = [
                    value.strip() for value in forwarded.split(",") if value.strip()
                ]
                if candidates:
                    try:
                        return str(ipaddress.ip_address(candidates[-1]))
                    except ValueError:
                        pass
        return peer

    async def dispatch(self, request: Request, call_next):
        if not self.enabled or _is_exempt(request.url.path):
            return await call_next(request)

        allowed, remaining, retry_after = self.limiter.check(self._client_id(request))
        if allowed:
            response = await call_next(request)
            response.headers["X-RateLimit-Limit"] = str(self.limiter.limit)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            return response

        return JSONResponse(
            status_code=429,
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(self.limiter.limit),
                "X-RateLimit-Remaining": "0",
            },
            content={
                "detail": ("Too many requests. " f"Retry in {retry_after} seconds.")
            },
        )
