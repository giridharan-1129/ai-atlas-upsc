"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import RateLimitedError
from app.core.rate_limit import RateLimiter
from app.db.session import get_db_session


@dataclass(frozen=True, slots=True)
class Principal:
    """Who is making this request.

    V1 has no login, so everyone is anonymous. This exists so that rate limits,
    telemetry and future authorisation all have one place to read identity
    from - adding OIDC later means changing only `get_principal`, not every
    route (spec 13).
    """

    id: str
    is_anonymous: bool = True


def get_principal(request: Request) -> Principal:
    """Anonymous principal keyed by client address.

    Honours X-Forwarded-For only for the left-most entry, which is what a
    single trusted reverse proxy sets.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        client = forwarded.split(",")[0].strip()
    else:
        client = request.client.host if request.client else "unknown"
    return Principal(id=f"anon:{client}")


async def get_session() -> AsyncIterator[AsyncSession]:
    async for session in get_db_session():
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


class RateLimitDependency:
    """Per-route limiter. Instantiated once at import, shared across requests."""

    def __init__(self, bucket: str) -> None:
        self.bucket = bucket
        self._limiter: RateLimiter | None = None

    def _get(self, settings: Settings) -> RateLimiter:
        if self._limiter is None:
            rate = (
                settings.rate_limit_chat_per_minute
                if self.bucket == "chat"
                else settings.rate_limit_read_per_minute
            )
            self._limiter = RateLimiter(rate_per_minute=rate)
        return self._limiter

    async def __call__(
        self, principal: PrincipalDep, settings: SettingsDep
    ) -> None:
        if not settings.rate_limit_enabled:
            return
        limiter = self._get(settings)
        if not await limiter.allow(f"{self.bucket}:{principal.id}"):
            raise RateLimitedError(
                "You are sending requests too quickly. Please wait a moment."
            )


chat_rate_limit = RateLimitDependency("chat")
read_rate_limit = RateLimitDependency("read")
