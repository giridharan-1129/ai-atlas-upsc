"""Canonical entity search."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, SettingsDep, read_rate_limit
from app.core.errors import ValidationError
from app.domain.geography.enums import EntityType
from app.repositories.entity_repository import EntityRepository
from app.schemas.entity import SearchResponse
from app.services.entity_service import rows_to_summaries

router = APIRouter(tags=["search"])


@router.get(
    "/search", response_model=SearchResponse, dependencies=[Depends(read_rate_limit)]
)
async def search(
    session: SessionDep,
    settings: SettingsDep,
    q: str = Query(min_length=1, max_length=120),
    type: str | None = Query(default=None, description="Comma-separated entity types."),
    state: str | None = Query(
        default=None, description="Comma-separated administrative region codes."
    ),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None, description="Opaque offset cursor."),
) -> SearchResponse:
    limit = min(limit, settings.search_page_size_max)

    entity_types: list[str] | None = None
    if type:
        requested = [t.strip() for t in type.split(",") if t.strip()]
        valid = {t.value for t in EntityType}
        unknown = [t for t in requested if t not in valid]
        if unknown:
            raise ValidationError(f"Unknown entity type(s): {', '.join(sorted(unknown))}.")
        entity_types = requested

    region_codes = [s.strip().upper() for s in state.split(",")] if state else None

    offset = 0
    if cursor:
        try:
            offset = int(cursor)
        except ValueError as exc:
            raise ValidationError("Invalid cursor.") from exc
        if offset < 0 or offset > 10_000:
            raise ValidationError("Invalid cursor.")

    rows, has_more = await EntityRepository(session).search(
        q,
        entity_types=entity_types,
        region_codes=region_codes,
        limit=limit,
        offset=offset,
    )
    return SearchResponse(
        query=q,
        results=rows_to_summaries(rows),
        has_more=has_more,
        next_cursor=str(offset + limit) if has_more else None,
    )
