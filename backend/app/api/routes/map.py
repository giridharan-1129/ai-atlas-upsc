"""Map configuration and viewport feature delivery."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep, SettingsDep, read_rate_limit
from app.core.errors import ValidationError
from app.db.seed.loader import DATA_VERSION
from app.domain.geography.enums import EntityType
from app.domain.geography.layers import LAYER_REGISTRY, LAYER_REGISTRY_VERSION, group_for_type
from app.repositories.geometry_repository import FeatureRow, GeometryRepository
from app.schemas.map import (
    MapCamera,
    MapConfigResponse,
    MapFeature,
    MapFeatureCollection,
    MapLimits,
)

router = APIRouter(prefix="/map", tags=["map"])


@router.get("/config", response_model=MapConfigResponse)
async def map_config(settings: SettingsDep) -> MapConfigResponse:
    """Public map configuration.

    Everything the browser needs to draw a map, and nothing it does not: no
    API keys, no database details, no internal URLs.
    """
    return MapConfigResponse(
        style_url=settings.map_style_url,
        attribution=settings.map_attribution,
        camera=MapCamera(
            center=(settings.map_default_center_lng, settings.map_default_center_lat),
            zoom=settings.map_default_zoom,
            min_zoom=settings.map_min_zoom,
            max_zoom=settings.map_max_zoom,
        ),
        layers=list(LAYER_REGISTRY),
        limits=MapLimits(
            max_features=settings.map_features_max_count,
            max_bbox_area_sq_deg=settings.map_features_max_bbox_area_sq_deg,
            max_action_entities=settings.map_action_max_entities,
        ),
        layer_registry_version=LAYER_REGISTRY_VERSION,
        data_version=DATA_VERSION,
    )


def _to_feature(row: FeatureRow) -> MapFeature:
    return MapFeature(
        id=str(row.entity_id),
        geometry=row.geojson,
        properties={
            "entity_id": str(row.entity_id),
            "slug": row.slug,
            "name": row.name,
            "entity_type": row.entity_type,
            "group": group_for_type(row.entity_type),
            "geometry_kind": row.geometry_kind,
            "is_approximate": row.is_approximate,
        },
    )


def _parse_bbox(raw: str) -> tuple[float, float, float, float]:
    parts = raw.split(",")
    if len(parts) != 4:
        raise ValidationError("bbox must be 'west,south,east,north'.")
    try:
        west, south, east, north = (float(p) for p in parts)
    except ValueError as exc:
        raise ValidationError("bbox values must be numbers.") from exc

    if not (-180.0 <= west <= 180.0 and -180.0 <= east <= 180.0):
        raise ValidationError("bbox longitude out of range.")
    if not (-90.0 <= south <= 90.0 and -90.0 <= north <= 90.0):
        raise ValidationError("bbox latitude out of range.")
    if south >= north:
        raise ValidationError("bbox south must be less than north.")
    if west >= east:
        raise ValidationError(
            "bbox west must be less than east; split a view crossing the antimeridian "
            "into two requests."
        )
    return west, south, east, north


@router.get(
    "/features",
    response_model=MapFeatureCollection,
    dependencies=[Depends(read_rate_limit)],
)
async def map_features(
    session: SessionDep,
    settings: SettingsDep,
    bbox: str | None = Query(default=None, description="west,south,east,north"),
    entity_ids: str | None = Query(
        default=None, description="Comma-separated canonical entity ids."
    ),
    types: str | None = Query(default=None, description="Comma-separated entity types."),
    zoom: float = Query(default=6.0, ge=0.0, le=24.0),
) -> MapFeatureCollection:
    """Geometry for rendering.

    Two modes: an explicit `entity_ids` set (what the chat path highlights),
    or a `bbox` viewport query. Both are hard-capped; the bbox is additionally
    rejected if its area exceeds the configured limit, so no single request can
    ask for the whole planet at full detail (spec 6.5).
    """
    repo = GeometryRepository(session)

    allowed_types: list[str] | None = None
    if types:
        requested = [t.strip() for t in types.split(",") if t.strip()]
        valid = {t.value for t in EntityType}
        unknown = [t for t in requested if t not in valid]
        if unknown:
            raise ValidationError(f"Unknown entity type(s): {', '.join(sorted(unknown))}.")
        allowed_types = requested

    if entity_ids:
        raw_ids = [i.strip() for i in entity_ids.split(",") if i.strip()]
        if len(raw_ids) > settings.map_features_max_count:
            raise ValidationError("Too many entity ids requested.")
        parsed: list[uuid.UUID] = []
        for raw in raw_ids:
            try:
                parsed.append(uuid.UUID(raw))
            except ValueError as exc:
                raise ValidationError("entity_ids must be canonical UUIDs.") from exc
        rows = await repo.features_for_entities(
            parsed, zoom=zoom, max_features=settings.map_features_max_count
        )
        return MapFeatureCollection(
            features=[_to_feature(r) for r in rows],
            data_version=DATA_VERSION,
            truncated=False,
            returned=len(rows),
        )

    if not bbox:
        raise ValidationError("Provide either bbox or entity_ids.")

    west, south, east, north = _parse_bbox(bbox)
    area = (east - west) * (north - south)
    if area > settings.map_features_max_bbox_area_sq_deg:
        raise ValidationError(
            "The requested area is too large. Zoom in, or request specific entity ids."
        )

    rows, truncated = await repo.features_in_bbox(
        (west, south, east, north),
        entity_types=allowed_types,
        zoom=zoom,
        limit=settings.map_features_max_count,
    )
    return MapFeatureCollection(
        features=[_to_feature(r) for r in rows],
        data_version=DATA_VERSION,
        truncated=truncated,
        returned=len(rows),
    )
