"""Consistent JSON error envelope: {"error": {code, message, request_id}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from voicemcp.config import Settings
from voicemcp.domain.errors import DomainError, ErrorCode
from voicemcp.logging import request_id_var
from voicemcp.metrics import Metrics

logger = logging.getLogger(__name__)

# backpressure and rate limiting tell the client when to come back
_RETRY_AFTER_CODES = {ErrorCode.RATE_LIMITED, ErrorCode.QUEUE_FULL}


def _envelope(code: str, message: str, request_id: str | None, spoken: str | None = None) -> dict:
    error: dict[str, str] = {"code": code, "message": message}
    error["request_id"] = request_id or "unknown"
    if spoken:
        error["spoken_message"] = spoken
    return {"error": error}


def install_error_handlers(app: FastAPI, settings: Settings, metrics: Metrics) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        rid = getattr(request.state, "request_id", None) or request_id_var.get()
        headers = {}
        if exc.code in _RETRY_AFTER_CODES:
            headers["Retry-After"] = str(settings.retry_after_seconds)
        if exc.http_status >= 400:
            metrics.inc("voicemcp_rejections_total", code=exc.code.value)
        if exc.http_status >= 500:
            logger.error("domain error", extra={"code": exc.code.value})
        return JSONResponse(
            status_code=exc.http_status,
            content=_envelope(exc.code.value, exc.message, rid, exc.spoken_message),
            headers=headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        rid = getattr(request.state, "request_id", None) or request_id_var.get()
        first = exc.errors()[0] if exc.errors() else {}
        message = f"invalid request: {first.get('msg', 'validation failed')}"
        return JSONResponse(
            status_code=422,
            content=_envelope(ErrorCode.INVALID_REQUEST.value, message, rid),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        rid = getattr(request.state, "request_id", None)
        logger.exception("unhandled error", extra={"path": request.url.path})
        return JSONResponse(
            status_code=500,
            content=_envelope(ErrorCode.INTERNAL.value, "internal error", rid),
        )
