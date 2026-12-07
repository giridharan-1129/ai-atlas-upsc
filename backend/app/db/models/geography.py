"""Canonical geography schema (PostgreSQL + PostGIS).

Design notes that matter at runtime:

* Geometry is stored once, in full fidelity, in `entity_geometries.geom`.
  A *simplified* copy and a precomputed bounding box live alongside it so the
  chat path can return a camera target without ever reading full geometry.
  That is what keeps a "show the Western Ghats" response a few hundred bytes
  instead of a few megabytes (spec 5.7).

* Administrative membership is many-to-many on purpose: the Godavari flows
  through several states, and "national parks in Madhya Pradesh" must be an
  indexed join rather than a string comparison (spec 8.1).

* Every factual row carries a source id and a verification status. Nothing is
  shown to a student as verified unless the row says so.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.domain.geography.enums import (
    AliasType,
    EntityStatus,
    EntityType,
    GeometryKind,
    RelationType,
    VerificationStatus,
)

SRID = 4326


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _sql_in(enum_cls: type) -> str:
    """Render an enum as a quoted SQL IN-list for a CHECK constraint.

    Values come from our own StrEnum definitions, never from user input, so
    there is nothing to escape here.
    """
    return ",".join(f"'{member.value}'" for member in enum_cls)


# ---------------------------------------------------------------------------
# sources
# ---------------------------------------------------------------------------
class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    publisher: Mapped[str | None] = mapped_column(String(256))
    url: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(String(128))
    source_type: Mapped[str | None] = mapped_column(String(64))
    published_at: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(128))


# ---------------------------------------------------------------------------
# administrative regions
# ---------------------------------------------------------------------------
class AdminRegion(Base, TimestampMixin):
    """Canonical country / state / UT registry.

    Kept separate from `geo_entities` so that filtering by region is a code
    lookup, while the region's *geometry* (when we have it) lives on a normal
    geo_entity that users can also search for and fly to.
    """

    __tablename__ = "admin_regions"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    region_type: Mapped[str] = mapped_column(String(32), nullable=False)
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    parent_code: Mapped[str | None] = mapped_column(String(16), index=True)
    #: The geo_entity that carries this region's geometry, when one exists.
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="SET NULL")
    )

    __table_args__ = (
        CheckConstraint(
            "region_type IN ('country','state','union_territory','continent','region')",
            name="admin_region_type_allowed",
        ),
    )


# ---------------------------------------------------------------------------
# core entity
# ---------------------------------------------------------------------------
class GeoEntity(Base, TimestampMixin):
    __tablename__ = "geo_entities"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)

    canonical_name: Mapped[str] = mapped_column(String(256), nullable=False)
    #: normalize_basic(canonical_name) -- the exact-match index.
    normalized_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)

    summary: Mapped[str | None] = mapped_column(Text)

    country_code: Mapped[str | None] = mapped_column(String(8), index=True)
    state_code: Mapped[str | None] = mapped_column(String(16), index=True)

    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=EntityStatus.DRAFT.value, index=True
    )
    is_selectable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    #: Ranking hint used to break ties between same-named entities and to order
    #: search results. Higher = more likely to be what a student meant.
    prominence: Mapped[int] = mapped_column(Integer, nullable=False, default=0, index=True)

    data_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    aliases: Mapped[list[EntityAlias]] = relationship(
        back_populates="entity", cascade="all, delete-orphan", lazy="selectin"
    )
    geometries: Mapped[list[EntityGeometry]] = relationship(
        back_populates="entity", cascade="all, delete-orphan", lazy="selectin"
    )
    facts: Mapped[list[EntityFact]] = relationship(
        back_populates="entity", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        CheckConstraint(
            f"entity_type IN ({_sql_in(EntityType)})",
            name="geo_entity_type_allowed",
        ),
        CheckConstraint(
            f"status IN ({_sql_in(EntityStatus)})",
            name="geo_entity_status_allowed",
        ),
        Index("ix_geo_entities_type_status", "entity_type", "status"),
        Index("ix_geo_entities_state_type", "state_code", "entity_type"),
        # Trigram index powering safe fuzzy fallback ("godaveri" -> "godavari").
        Index(
            "ix_geo_entities_normalized_name_trgm",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
    )


# ---------------------------------------------------------------------------
# aliases
# ---------------------------------------------------------------------------
class EntityAlias(Base, TimestampMixin):
    __tablename__ = "entity_aliases"

    id: Mapped[uuid.UUID] = _uuid_pk()
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(256), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    language_code: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    alias_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=AliasType.COMMON.value
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL")
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    entity: Mapped[GeoEntity] = relationship(back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("entity_id", "normalized_alias", name="uq_alias_per_entity"),
        Index(
            "ix_entity_aliases_normalized_trgm",
            "normalized_alias",
            postgresql_using="gin",
            postgresql_ops={"normalized_alias": "gin_trgm_ops"},
        ),
    )


# ---------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------
class EntityGeometry(Base, TimestampMixin):
    __tablename__ = "entity_geometries"

    id: Mapped[uuid.UUID] = _uuid_pk()
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )

    geometry_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Canonical, full-fidelity geometry. Never sent to the browser as-is.
    geom: Mapped[object] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=SRID, spatial_index=False), nullable=False
    )
    #: Display copy, simplified at ingestion. This is what map endpoints serve.
    geom_simplified: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="GEOMETRY", srid=SRID, spatial_index=False)
    )
    #: Guaranteed-on-surface point used for `fly_to_entity` and label anchoring.
    representative_point: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=SRID, spatial_index=False)
    )

    # Precomputed bbox: lets the chat path build a camera target with no
    # geometry read at all.
    bbox_min_lng: Mapped[float | None] = mapped_column(Float)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float)
    bbox_max_lng: Mapped[float | None] = mapped_column(Float)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float)
    #: True when the feature crosses the 180th meridian; the camera policy
    #: must not naively fit such a bbox (spec 4.5).
    crosses_antimeridian: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_approximate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    geometry_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VerificationStatus.UNVERIFIED.value
    )
    geometry_source_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL")
    )

    entity: Mapped[GeoEntity] = relationship(back_populates="geometries")

    __table_args__ = (
        CheckConstraint(
            f"geometry_kind IN ({_sql_in(GeometryKind)})",
            name="geometry_kind_allowed",
        ),
        Index("ix_entity_geometries_geom_gist", "geom", postgresql_using="gist"),
        Index(
            "ix_entity_geometries_simplified_gist",
            "geom_simplified",
            postgresql_using="gist",
        ),
        Index("ix_entity_geometries_entity_primary", "entity_id", "is_primary"),
    )


# ---------------------------------------------------------------------------
# relations
# ---------------------------------------------------------------------------
class EntityRelation(Base, TimestampMixin):
    __tablename__ = "entity_relations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    source_entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    target_entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL")
    )
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VerificationStatus.UNVERIFIED.value, index=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(
            f"relation_type IN ({_sql_in(RelationType)})",
            name="relation_type_allowed",
        ),
        CheckConstraint(
            "source_entity_id <> target_entity_id", name="relation_not_self"
        ),
        UniqueConstraint(
            "source_entity_id",
            "relation_type",
            "target_entity_id",
            name="uq_relation_triple",
        ),
        Index("ix_relations_target_type", "target_entity_id", "relation_type"),
    )


# ---------------------------------------------------------------------------
# facts
# ---------------------------------------------------------------------------
class EntityFact(Base, TimestampMixin):
    """Structured, source-backed facts.

    Typed columns rather than a JSON blob, so facts stay filterable and
    sortable (spec 8.1) -- e.g. "peaks above 8000 m".
    """

    __tablename__ = "entity_facts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    fact_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)

    value_text: Mapped[str | None] = mapped_column(Text)
    value_numeric: Mapped[float | None] = mapped_column(Float)
    value_date: Mapped[date | None] = mapped_column(Date)
    unit: Mapped[str | None] = mapped_column(String(32))

    source_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sources.id", ondelete="SET NULL")
    )
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VerificationStatus.UNVERIFIED.value
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    entity: Mapped[GeoEntity] = relationship(back_populates="facts")

    __table_args__ = (
        UniqueConstraint("entity_id", "fact_key", name="uq_fact_per_entity"),
    )


# ---------------------------------------------------------------------------
# provenance link
# ---------------------------------------------------------------------------
class EntitySourceLink(Base, TimestampMixin):
    __tablename__ = "entity_source_links"

    id: Mapped[uuid.UUID] = _uuid_pk()
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sources.id", ondelete="CASCADE"), index=True
    )
    #: Which claim this source supports: 'entity', 'geometry', 'facts', ...
    claim_key: Mapped[str] = mapped_column(String(64), nullable=False, default="entity")
    support_type: Mapped[str] = mapped_column(String(32), nullable=False, default="primary")
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VerificationStatus.UNVERIFIED.value
    )

    __table_args__ = (
        UniqueConstraint(
            "entity_id", "source_id", "claim_key", name="uq_entity_source_claim"
        ),
    )


# ---------------------------------------------------------------------------
# entity <-> administrative region
# ---------------------------------------------------------------------------
class EntityAdminRegion(Base, TimestampMixin):
    __tablename__ = "entity_admin_regions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    entity_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("geo_entities.id", ondelete="CASCADE"), index=True
    )
    admin_region_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("admin_regions.id", ondelete="CASCADE"), index=True
    )
    #: 'located_in' for a park; 'flows_through' for a river.
    membership: Mapped[str] = mapped_column(
        String(32), nullable=False, default=RelationType.LOCATED_IN.value
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint(
            "entity_id", "admin_region_id", "membership", name="uq_entity_admin_membership"
        ),
        Index("ix_entity_admin_region_lookup", "admin_region_id", "entity_id"),
    )
