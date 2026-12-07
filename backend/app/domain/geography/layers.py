"""Layer registry (spec 6.3).

Category groups, their colours and their default visibility. Served to the
browser by GET /api/v1/map/config so styling stays server-controlled and
versioned rather than hard-coded in the frontend bundle.

Colours are chosen to stay distinguishable against both light and dark
basemaps and to remain separable for the most common forms of colour vision
deficiency (they differ in lightness as well as hue).
"""

from __future__ import annotations

from app.domain.geography.enums import EntityType
from app.schemas.map import LayerConfig

LAYER_REGISTRY_VERSION = "1.0.0"

LAYER_REGISTRY: tuple[LayerConfig, ...] = (
    LayerConfig(
        id="rivers",
        label="Rivers & tributaries",
        entity_types=[EntityType.RIVER, EntityType.TRIBUTARY, EntityType.RIVER_BASIN],
        color="#2563eb",
        default_visible=True,
    ),
    LayerConfig(
        id="water_bodies",
        label="Lakes, wetlands & dams",
        entity_types=[
            EntityType.LAKE,
            EntityType.RESERVOIR,
            EntityType.DAM,
            EntityType.WETLAND,
            EntityType.RAMSAR_SITE,
            EntityType.WATERFALL,
        ],
        color="#0891b2",
        default_visible=True,
    ),
    LayerConfig(
        id="marine",
        label="Seas, gulfs & straits",
        entity_types=[
            EntityType.SEA,
            EntityType.OCEAN,
            EntityType.GULF,
            EntityType.BAY,
            EntityType.STRAIT,
            EntityType.CHANNEL,
        ],
        color="#0e7490",
        default_visible=True,
        max_zoom=9.0,
    ),
    LayerConfig(
        id="relief",
        label="Mountains, plateaus & passes",
        entity_types=[
            EntityType.MOUNTAIN_RANGE,
            EntityType.MOUNTAIN,
            EntityType.PEAK,
            EntityType.HILL,
            EntityType.PLATEAU,
            EntityType.PASS,
            EntityType.VALLEY,
            EntityType.GLACIER,
        ],
        color="#b45309",
        default_visible=True,
    ),
    LayerConfig(
        id="protected_areas",
        label="Parks, reserves & sanctuaries",
        entity_types=[
            EntityType.NATIONAL_PARK,
            EntityType.TIGER_RESERVE,
            EntityType.WILDLIFE_SANCTUARY,
            EntityType.BIOSPHERE_RESERVE,
        ],
        color="#15803d",
        default_visible=True,
    ),
    LayerConfig(
        id="biomes",
        label="Deserts, plains & grasslands",
        entity_types=[EntityType.DESERT, EntityType.PLAIN, EntityType.GRASSLAND],
        color="#a16207",
        default_visible=True,
    ),
    LayerConfig(
        id="coastal",
        label="Islands, coasts & peninsulas",
        entity_types=[
            EntityType.ISLAND,
            EntityType.ARCHIPELAGO,
            EntityType.COASTLINE,
            EntityType.PENINSULA,
        ],
        color="#0d9488",
        default_visible=True,
    ),
    LayerConfig(
        id="administrative",
        label="States, countries & continents",
        entity_types=[
            EntityType.STATE,
            EntityType.UNION_TERRITORY,
            EntityType.COUNTRY,
            EntityType.CONTINENT,
        ],
        color="#64748b",
        default_visible=False,  # off by default: too coarse to be useful at first load
    ),
    LayerConfig(
        id="settlements",
        label="Cities & towns",
        entity_types=[EntityType.CITY, EntityType.SETTLEMENT, EntityType.PLACE],
        color="#7c3aed",
        default_visible=False,  # the basemap already labels settlements
        min_zoom=4.0,
    ),
)

#: entity_type -> layer group id, built once at import.
TYPE_TO_GROUP: dict[str, str] = {
    entity_type: layer.id
    for layer in LAYER_REGISTRY
    for entity_type in layer.entity_types
}


def group_for_type(entity_type: str) -> str:
    return TYPE_TO_GROUP.get(entity_type, "other")
