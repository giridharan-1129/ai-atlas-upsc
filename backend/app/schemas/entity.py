"""Entity-facing response models.

The key design point is `CameraTarget`. The backend computes it from PostGIS
geometry and ships it with every entity; the frontend never receives raw
coordinates from a model and never has to guess where to fly (spec 5.6).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CameraTarget(BaseModel):
    """A server-derived, validated camera destination.

    `kind` tells the frontend which camera policy applies:
      * "point"  -> fly to `center` at a category-appropriate zoom
      * "bounds" -> fit `bounds` with panel padding
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["point", "bounds"]
    center: tuple[float, float] = Field(description="[longitude, latitude]")
    bounds: tuple[float, float, float, float] | None = Field(
        default=None, description="[west, south, east, north]"
    )
    crosses_antimeridian: bool = False


class GeometryInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: bool
    kind: Literal["point", "line", "polygon"] | None = None
    is_approximate: bool = False
    verification_status: str | None = None
    version: int | None = None


class SourceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str
    publisher: str | None = None
    url: str | None = None
    licence: str | None = None
    retrieved_at: datetime | None = None


class FactOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    value: str
    unit: str | None = None
    source_id: uuid.UUID | None = None
    verification_status: str


class AdminRegionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    region_type: str
    membership: str


class EntitySummary(BaseModel):
    """Compact entity payload returned inside chat and search responses.

    Carries no geometry - only the camera target derived from it.
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    slug: str
    name: str
    entity_type: str
    summary: str | None = None
    admin_regions: list[str] = Field(default_factory=list)
    geometry: GeometryInfo
    camera: CameraTarget | None = None
    match_kind: Literal["exact", "alias", "fuzzy", "filter", "relation"] | None = None


class RelatedEntityOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relation_type: str
    direction: Literal["outgoing", "incoming"]
    entity: EntitySummary
    note: str | None = None
    source_id: uuid.UUID | None = None


class EntityDetail(EntitySummary):
    model_config = ConfigDict(extra="forbid")

    country_code: str | None = None
    state_code: str | None = None
    status: str
    aliases: list[str] = Field(default_factory=list)
    facts: list[FactOut] = Field(default_factory=list)
    regions: list[AdminRegionOut] = Field(default_factory=list)
    sources: list[SourceOut] = Field(default_factory=list)
    data_version: str
    last_verified_at: datetime | None = None


class RelationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity: EntitySummary
    relations: list[RelatedEntityOut]
    sources: list[SourceOut] = Field(default_factory=list)
    #: True when the catalogue may not hold every real-world relation of this
    #: type. The UI must not imply an exhaustive list (spec 3.4).
    coverage_is_partial: bool = True


class SearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    results: list[EntitySummary]
    has_more: bool
    next_cursor: str | None = None
