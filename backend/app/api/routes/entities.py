"""Canonical entity details and relationships."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import SessionDep, read_rate_limit
from app.core.errors import NotFoundError, ValidationError
from app.domain.geography.enums import RelationType
from app.schemas.entity import EntityDetail, RelationsResponse
from app.services.entity_service import EntityService

router = APIRouter(prefix="/entities", tags=["entities"])


@router.get(
    "/{entity_id}",
    response_model=EntityDetail,
    dependencies=[Depends(read_rate_limit)],
)
async def get_entity(
    session: SessionDep,
    entity_id: uuid.UUID = Path(description="Canonical entity id."),
) -> EntityDetail:
    return await EntityService(session).get_detail(entity_id)


@router.get(
    "/{entity_id}/relations",
    response_model=RelationsResponse,
    dependencies=[Depends(read_rate_limit)],
)
async def get_entity_relations(
    session: SessionDep,
    entity_id: uuid.UUID = Path(description="Canonical entity id."),
    relation_type: str | None = Query(
        default=None, description="Comma-separated relation types."
    ),
    direction: str = Query(default="both", pattern="^(both|incoming|outgoing)$"),
    limit: int = Query(default=100, ge=1, le=200),
) -> RelationsResponse:
    relation_types: list[str] | None = None
    if relation_type:
        requested = [r.strip() for r in relation_type.split(",") if r.strip()]
        valid = {r.value for r in RelationType}
        unknown = [r for r in requested if r not in valid]
        if unknown:
            raise ValidationError(
                f"Unknown relation type(s): {', '.join(sorted(unknown))}."
            )
        relation_types = requested

    service = EntityService(session)
    try:
        return await service.get_relations(
            entity_id,
            relation_types=relation_types,
            direction=direction,
            limit=limit,
        )
    except NotFoundError:
        raise
