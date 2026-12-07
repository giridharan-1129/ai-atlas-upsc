"""Domain error types with stable, machine-readable codes.

The frontend branches on `code`, never on the human-readable message, so these
strings are part of the API contract and must not be renamed casually.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for all errors that map to a controlled HTTP response."""

    code: str = "internal_error"
    http_status: int = 500
    retryable: bool = False
    message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, **details: Any) -> None:
        self.message = message or self.message
        self.details = details
        super().__init__(self.message)


class ValidationError(AppError):
    code = "validation_error"
    http_status = 422
    message = "The request was not valid."


class NotFoundError(AppError):
    code = "not_found"
    http_status = 404
    message = "The requested resource does not exist."


class RateLimitedError(AppError):
    code = "rate_limited"
    http_status = 429
    retryable = True
    message = "Too many requests. Please slow down."


class PayloadTooLargeError(AppError):
    code = "payload_too_large"
    http_status = 413
    message = "The request exceeded the allowed size."


class DependencyUnavailableError(AppError):
    """A downstream dependency (database, model provider) is unreachable."""

    code = "dependency_unavailable"
    http_status = 503
    retryable = True
    message = "A required service is temporarily unavailable."


class UpstreamTimeoutError(AppError):
    code = "upstream_timeout"
    http_status = 504
    retryable = True
    message = "A downstream service did not respond in time."
