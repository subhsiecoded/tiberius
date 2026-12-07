import json
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{8,64}")

logger = logging.getLogger("tiberius")
logger.setLevel(logging.INFO)
_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter("%(message)s"))  # payload is already JSON
logger.addHandler(_handler)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Defense-in-depth headers. None of these replace auth/RLS - they
    narrow what a browser will do with the response if something else
    goes wrong (XSS, clickjacking, MIME sniffing, cache leakage).
    """

    # The API only ever returns JSON, so it needs no scripts, styles or
    # frames at all. Swagger UI (/docs, development only) loads its assets
    # from a CDN and is exempted.
    _API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    _DOC_PATHS = ("/docs", "/redoc", "/openapi.json")

    def __init__(self, app, production: bool = False) -> None:
        super().__init__(app)
        self.production = production

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "no-referrer"
        headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
        headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if not request.url.path.startswith(self._DOC_PATHS):
            headers["Content-Security-Policy"] = self._API_CSP
        if request.url.path.startswith("/api/"):
            # Market data and model output must never sit in a shared cache.
            headers.setdefault("Cache-Control", "no-store")
        if self.production:
            # Only meaningful (and only safe to pin) once served over HTTPS.
            headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized request bodies before any handler parses them.

    Every endpoint here takes tiny JSON (or nothing), so a large body is
    either a mistake or an attempt to exhaust memory.
    """

    def __init__(self, app, max_bytes: int = 64 * 1024) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        declared = request.headers.get("content-length")
        if declared is not None:
            try:
                too_big = int(declared) > self.max_bytes
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
            if too_big:
                return JSONResponse(status_code=413, content={"detail": "Request body too large"})
        elif request.method in {"POST", "PUT", "PATCH"} and request.headers.get("transfer-encoding"):
            return JSONResponse(status_code=411, content={"detail": "Content-Length required"})
        return await call_next(request)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Stamps every request with an id (for correlating logs across the
    gateway, the poller, and the optional Finnhub overlay task) and logs
    method, path, status and latency - structured as JSON so it's queryable
    in whatever log sink you ship to.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Client-supplied ids are echoed into logs, so accept only a safe
        # shape - otherwise a caller could forge or break log lines.
        supplied = request.headers.get("X-Request-ID", "")
        request_id = supplied if _REQUEST_ID_RE.fullmatch(supplied) else str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )
        return response
