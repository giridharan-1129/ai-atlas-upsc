"""Consistent error envelope.

Never leaks a stack trace, SQL, or a provider message to the client
(spec 9.3, 13). Internal detail goes to the log, keyed by request id.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError, DependencyUnavailableError
from app.core.request_context import REQUEST_ID_HEADER, get_request_id
from app.schemas.common import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


def _envelope(
    status_code: int, code: str, message: str, *, retryable: bool = False, **details
) -> JSONResponse:
    request_id = get_request_id()
    body = ErrorResponse(
        error=ErrorBody(
            code=code, message=message, retryable=retryable, details=details
        ),
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers={REQUEST_ID_HEADER: request_id},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        if exc.http_status >= 500:
            logger.error("app_error", exc_info=exc, extra={"error_code": exc.code})
        return _envelope(
            exc.http_status,
            exc.code,
            exc.message,
            retryable=exc.retryable,
            **exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Field locations are safe to surface; raw input values are not.
        fields = [
            ".".join(str(part) for part in error.get("loc", ())[1:])
            for error in exc.errors()
        ]
        return _envelope(
            422,
            "validation_error",
            "The request was not valid.",
            fields=[f for f in fields if f],
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed", 413: "payload_too_large"}.get(
            exc.status_code, "http_error"
        )
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _envelope(exc.status_code, code, detail)

    @app.exception_handler(SQLAlchemyError)
    async def _database(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("database_error", exc_info=exc)
        fallback = DependencyUnavailableError()
        return _envelope(
            fallback.http_status,
            "database_unavailable",
            "The geography database is temporarily unavailable.",
            retryable=True,
        )

    @app.exception_handler(Exception)
    async def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_error", exc_info=exc)
        return _envelope(
            500, "internal_error", "An unexpected error occurred.", retryable=True
        )
