"""api/middleware.py — Request logging + rate limiting. Safe with no Redis."""
from __future__ import annotations
import time
import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

log = structlog.get_logger(__name__)

SKIP_PATHS = {"/health", "/metrics", "/", "/docs", "/redoc", "/openapi.json"}


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        try:
            response = await call_next(request)
        except Exception as exc:
            log.error("http.unhandled", path=request.url.path, error=str(exc))
            raise
        duration = round((time.time() - start) * 1000, 2)
        if request.url.path not in SKIP_PATHS:
            log.info("http.request", method=request.method,
                     path=request.url.path, status=response.status_code,
                     duration_ms=duration)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in SKIP_PATHS:
            return await call_next(request)
        try:
            from memory.cache import get_cache
            client_ip = request.client.host if request.client else "unknown"
            if not get_cache().rate_limit(f"rl:{client_ip}", limit=120, window_seconds=60):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded — max 120 requests/minute"},
                )
        except Exception:
            pass  # Never block request due to rate-limit error
        return await call_next(request)


def setup_middleware(app: FastAPI) -> None:
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
