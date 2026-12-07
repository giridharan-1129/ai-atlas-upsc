"""Entity queries. SQL and PostGIS only - no prompts, no HTTP, no policy.

Performance note: the chat and search paths never SELECT a geometry column.
They read `bbox_*` and `ST_X/ST_Y(representative_point)`, which is why a
"show the Western Ghats" response is a few hundred bytes rather than the
whole polygon (spec 5.7, 10.3).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AdminRegion,
    EntityAdminRegion,
    EntityAlias,
    EntityFact,
    EntityGeometry,
    EntityRelation,
    EntitySourceLink,
    GeoEntity,
    Source,
)
from app.domain.geography.enums import EntityStatus
from app.domain.geography.normalize import normalization_variants

#: Longitude/latitude span below which an area is treated as a point target.
POINT_SPAN_EPSILON = 0.002


@dataclass(slots=True)
class EntityRow:
    """Flat projection used to build EntitySummary without loading geometry."""

    id: uuid.UUID
    slug: str
    canonical_name: str
    entity_type: str
    summary: str | None
    country_code: str | None
    state_code: str | None
    status: str
    prominence: int
    data_version: str
    last_verified_at: Any
    geometry_kind: str | None
    is_approximate: bool | None
    verification_status: str | None
    geometry_version: int | None
    bbox: tuple[float, float, float, float] | None
    crosses_antimeridian: bool
    repr_lng: float | None
    repr_lat: float | None
    match_kind: str | None = None
    match_score: float = 0.0
    region_names: list[str] = field(default_factory=list)


def _base_select() -> Select[Any]:
    """geo_entities LEFT JOIN its primary geometry, geometry columns excluded."""
    return (
        select(
            GeoEntity.id,
            GeoEntity.slug,
            GeoEntity.canonical_name,
            GeoEntity.entity_type,
            GeoEntity.summary,
            GeoEntity.country_code,
            GeoEntity.state_code,
            GeoEntity.status,
            GeoEntity.prominence,
            GeoEntity.data_version,
            GeoEntity.last_verified_at,
            EntityGeometry.geometry_kind,
            EntityGeometry.is_approximate,
            EntityGeometry.verification_status,
            EntityGeometry.geometry_version,
            EntityGeometry.bbox_min_lng,
            EntityGeometry.bbox_min_lat,
            EntityGeometry.bbox_max_lng,
            EntityGeometry.bbox_max_lat,
            EntityGeometry.crosses_antimeridian,
            func.ST_X(EntityGeometry.representative_point).label("repr_lng"),
            func.ST_Y(EntityGeometry.representative_point).label("repr_lat"),
        )
        .select_from(GeoEntity)
        .outerjoin(
            EntityGeometry,
            and_(
                EntityGeometry.entity_id == GeoEntity.id,
                EntityGeometry.is_primary.is_(True),
            ),
        )
    )


def _row_to_entity(row: Any, *, match_kind: str | None = None, score: float = 0.0) -> EntityRow:
    bbox = None
    if row.bbox_min_lng is not None and row.bbox_max_lat is not None:
        bbox = (
            row.bbox_min_lng,
            row.bbox_min_lat,
            row.bbox_max_lng,
            row.bbox_max_lat,
        )
    return EntityRow(
        id=row.id,
        slug=row.slug,
        canonical_name=row.canonical_name,
        entity_type=row.entity_type,
        summary=row.summary,
        country_code=row.country_code,
        state_code=row.state_code,
        status=row.status,
        prominence=row.prominence,
        data_version=row.data_version,
        last_verified_at=row.last_verified_at,
        geometry_kind=row.geometry_kind,
        is_approximate=row.is_approximate,
        verification_status=row.verification_status,
        geometry_version=row.geometry_version,
        bbox=bbox,
        crosses_antimeridian=bool(row.crosses_antimeridian),
        repr_lng=row.repr_lng,
        repr_lat=row.repr_lat,
        match_kind=match_kind,
        match_score=score,
    )


class EntityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # -- lookup ------------------------------------------------------------
    async def get_many(self, entity_ids: list[uuid.UUID]) -> list[EntityRow]:
        if not entity_ids:
            return []
        stmt = _base_select().where(GeoEntity.id.in_(entity_ids))
        result = await self.session.execute(stmt)
        rows = [_row_to_entity(r) for r in result]
        await self.attach_region_names(rows)
        # Preserve the caller's ordering, which encodes relevance.
        order = {eid: index for index, eid in enumerate(entity_ids)}
        rows.sort(key=lambda r: order.get(r.id, 1_000_000))
        return rows

    async def get_one(self, entity_id: uuid.UUID) -> EntityRow | None:
        rows = await self.get_many([entity_id])
        return rows[0] if rows else None

    async def get_by_slug(self, slug: str) -> EntityRow | None:
        stmt = _base_select().where(GeoEntity.slug == slug)
        result = await self.session.execute(stmt)
        row = result.first()
        if row is None:
            return None
        entity = _row_to_entity(row)
        await self.attach_region_names([entity])
        return entity

    # -- resolution --------------------------------------------------------
    async def resolve_by_name(
        self, text: str, *, limit: int = 8, allow_fuzzy: bool = True
    ) -> list[EntityRow]:
        """Exact -> alias -> fuzzy, in that order, stopping at the first hit.

        Returning early matters: an exact name match must never be diluted by
        trigram neighbours, or "Krishna" would come back ambiguous with
        "Krishna River" style near-matches.
        """
        variants = normalization_variants(text)
        if not variants:
            return []

        # 1. exact canonical name
        stmt = (
            _base_select()
            .where(
                GeoEntity.normalized_name.in_(variants),
                GeoEntity.status == EntityStatus.VERIFIED.value,
            )
            .order_by(GeoEntity.prominence.desc(), GeoEntity.canonical_name)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = [_row_to_entity(r, match_kind="exact", score=1.0) for r in result]
        if rows:
            await self.attach_region_names(rows)
            return rows

        # 2. verified alias
        stmt = (
            _base_select()
            .join(EntityAlias, EntityAlias.entity_id == GeoEntity.id)
            .where(
                EntityAlias.normalized_alias.in_(variants),
                EntityAlias.is_verified.is_(True),
                GeoEntity.status == EntityStatus.VERIFIED.value,
            )
            .order_by(GeoEntity.prominence.desc(), GeoEntity.canonical_name)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = [_row_to_entity(r, match_kind="alias", score=0.95) for r in result]
        if rows:
            # Distinct by entity: several aliases can match the same entity.
            seen: set[uuid.UUID] = set()
            unique = [r for r in rows if not (r.id in seen or seen.add(r.id))]
            await self.attach_region_names(unique)
            return unique

        if not allow_fuzzy:
            return []

        # 3. bounded trigram fuzzy match, for misspellings only
        probe = variants[0]
        similarity = func.similarity(EntityAlias.normalized_alias, probe)
        stmt = (
            _base_select()
            .add_columns(similarity.label("score"))
            .join(EntityAlias, EntityAlias.entity_id == GeoEntity.id)
            .where(
                EntityAlias.is_verified.is_(True),
                GeoEntity.status == EntityStatus.VERIFIED.value,
                similarity > 0.42,
            )
            .order_by(similarity.desc(), GeoEntity.prominence.desc())
            .limit(limit * 3)
        )
        result = await self.session.execute(stmt)
        seen = set()
        fuzzy: list[EntityRow] = []
        for row in result:
            if row.id in seen:
                continue
            seen.add(row.id)
            fuzzy.append(_row_to_entity(row, match_kind="fuzzy", score=float(row.score)))
            if len(fuzzy) >= limit:
                break
        await self.attach_region_names(fuzzy)
        return fuzzy

    # -- filters -----------------------------------------------------------
    async def filter_entities(
        self,
        *,
        entity_types: list[str] | None = None,
        region_codes: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[EntityRow], bool]:
        """Category and/or administrative-region filter.

        Returns (rows, has_more). Fetches limit+1 to answer has_more without a
        second COUNT query (spec 9.4).
        """
        stmt = _base_select().where(GeoEntity.status == EntityStatus.VERIFIED.value)

        if entity_types:
            stmt = stmt.where(GeoEntity.entity_type.in_(entity_types))

        if region_codes:
            codes = [c.upper() for c in region_codes]
            membership = (
                select(EntityAdminRegion.entity_id)
                .join(AdminRegion, AdminRegion.id == EntityAdminRegion.admin_region_id)
                .where(AdminRegion.code.in_(codes))
            )
            stmt = stmt.where(GeoEntity.id.in_(membership))

        stmt = stmt.order_by(
            GeoEntity.prominence.desc(), GeoEntity.canonical_name
        ).offset(offset).limit(limit + 1)

        result = await self.session.execute(stmt)
        rows = [_row_to_entity(r, match_kind="filter") for r in result]
        has_more = len(rows) > limit
        rows = rows[:limit]
        await self.attach_region_names(rows)
        return rows, has_more

    async def search(
        self,
        query: str,
        *,
        entity_types: list[str] | None = None,
        region_codes: list[str] | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[EntityRow], bool]:
        """Prefix + trigram search over aliases, for the search box."""
        variants = normalization_variants(query)
        probe = variants[0] if variants else ""
        if not probe:
            return [], False

        similarity = func.similarity(EntityAlias.normalized_alias, probe)
        stmt = (
            _base_select()
            .add_columns(similarity.label("score"))
            .join(EntityAlias, EntityAlias.entity_id == GeoEntity.id)
            .where(
                GeoEntity.status == EntityStatus.VERIFIED.value,
                EntityAlias.is_verified.is_(True),
                or_(
                    EntityAlias.normalized_alias.like(probe + "%"),
                    similarity > 0.3,
                ),
            )
        )
        if entity_types:
            stmt = stmt.where(GeoEntity.entity_type.in_(entity_types))
        if region_codes:
            codes = [c.upper() for c in region_codes]
            membership = (
                select(EntityAdminRegion.entity_id)
                .join(AdminRegion, AdminRegion.id == EntityAdminRegion.admin_region_id)
                .where(AdminRegion.code.in_(codes))
            )
            stmt = stmt.where(GeoEntity.id.in_(membership))

        # Exact prefix beats trigram similarity, which keeps type-ahead stable
        # as the student adds characters.
        stmt = stmt.order_by(
            EntityAlias.normalized_alias.like(probe + "%").desc(),
            similarity.desc(),
            GeoEntity.prominence.desc(),
            GeoEntity.canonical_name,
        ).limit((limit + 1) * 4)

        result = await self.session.execute(stmt)
        seen: set[uuid.UUID] = set()
        rows: list[EntityRow] = []
        for row in result:
            if row.id in seen:
                continue
            seen.add(row.id)
            score = float(row.score)
            rows.append(
                _row_to_entity(
                    row,
                    match_kind="exact" if score >= 0.999 else "fuzzy",
                    score=score,
                )
            )
        window = rows[offset : offset + limit + 1]
        has_more = len(window) > limit
        window = window[:limit]
        await self.attach_region_names(window)
        return window, has_more

    # -- enrichment --------------------------------------------------------
    async def attach_region_names(self, rows: list[EntityRow]) -> None:
        """Batch-load administrative region names (avoids N+1, spec 10.3)."""
        if not rows:
            return
        ids = [r.id for r in rows]
        stmt = (
            select(
                EntityAdminRegion.entity_id,
                AdminRegion.name,
                EntityAdminRegion.display_order,
            )
            .join(AdminRegion, AdminRegion.id == EntityAdminRegion.admin_region_id)
            .where(
                EntityAdminRegion.entity_id.in_(ids),
                AdminRegion.region_type.in_(("state", "union_territory")),
            )
            .order_by(EntityAdminRegion.entity_id, EntityAdminRegion.display_order)
        )
        result = await self.session.execute(stmt)
        grouped: dict[uuid.UUID, list[str]] = {}
        for entity_id, name, _order in result:
            grouped.setdefault(entity_id, []).append(name)
        for row in rows:
            row.region_names = grouped.get(row.id, [])

    async def get_regions(self, entity_id: uuid.UUID) -> list[tuple[str, str, str, str]]:
        """(code, name, region_type, membership) for one entity, ordered."""
        stmt = (
            select(
                AdminRegion.code,
                AdminRegion.name,
                AdminRegion.region_type,
                EntityAdminRegion.membership,
            )
            .join(AdminRegion, AdminRegion.id == EntityAdminRegion.admin_region_id)
            .where(EntityAdminRegion.entity_id == entity_id)
            .order_by(EntityAdminRegion.display_order, AdminRegion.name)
        )
        result = await self.session.execute(stmt)
        return [tuple(r) for r in result]  # type: ignore[misc]

    async def get_aliases(self, entity_id: uuid.UUID) -> list[str]:
        stmt = (
            select(EntityAlias.alias)
            .where(EntityAlias.entity_id == entity_id, EntityAlias.is_verified.is_(True))
            .order_by(EntityAlias.alias)
        )
        result = await self.session.execute(stmt)
        return sorted({r[0] for r in result})

    async def get_facts(self, entity_id: uuid.UUID) -> list[EntityFact]:
        stmt = (
            select(EntityFact)
            .where(EntityFact.entity_id == entity_id)
            .order_by(EntityFact.display_order, EntityFact.fact_key)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars())

    async def get_facts_for_many(
        self, entity_ids: list[uuid.UUID], *, limit_per_entity: int = 4
    ) -> dict[uuid.UUID, list[EntityFact]]:
        if not entity_ids:
            return {}
        stmt = (
            select(EntityFact)
            .where(EntityFact.entity_id.in_(entity_ids))
            .order_by(EntityFact.entity_id, EntityFact.display_order)
        )
        result = await self.session.execute(stmt)
        grouped: dict[uuid.UUID, list[EntityFact]] = {}
        for fact in result.scalars():
            bucket = grouped.setdefault(fact.entity_id, [])
            if len(bucket) < limit_per_entity:
                bucket.append(fact)
        return grouped

    async def get_sources(self, entity_ids: list[uuid.UUID]) -> list[Source]:
        """All sources backing any of these entities, de-duplicated."""
        if not entity_ids:
            return []
        direct = select(EntitySourceLink.source_id).where(
            EntitySourceLink.entity_id.in_(entity_ids)
        )
        from_facts = select(EntityFact.source_id).where(
            EntityFact.entity_id.in_(entity_ids), EntityFact.source_id.isnot(None)
        )
        from_geometry = select(EntityGeometry.geometry_source_id).where(
            EntityGeometry.entity_id.in_(entity_ids),
            EntityGeometry.geometry_source_id.isnot(None),
        )
        stmt = (
            select(Source)
            .where(Source.id.in_(direct.union(from_facts, from_geometry)))
            .order_by(Source.title)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars())


class RelationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find(
        self,
        entity_id: uuid.UUID,
        *,
        relation_types: list[str] | None = None,
        direction: str = "both",
        limit: int = 100,
    ) -> list[tuple[EntityRelation, str]]:
        """Return (relation, direction) pairs.

        "Tributaries of the Godavari" is an INCOMING `tributary_of` edge: the
        tributaries point at the Godavari, not the other way round.
        """
        conditions = []
        if direction in ("outgoing", "both"):
            conditions.append(EntityRelation.source_entity_id == entity_id)
        if direction in ("incoming", "both"):
            conditions.append(EntityRelation.target_entity_id == entity_id)

        stmt = select(EntityRelation).where(or_(*conditions))
        if relation_types:
            stmt = stmt.where(EntityRelation.relation_type.in_(relation_types))
        stmt = stmt.order_by(
            EntityRelation.relation_type,
            EntityRelation.display_order,
        ).limit(limit)

        result = await self.session.execute(stmt)
        pairs: list[tuple[EntityRelation, str]] = []
        for relation in result.scalars():
            way = "outgoing" if relation.source_entity_id == entity_id else "incoming"
            pairs.append((relation, way))
        return pairs


class AdminRegionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def resolve(self, text: str) -> AdminRegion | None:
        """Match a region by code or normalised name."""
        from app.domain.geography.normalize import normalize_basic

        probe = normalize_basic(text)
        if not probe:
            return None
        stmt = select(AdminRegion).where(
            or_(
                AdminRegion.normalized_name == probe,
                func.lower(AdminRegion.code) == probe.replace(" ", ""),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def all_states(self) -> list[AdminRegion]:
        stmt = (
            select(AdminRegion)
            .where(AdminRegion.region_type.in_(("state", "union_territory", "country")))
            .order_by(AdminRegion.name)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars())
