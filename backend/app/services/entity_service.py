"""Projection from repository rows to API schemas."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import EntityFact, Source
from app.domain.geography.camera import build_camera_target
from app.repositories.entity_repository import (
    AdminRegionRepository,
    EntityRepository,
    EntityRow,
    RelationRepository,
)
from app.schemas.entity import (
    AdminRegionOut,
    EntityDetail,
    EntitySummary,
    FactOut,
    GeometryInfo,
    RelatedEntityOut,
    RelationsResponse,
    SourceOut,
)


def fact_to_schema(fact: EntityFact) -> FactOut | None:
    """Render a typed fact into a display string.

    A fact with no value is dropped rather than shown as an empty label
    (spec 4.2: never display empty fact labels).
    """
    if fact.value_text is not None:
        value = fact.value_text
    elif fact.value_numeric is not None:
        numeric = fact.value_numeric
        value = f"{numeric:,.0f}" if numeric == int(numeric) else f"{numeric:,.2f}"
    elif fact.value_date is not None:
        value = fact.value_date.isoformat()
    else:
        return None
    return FactOut(
        key=fact.fact_key,
        label=fact.label,
        value=value,
        unit=fact.unit or None,
        source_id=fact.source_id,
        verification_status=fact.verification_status,
    )


def source_to_schema(source: Source) -> SourceOut:
    return SourceOut(
        id=source.id,
        title=source.title,
        publisher=source.publisher,
        url=source.url,
        licence=source.licence,
        retrieved_at=source.retrieved_at,
    )


def row_to_summary(row: EntityRow) -> EntitySummary:
    return EntitySummary(
        id=row.id,
        slug=row.slug,
        name=row.canonical_name,
        entity_type=row.entity_type,
        summary=row.summary,
        admin_regions=row.region_names,
        geometry=GeometryInfo(
            available=row.geometry_kind is not None,
            kind=row.geometry_kind,  # type: ignore[arg-type]
            is_approximate=bool(row.is_approximate),
            verification_status=row.verification_status,
            version=row.geometry_version,
        ),
        camera=build_camera_target(row),
        match_kind=row.match_kind,  # type: ignore[arg-type]
    )


def rows_to_summaries(rows: list[EntityRow]) -> list[EntitySummary]:
    return [row_to_summary(row) for row in rows]


class EntityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.entities = EntityRepository(session)
        self.relations = RelationRepository(session)
        self.regions = AdminRegionRepository(session)

    async def get_detail(self, entity_id: uuid.UUID) -> EntityDetail:
        row = await self.entities.get_one(entity_id)
        if row is None:
            raise NotFoundError("No entity exists with that id.")

        aliases = await self.entities.get_aliases(entity_id)
        facts = await self.entities.get_facts(entity_id)
        regions = await self.entities.get_regions(entity_id)
        sources = await self.entities.get_sources([entity_id])

        summary = row_to_summary(row)
        return EntityDetail(
            **summary.model_dump(),
            country_code=row.country_code,
            state_code=row.state_code,
            status=row.status,
            aliases=aliases,
            facts=[f for f in (fact_to_schema(x) for x in facts) if f is not None],
            regions=[
                AdminRegionOut(
                    code=code, name=name, region_type=region_type, membership=membership
                )
                for code, name, region_type, membership in regions
            ],
            sources=[source_to_schema(s) for s in sources],
            data_version=row.data_version,
            last_verified_at=row.last_verified_at,
        )

    async def get_relations(
        self,
        entity_id: uuid.UUID,
        *,
        relation_types: list[str] | None = None,
        direction: str = "both",
        limit: int = 100,
    ) -> RelationsResponse:
        row = await self.entities.get_one(entity_id)
        if row is None:
            raise NotFoundError("No entity exists with that id.")

        pairs = await self.relations.find(
            entity_id, relation_types=relation_types, direction=direction, limit=limit
        )
        if not pairs:
            return RelationsResponse(entity=row_to_summary(row), relations=[])

        other_ids = [
            (rel.target_entity_id if way == "outgoing" else rel.source_entity_id)
            for rel, way in pairs
        ]
        # One batched load for every counterpart entity (no N+1).
        others = {r.id: r for r in await self.entities.get_many(other_ids)}

        related: list[RelatedEntityOut] = []
        for relation, way in pairs:
            other_id = (
                relation.target_entity_id if way == "outgoing" else relation.source_entity_id
            )
            other = others.get(other_id)
            if other is None:
                continue
            other.match_kind = "relation"
            related.append(
                RelatedEntityOut(
                    relation_type=relation.relation_type,
                    direction=way,
                    entity=row_to_summary(other),
                    note=relation.note,
                    source_id=relation.source_id,
                )
            )

        sources = await self.entities.get_sources([entity_id, *others.keys()])
        return RelationsResponse(
            entity=row_to_summary(row),
            relations=related,
            sources=[source_to_schema(s) for s in sources],
        )

    async def sources_for(self, entity_ids: list[uuid.UUID]) -> list[SourceOut]:
        return [source_to_schema(s) for s in await self.entities.get_sources(entity_ids)]
