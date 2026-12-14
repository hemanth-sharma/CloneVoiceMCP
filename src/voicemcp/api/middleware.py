"""Request id middleware: correlate every request, log one line per call."""

import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from voicemcp.api.metrics import Metrics
from voicemcp.logging import get_logger, request_id_var

logger = get_logger("voicemcp.http")


class RequestIdMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, metrics: Metrics) -> None:
        super().__init__(app)
        self._metrics = metrics

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = rid
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-Id"] = rid

        route = request.scope.get("route")
        path_template = getattr(route, "path", request.url.path)
        self._metrics.inc(
            "voicemcp_http_requests_total",
            method=request.method,
            path=path_template,
            status=str(response.status_code),
        )
        self._metrics.observe(
            "voicemcp_http_request_duration_seconds",
            duration_ms / 1000,
            method=request.method,
            path=path_template,
        )
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round(duration_ms, 1),
            },
        )
        return response
