"""Liveness and readiness.

Neither endpoint exposes configuration, credentials or infrastructure detail
(spec 13).
"""

from __future__ import annotations

import time

from fastapi import APIRouter

from app import __version__
from app.api.deps import SessionDep, SettingsDep
from app.repositories.geometry_repository import GeometryRepository
from app.schemas.common import HealthResponse, ReadyCheck, ReadyResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Process liveness. Must not touch any dependency."""
    return HealthResponse(version=__version__)


@router.get("/ready", response_model=ReadyResponse)
async def ready(session: SessionDep, settings: SettingsDep) -> ReadyResponse:
    """Dependency readiness for the orchestrator."""
    checks: list[ReadyCheck] = []

    started = time.perf_counter()
    try:
        ok = await GeometryRepository(session).ping()
        checks.append(
            ReadyCheck(
                name="postgis",
                ok=bool(ok),
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )
        )
    except Exception:  # noqa: BLE001 - detail stays in the log, not the response
        checks.append(
            ReadyCheck(name="postgis", ok=False, detail="unreachable")
        )

    # The AI path is optional by design: unavailable is not "not ready".
    checks.append(
        ReadyCheck(
            name="ai_provider",
            ok=True,
            detail="enabled" if settings.ai_available else "disabled (deterministic only)",
        )
    )

    required_ok = all(c.ok for c in checks if c.name == "postgis")
    return ReadyResponse(status="ready" if required_ok else "degraded", checks=checks)
