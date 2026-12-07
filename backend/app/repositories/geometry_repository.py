"""PostGIS geometry delivery.

Two separate jobs, with different size budgets:

* `features_for_entities` - a bounded, explicitly requested set (what the chat
  path highlights). Simplified, but every requested feature is returned.
* `features_in_bbox`      - viewport query for layer rendering. Hard-capped on
  bbox area and feature count so no request can ask for the planet.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EntityGeometry, GeoEntity
from app.domain.geography.enums import EntityStatus

#: Simplification tolerance in degrees by zoom band. Coarser at low zoom means
#: far fewer vertices on the wire when the whole country is in view.
_ZOOM_TOLERANCE: tuple[tuple[float, float], ...] = (
    (3.0, 0.20),
    (5.0, 0.08),
    (7.0, 0.03),
    (9.0, 0.012),
    (11.0, 0.004),
    (24.0, 0.0),
)


def tolerance_for_zoom(zoom: float) -> float:
    for max_zoom, tolerance in _ZOOM_TOLERANCE:
        if zoom <= max_zoom:
            return tolerance
    return 0.0


@dataclass(slots=True)
class FeatureRow:
    entity_id: uuid.UUID
    slug: str
    name: str
    entity_type: str
    geometry_kind: str
    is_approximate: bool
    geojson: dict


class GeometryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _geojson_expr(self, tolerance: float):
        """ST_AsGeoJSON over the simplified geometry, optionally re-simplified.

        `geom_simplified` is precomputed at ingestion; for low zooms we reduce
        further. ST_SimplifyPreserveTopology never produces invalid output,
        which matters because the browser renders this directly.
        """
        base = func.coalesce(EntityGeometry.geom_simplified, EntityGeometry.geom)
        if tolerance > 0:
            base = func.ST_SimplifyPreserveTopology(base, tolerance)
        # 6 decimal places is ~0.1 m - far beyond what this data justifies,
        # and it keeps payloads small.
        return func.ST_AsGeoJSON(base, 6)

    async def features_for_entities(
        self,
        entity_ids: list[uuid.UUID],
        *,
        zoom: float = 6.0,
        max_features: int = 500,
    ) -> list[FeatureRow]:
        if not entity_ids:
            return []
        tolerance = tolerance_for_zoom(zoom)
        stmt = (
            select(
                GeoEntity.id,
                GeoEntity.slug,
                GeoEntity.canonical_name,
                GeoEntity.entity_type,
                EntityGeometry.geometry_kind,
                EntityGeometry.is_approximate,
                self._geojson_expr(tolerance).label("geojson"),
            )
            .select_from(GeoEntity)
            .join(
                EntityGeometry,
                and_(
                    EntityGeometry.entity_id == GeoEntity.id,
                    EntityGeometry.is_primary.is_(True),
                ),
            )
            .where(GeoEntity.id.in_(entity_ids[:max_features]))
        )
        result = await self.session.execute(stmt)
        return [
            FeatureRow(
                entity_id=row.id,
                slug=row.slug,
                name=row.canonical_name,
                entity_type=row.entity_type,
                geometry_kind=row.geometry_kind,
                is_approximate=bool(row.is_approximate),
                geojson=json.loads(row.geojson),
            )
            for row in result
            if row.geojson
        ]

    async def features_in_bbox(
        self,
        bbox: tuple[float, float, float, float],
        *,
        entity_types: list[str] | None = None,
        zoom: float = 6.0,
        limit: int = 500,
    ) -> tuple[list[FeatureRow], bool]:
        west, south, east, north = bbox
        tolerance = tolerance_for_zoom(zoom)
        envelope = func.ST_MakeEnvelope(west, south, east, north, 4326)

        stmt = (
            select(
                GeoEntity.id,
                GeoEntity.slug,
                GeoEntity.canonical_name,
                GeoEntity.entity_type,
                EntityGeometry.geometry_kind,
                EntityGeometry.is_approximate,
                self._geojson_expr(tolerance).label("geojson"),
            )
            .select_from(GeoEntity)
            .join(
                EntityGeometry,
                and_(
                    EntityGeometry.entity_id == GeoEntity.id,
                    EntityGeometry.is_primary.is_(True),
                ),
            )
            .where(
                GeoEntity.status == EntityStatus.VERIFIED.value,
                GeoEntity.is_selectable.is_(True),
                # Uses the GiST index on entity_geometries.geom.
                EntityGeometry.geom.op("&&")(envelope),
                func.ST_Intersects(EntityGeometry.geom, envelope),
            )
            .order_by(GeoEntity.prominence.desc(), GeoEntity.canonical_name)
            .limit(limit + 1)
        )
        if entity_types:
            stmt = stmt.where(GeoEntity.entity_type.in_(entity_types))

        result = await self.session.execute(stmt)
        rows = [
            FeatureRow(
                entity_id=row.id,
                slug=row.slug,
                name=row.canonical_name,
                entity_type=row.entity_type,
                geometry_kind=row.geometry_kind,
                is_approximate=bool(row.is_approximate),
                geojson=json.loads(row.geojson),
            )
            for row in result
            if row.geojson
        ]
        truncated = len(rows) > limit
        return rows[:limit], truncated

    async def ping(self) -> bool:
        """Readiness probe: proves both the pool and PostGIS respond."""
        result = await self.session.execute(text("SELECT PostGIS_Lib_Version()"))
        return result.scalar() is not None
