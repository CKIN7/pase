"""Rate limit por IP (fase 6 PR 5).

Ventana deslizante en memoria, por proceso: suficiente para un
despliegue unipoco (un VPS con un backend). No dependencia externa,
sin Redis — si algún día hay réplicas, se saca a un store compartido
con el mismo contrato.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp


class RateLimiter:
    """Ventana deslizante: max peticiones por ventana de window_s segundos."""

    def __init__(self, max_per_minute: int, window_s: float = 60.0) -> None:
        self.max = max_per_minute
        self.window_s = window_s
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        """True si el cliente tiene hueco; descarta toques fuera de la ventana."""

        if self.max <= 0:  # 0 = sin límite
            return True
        now = time.monotonic()
        bucket = self.hits[key]
        while bucket and now - bucket[0] > self.window_s:
            bucket.popleft()
        if len(bucket) >= self.max:
            return False
        bucket.append(now)
        return True

    def reset(self) -> None:
        self.hits.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """429Retry-After honesto para /api/chat y /api/search."""

    def __init__(self, app: ASGIApp, limiter: RateLimiter) -> None:
        super().__init__(app)
        self.limiter = limiter

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path not in {"/api/chat", "/api/search"}:
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        if not self.limiter.allow(ip):
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": "60"},
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Demasiadas peticiones: inténtalo de nuevo en un minuto.",
                    }
                },
            )
        return await call_next(request)
