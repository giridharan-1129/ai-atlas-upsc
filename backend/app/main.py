"""FastAPI application factory.

A single stateless modular monolith (spec 14.1). Migrations are NOT run here -
they are a controlled release job (spec 14.3).
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app import __version__
from app.api.error_handlers import register_error_handlers
from app.api.routes import chat, entities, health, search
from app.api.routes import map as map_routes
from app.core.config import get_settings
from app.core.errors import PayloadTooLargeError
from app.core.logging import configure_logging
from app.core.request_context import (
    REQUEST_ID_HEADER,
    get_request_id,
    new_request_id,
    set_request_id,
)
from app.db.session import dispose_engine

logger = logging.getLogger(__name__)

#: Hard ceiling on request bodies. The chat schema caps the message itself;
#: this stops an oversized body being parsed at all.
MAX_BODY_BYTES = 64 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "startup",
        extra={
            "env": settings.app_env,
            "ai_enabled": settings.ai_available,
            "version": __version__,
        },
    )
    yield
    await dispose_engine()
    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="AI Geography Atlas API",
        version=__version__,
        lifespan=lifespan,
        # Interactive docs are useful in development and noise in production.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,  # explicit origins, never "*"
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
        max_age=600,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def correlate_and_limit(request: Request, call_next):
        """Assign a request id, enforce body size, and time the request."""
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        # Accept a client id only if it looks sane; otherwise mint our own.
        request_id = incoming if 8 <= len(incoming) <= 64 else new_request_id()
        set_request_id(request_id)

        content_length = request.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > MAX_BODY_BYTES
        ):
            raise PayloadTooLargeError()

        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)

        response.headers[REQUEST_ID_HEADER] = get_request_id()
        response.headers["Server-Timing"] = f"app;dur={duration_ms}"

        if request.url.path not in ("/api/v1/health",):
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
        return response

    register_error_handlers(app)

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(map_routes.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)
    app.include_router(search.router, prefix=prefix)
    app.include_router(entities.router, prefix=prefix)

    return app


app = create_app()
