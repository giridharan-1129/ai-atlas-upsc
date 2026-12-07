"""Controlled geography taxonomy.

These enums are the allowlist referenced throughout the system:
  * the database constrains columns to them,
  * the API rejects filters outside them,
  * the LLM intent schema validates against them.

Adding a value is a deliberate, migration-backed act -- never something the
model or a request payload can do (spec 1.2, 11.1).
"""

from __future__ import annotations

from enum import StrEnum


class EntityType(StrEnum):
    # settlements & generic places
    PLACE = "place"
    CITY = "city"
    SETTLEMENT = "settlement"

    # hydrology
    RIVER = "river"
    RIVER_BASIN = "river_basin"
    TRIBUTARY = "tributary"
    WATERFALL = "waterfall"
    LAKE = "lake"
    RESERVOIR = "reservoir"
    DAM = "dam"
    WETLAND = "wetland"
    RAMSAR_SITE = "ramsar_site"

    # relief
    MOUNTAIN_RANGE = "mountain_range"
    MOUNTAIN = "mountain"
    PEAK = "peak"
    HILL = "hill"
    PLATEAU = "plateau"
    PASS = "pass"
    VALLEY = "valley"
    GLACIER = "glacier"

    # protected areas
    NATIONAL_PARK = "national_park"
    TIGER_RESERVE = "tiger_reserve"
    WILDLIFE_SANCTUARY = "wildlife_sanctuary"
    BIOSPHERE_RESERVE = "biosphere_reserve"

    # coastal & insular
    ISLAND = "island"
    ARCHIPELAGO = "archipelago"
    COASTLINE = "coastline"
    PENINSULA = "peninsula"

    # biomes & landforms
    DESERT = "desert"
    PLAIN = "plain"
    GRASSLAND = "grassland"

    # administrative
    STATE = "state"
    UNION_TERRITORY = "union_territory"
    COUNTRY = "country"
    CONTINENT = "continent"

    # marine
    SEA = "sea"
    OCEAN = "ocean"
    GULF = "gulf"
    BAY = "bay"
    STRAIT = "strait"
    CHANNEL = "channel"

    # controlled fallback; requires admin review before it is ever shown
    OTHER = "other"


class RelationType(StrEnum):
    TRIBUTARY_OF = "tributary_of"
    DRAINS_INTO = "drains_into"
    FLOWS_THROUGH = "flows_through"
    ORIGINATES_IN = "originates_in"
    LOCATED_IN = "located_in"
    PART_OF = "part_of"
    BORDERS = "borders"
    PASSES_THROUGH = "passes_through"
    CONNECTS = "connects"
    NEAR = "near"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    REVIEW_REQUIRED = "review_required"
    VERIFIED = "verified"
    DISPUTED = "disputed"


class EntityStatus(StrEnum):
    DRAFT = "draft"
    VERIFIED = "verified"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


class GeometryKind(StrEnum):
    """Render-level geometry classification.

    Collapses the PostGIS type zoo into the three cases the camera policy and
    the style layers actually care about.
    """

    POINT = "point"
    LINE = "line"
    POLYGON = "polygon"


class AliasType(StrEnum):
    OFFICIAL = "official"
    COMMON = "common"
    SPELLING_VARIANT = "spelling_variant"
    TRANSLITERATION = "transliteration"
    HISTORICAL_NAME = "historical_name"
    ABBREVIATION = "abbreviation"


#: Entity types whose natural rendering is a line even if stored as multiline.
LINEAR_TYPES: frozenset[EntityType] = frozenset(
    {EntityType.RIVER, EntityType.TRIBUTARY, EntityType.COASTLINE}
)

#: Entity types that normally occupy an area.
AREAL_TYPES: frozenset[EntityType] = frozenset(
    {
        EntityType.RIVER_BASIN,
        EntityType.LAKE,
        EntityType.RESERVOIR,
        EntityType.WETLAND,
        EntityType.RAMSAR_SITE,
        EntityType.MOUNTAIN_RANGE,
        EntityType.PLATEAU,
        EntityType.VALLEY,
        EntityType.GLACIER,
        EntityType.NATIONAL_PARK,
        EntityType.TIGER_RESERVE,
        EntityType.WILDLIFE_SANCTUARY,
        EntityType.BIOSPHERE_RESERVE,
        EntityType.ISLAND,
        EntityType.ARCHIPELAGO,
        EntityType.PENINSULA,
        EntityType.DESERT,
        EntityType.PLAIN,
        EntityType.GRASSLAND,
        EntityType.STATE,
        EntityType.UNION_TERRITORY,
        EntityType.COUNTRY,
        EntityType.CONTINENT,
        EntityType.SEA,
        EntityType.OCEAN,
        EntityType.GULF,
        EntityType.BAY,
        EntityType.STRAIT,
        EntityType.CHANNEL,
    }
)


def all_entity_types() -> list[str]:
    return [member.value for member in EntityType]


def all_relation_types() -> list[str]:
    return [member.value for member in RelationType]
