"""Seed-file format and validation.

The seed files are *data*, not code, and they are validated as strictly as any
request payload: unknown entity types, bad coordinate ranges, invalid rings and
unresolvable cross-references are rejected with a report rather than silently
loaded (spec 8.2).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.geography.enums import EntityStatus, EntityType, RelationType
from app.domain.geography.ids import is_valid_slug

Coordinate = tuple[float, float]


class SeedSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    title: str
    publisher: str | None = None
    url: str | None = None
    licence: str | None = None
    source_type: str | None = None
    notes: str | None = None


class SeedAdminRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    region_type: Literal["country", "state", "union_territory", "continent", "region"]
    country_code: str
    parent_code: str | None = None
    aliases: list[str] = Field(default_factory=list)
    #: slug of the geo_entity carrying this region's geometry, if any
    entity_slug: str | None = None


class SeedGeometry(BaseModel):
    """Exactly one of point / line / polygon, or a bbox-only camera target."""

    model_config = ConfigDict(extra="forbid")

    point: Coordinate | None = None
    line: list[Coordinate] | None = None
    polygon: list[list[Coordinate]] | None = None
    #: Explicit camera bounds. Required when only `point` is given for a
    #: feature that is really an area (a state, an ocean), so that the camera
    #: fits the true extent without us inventing an outline.
    bbox: tuple[float, float, float, float] | None = None
    approximate: bool | None = None
    source: str | None = None

    @model_validator(mode="after")
    def _exactly_one_shape(self) -> SeedGeometry:
        provided = [k for k in ("point", "line", "polygon") if getattr(self, k) is not None]
        if len(provided) != 1:
            raise ValueError(
                f"geometry must define exactly one of point/line/polygon, got {provided}"
            )
        if self.line is not None and len(self.line) < 2:
            raise ValueError("line geometry needs at least 2 coordinates")
        if self.polygon is not None:
            if not self.polygon:
                raise ValueError("polygon geometry needs at least one ring")
            for index, ring in enumerate(self.polygon):
                if len(ring) < 3:
                    raise ValueError(f"polygon ring {index} needs at least 3 coordinates")
        return self

    @field_validator("point", "line", "polygon", "bbox", mode="after")
    @classmethod
    def _coordinate_ranges(cls, value: Any) -> Any:
        def check_pair(lng: float, lat: float) -> None:
            # Catching transposed lat/lng is the single most common geo bug.
            if not (-180.0 <= lng <= 180.0):
                raise ValueError(f"longitude {lng} out of range (did you swap lng/lat?)")
            if not (-90.0 <= lat <= 90.0):
                raise ValueError(f"latitude {lat} out of range (did you swap lng/lat?)")

        if value is None:
            return value
        if isinstance(value, tuple) and len(value) == 4:
            min_lng, min_lat, max_lng, max_lat = value
            check_pair(min_lng, min_lat)
            check_pair(max_lng, max_lat)
            if min_lat > max_lat:
                raise ValueError("bbox min_lat must not exceed max_lat")
            return value
        if isinstance(value, tuple) and len(value) == 2:
            check_pair(*value)
            return value
        if isinstance(value, list):
            for item in value:
                if item and isinstance(item[0], (int, float)):
                    check_pair(*item)
                else:
                    for pair in item:
                        check_pair(*pair)
        return value


class SeedFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    text: str | None = None
    numeric: float | None = None
    unit: str | None = None
    source: str | None = None

    @model_validator(mode="after")
    def _has_value(self) -> SeedFact:
        if self.text is None and self.numeric is None:
            raise ValueError(f"fact '{self.key}' has no value")
        return self


class SeedEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    canonical_name: str
    entity_type: EntityType
    summary: str | None = None
    country_code: str | None = None
    state_code: str | None = None
    prominence: int = 0
    status: EntityStatus = EntityStatus.VERIFIED
    is_selectable: bool = True
    aliases: list[str] = Field(default_factory=list)
    #: {membership_relation: [admin_region_code, ...]}
    admin_regions: dict[str, list[str]] = Field(default_factory=dict)
    facts: list[SeedFact] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    geometry: SeedGeometry | None = None

    @field_validator("slug")
    @classmethod
    def _slug_shape(cls, value: str) -> str:
        if not is_valid_slug(value):
            raise ValueError(f"'{value}' is not a valid kebab-case slug")
        return value

    @field_validator("admin_regions")
    @classmethod
    def _membership_allowed(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        allowed = {r.value for r in RelationType}
        for key in value:
            if key not in allowed:
                raise ValueError(f"'{key}' is not an allowed membership relation")
        return value


class SeedRelation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str  # entity slug
    relation: RelationType
    target: str  # entity slug
    note: str | None = None
    evidence: str | None = None  # source slug
    display_order: int = 0

    @model_validator(mode="after")
    def _not_self(self) -> SeedRelation:
        if self.source == self.target:
            raise ValueError(f"relation '{self.relation}' points at itself: {self.source}")
        return self


class SeedFile(BaseModel):
    """One seed document. Every key is optional so files can stay focused."""

    model_config = ConfigDict(extra="forbid")

    note: str | None = None
    sources: list[SeedSource] = Field(default_factory=list)
    admin_regions: list[SeedAdminRegion] = Field(default_factory=list)
    entities: list[SeedEntity] = Field(default_factory=list)
    relations: list[SeedRelation] = Field(default_factory=list)
