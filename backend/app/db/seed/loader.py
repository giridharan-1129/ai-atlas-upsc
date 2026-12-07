"""Seed loader with a validation report.

Pipeline (spec 8.2): parse -> validate -> normalise -> derive geometry
metadata -> upsert -> report. Nothing is "silently chosen": unresolvable
references and invalid geometry are collected and reported, and the load fails
loudly rather than writing a half-correct catalogue.

Idempotent: ids are derived with UUIDv5 from slugs, so re-running updates rows
in place instead of duplicating them.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry
from sqlalchemy import delete, select, text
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
from app.db.seed.schema import SeedEntity, SeedFile, SeedGeometry
from app.domain.geography.enums import (
    AliasType,
    GeometryKind,
    VerificationStatus,
)
from app.domain.geography.ids import (
    admin_region_id_for_code,
    entity_id_for_slug,
    source_id_for_slug,
)
from app.domain.geography.normalize import normalize_basic, normalize_name

logger = logging.getLogger(__name__)

SEED_DIR = Path(__file__).parent / "data"
DATA_VERSION = "seed-dev-1"

#: Douglas-Peucker tolerance in degrees, per geometry kind. Chosen so a
#: display copy stays faithful at zoom<=8 while cutting payload size.
SIMPLIFY_TOLERANCE = {
    GeometryKind.LINE: 0.01,
    GeometryKind.POLYGON: 0.01,
    GeometryKind.POINT: 0.0,
}


@dataclass
class ImportReport:
    files_read: int = 0
    sources: int = 0
    admin_regions: int = 0
    entities: int = 0
    aliases: int = 0
    geometries: int = 0
    facts: int = 0
    relations: int = 0
    admin_links: int = 0
    approximate_geometries: int = 0
    rejected: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.rejected

    def render(self) -> str:
        lines = [
            "",
            "=" * 64,
            " SEED IMPORT REPORT",
            "=" * 64,
            f"  files read          : {self.files_read}",
            f"  sources             : {self.sources}",
            f"  admin regions       : {self.admin_regions}",
            f"  entities            : {self.entities}",
            f"  aliases             : {self.aliases}",
            f"  geometries          : {self.geometries}"
            f"  ({self.approximate_geometries} approximate)",
            f"  facts               : {self.facts}",
            f"  relations           : {self.relations}",
            f"  admin links         : {self.admin_links}",
        ]
        if self.warnings:
            lines.append(f"  warnings            : {len(self.warnings)}")
            lines += [f"      ! {w}" for w in self.warnings[:25]]
            if len(self.warnings) > 25:
                lines.append(f"      ... and {len(self.warnings) - 25} more")
        if self.rejected:
            lines.append(f"  REJECTED            : {len(self.rejected)}")
            lines += [f"      x {r}" for r in self.rejected[:40]]
        else:
            lines.append("  REJECTED            : 0")
        lines.append("=" * 64)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# geometry derivation
# ---------------------------------------------------------------------------
def _build_shape(geom: SeedGeometry) -> tuple[GeometryKind, BaseGeometry]:
    if geom.point is not None:
        return GeometryKind.POINT, Point(geom.point)
    if geom.line is not None:
        return GeometryKind.LINE, LineString(geom.line)
    assert geom.polygon is not None
    rings = geom.polygon
    shape = Polygon(rings[0], rings[1:] if len(rings) > 1 else None)
    if not shape.is_valid:
        # buffer(0) repairs self-intersections in hand-authored rings.
        shape = shape.buffer(0)
    return GeometryKind.POLYGON, shape


def _crosses_antimeridian(shape: BaseGeometry) -> bool:
    """Detect a feature that wraps past +/-180 degrees.

    A naive bbox of such a feature spans nearly the whole globe, which would
    make the camera zoom out to world extent (spec 4.5 forbids that).
    """
    coords = list(shape.exterior.coords) if shape.geom_type == "Polygon" else None
    if coords is None:
        try:
            coords = list(shape.coords)
        except NotImplementedError:
            return False
    longitudes = [c[0] for c in coords]
    if not longitudes:
        return False
    for previous, current in zip(longitudes, longitudes[1:], strict=False):
        if abs(current - previous) > 180.0:
            return True
    return False


# ---------------------------------------------------------------------------
# loader
# ---------------------------------------------------------------------------
class SeedLoader:
    def __init__(self, session: AsyncSession, seed_dir: Path | None = None) -> None:
        self.session = session
        self.seed_dir = seed_dir or SEED_DIR
        self.report = ImportReport()
        self._entity_slugs: set[str] = set()
        self._source_slugs: set[str] = set()
        self._region_codes: set[str] = set()

    # -- reading -----------------------------------------------------------
    def read_files(self) -> list[SeedFile]:
        documents: list[SeedFile] = []
        paths = sorted(self.seed_dir.glob("*.json"))
        if not paths:
            self.report.rejected.append(f"no seed files found in {self.seed_dir}")
            return documents

        for path in paths:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                documents.append(SeedFile.model_validate(raw))
                self.report.files_read += 1
            except Exception as exc:  # noqa: BLE001 - reported, not raised
                self.report.rejected.append(f"{path.name}: {exc}")
        return documents

    # -- cross-reference validation ---------------------------------------
    def _collect_keys(self, documents: list[SeedFile]) -> None:
        for doc in documents:
            self._source_slugs.update(s.slug for s in doc.sources)
            self._region_codes.update(r.code.upper() for r in doc.admin_regions)
            for entity in doc.entities:
                if entity.slug in self._entity_slugs:
                    self.report.rejected.append(f"duplicate entity slug: {entity.slug}")
                self._entity_slugs.add(entity.slug)

    def _validate_references(self, documents: list[SeedFile]) -> None:
        for doc in documents:
            for entity in doc.entities:
                for source_slug in entity.sources:
                    if source_slug not in self._source_slugs:
                        self.report.rejected.append(
                            f"{entity.slug}: unknown source '{source_slug}'"
                        )
                for codes in entity.admin_regions.values():
                    for code in codes:
                        if code.upper() not in self._region_codes:
                            self.report.rejected.append(
                                f"{entity.slug}: unknown admin region '{code}'"
                            )
                for fact in entity.facts:
                    if fact.source and fact.source not in self._source_slugs:
                        self.report.rejected.append(
                            f"{entity.slug}.{fact.key}: unknown source '{fact.source}'"
                        )
                if (
                    entity.geometry
                    and entity.geometry.source
                    and entity.geometry.source not in self._source_slugs
                ):
                    self.report.rejected.append(
                        f"{entity.slug}: unknown geometry source "
                        f"'{entity.geometry.source}'"
                    )
            for relation in doc.relations:
                for slug in (relation.source, relation.target):
                    if slug not in self._entity_slugs:
                        self.report.rejected.append(
                            f"relation {relation.relation}: unknown entity '{slug}'"
                        )
            for region in doc.admin_regions:
                if region.entity_slug and region.entity_slug not in self._entity_slugs:
                    self.report.rejected.append(
                        f"admin region {region.code}: unknown entity "
                        f"'{region.entity_slug}'"
                    )

    # -- writing -----------------------------------------------------------
    async def _wipe(self) -> None:
        """Replace the catalogue wholesale.

        The seed set is small and fully derived from files, so a clean replace
        is simpler and safer than diffing. A production import pipeline would
        use the review workflow instead.
        """
        for model in (
            EntityAdminRegion,
            EntitySourceLink,
            EntityRelation,
            EntityFact,
            EntityGeometry,
            EntityAlias,
        ):
            await self.session.execute(delete(model))
        await self.session.execute(
            text("UPDATE admin_regions SET entity_id = NULL")
        )
        await self.session.execute(delete(GeoEntity))
        await self.session.execute(delete(AdminRegion))
        await self.session.execute(delete(Source))
        await self.session.flush()

    async def _write_sources(self, documents: list[SeedFile]) -> None:
        for doc in documents:
            for item in doc.sources:
                self.session.add(
                    Source(
                        id=source_id_for_slug(item.slug),
                        slug=item.slug,
                        title=item.title,
                        publisher=item.publisher,
                        url=item.url,
                        licence=item.licence,
                        source_type=item.source_type,
                        notes=item.notes,
                    )
                )
                self.report.sources += 1
        await self.session.flush()

    async def _write_admin_regions(self, documents: list[SeedFile]) -> None:
        for doc in documents:
            for item in doc.admin_regions:
                self.session.add(
                    AdminRegion(
                        id=admin_region_id_for_code(item.code),
                        code=item.code.upper(),
                        name=item.name,
                        normalized_name=normalize_basic(item.name),
                        region_type=item.region_type,
                        country_code=item.country_code.upper(),
                        parent_code=item.parent_code.upper() if item.parent_code else None,
                    )
                )
                self.report.admin_regions += 1
        await self.session.flush()

    async def _write_entity_core(self, item: SeedEntity) -> None:
        """Insert only the geo_entities row.

        Deliberately separated from the child rows and flushed first:
        EntityAdminRegion / EntityRelation / EntitySourceLink have no ORM
        relationship() back to GeoEntity, so SQLAlchemy's unit of work has no
        dependency information for them and is free to emit their INSERTs
        before the parent exists. Explicit ordering is cheaper than adding
        relationships the application never navigates.
        """
        entity_id = entity_id_for_slug(item.slug)
        self.session.add(
            GeoEntity(
                id=entity_id,
                slug=item.slug,
                canonical_name=item.canonical_name,
                normalized_name=normalize_basic(item.canonical_name),
                entity_type=item.entity_type.value,
                summary=item.summary,
                country_code=item.country_code,
                state_code=item.state_code,
                status=item.status.value,
                is_selectable=item.is_selectable,
                prominence=item.prominence,
                data_version=DATA_VERSION,
            )
        )

    async def _write_entity_children(self, item: SeedEntity) -> None:
        """Insert aliases, facts, provenance links and admin membership."""
        entity_id = entity_id_for_slug(item.slug)

        # --- aliases: canonical name variants are auto-generated so that
        # "Godavari" resolves even though the canonical name is
        # "Godavari River". Explicit aliases are added on top.
        alias_forms: dict[str, str] = {}
        for raw in [item.canonical_name, *item.aliases]:
            for normalized in {normalize_basic(raw), normalize_name(raw)}:
                if normalized and normalized not in alias_forms:
                    alias_forms[normalized] = raw
        for normalized, display in alias_forms.items():
            self.session.add(
                EntityAlias(
                    entity_id=entity_id,
                    alias=display,
                    normalized_alias=normalized,
                    alias_type=(
                        AliasType.OFFICIAL.value
                        if display == item.canonical_name
                        else AliasType.COMMON.value
                    ),
                    is_verified=True,
                )
            )
            self.report.aliases += 1

        for order, fact in enumerate(item.facts):
            self.session.add(
                EntityFact(
                    entity_id=entity_id,
                    fact_key=fact.key,
                    label=fact.label,
                    value_text=fact.text,
                    value_numeric=fact.numeric,
                    unit=fact.unit,
                    source_id=source_id_for_slug(fact.source) if fact.source else None,
                    verification_status=(
                        VerificationStatus.VERIFIED.value
                        if fact.source
                        else VerificationStatus.REVIEW_REQUIRED.value
                    ),
                    display_order=order,
                )
            )
            self.report.facts += 1

        for source_slug in item.sources:
            self.session.add(
                EntitySourceLink(
                    entity_id=entity_id,
                    source_id=source_id_for_slug(source_slug),
                    claim_key="entity",
                    verification_status=VerificationStatus.VERIFIED.value,
                )
            )

        for membership, codes in item.admin_regions.items():
            for order, code in enumerate(codes):
                self.session.add(
                    EntityAdminRegion(
                        entity_id=entity_id,
                        admin_region_id=admin_region_id_for_code(code),
                        membership=membership,
                        is_primary=(order == 0),
                        display_order=order,
                    )
                )
                self.report.admin_links += 1

    async def _write_geometry(self, item: SeedEntity) -> None:
        if item.geometry is None:
            self.report.warnings.append(f"{item.slug}: no geometry (cannot be mapped)")
            return

        entity_id = entity_id_for_slug(item.slug)
        try:
            kind, shape = _build_shape(item.geometry)
        except Exception as exc:  # noqa: BLE001
            self.report.rejected.append(f"{item.slug}: bad geometry: {exc}")
            return

        if shape.is_empty:
            self.report.rejected.append(f"{item.slug}: geometry is empty")
            return

        approximate = item.geometry.approximate
        if approximate is None:
            # Points are exact coordinates; hand-authored shapes are not.
            approximate = kind is not GeometryKind.POINT

        bounds = item.geometry.bbox or shape.bounds
        min_lng, min_lat, max_lng, max_lat = bounds
        crosses = _crosses_antimeridian(shape)
        if item.geometry.bbox is not None and min_lng > max_lng:
            # An explicit bbox whose western edge is east of its eastern edge
            # is how the seed encodes a feature spanning +/-180 (the Pacific).
            crosses = True

        tolerance = SIMPLIFY_TOLERANCE[kind]
        wkt = shape.wkt

        row = EntityGeometry(
            entity_id=entity_id,
            geometry_kind=kind.value,
            geom=f"SRID=4326;{wkt}",
            bbox_min_lng=min_lng,
            bbox_min_lat=min_lat,
            bbox_max_lng=max_lng,
            bbox_max_lat=max_lat,
            crosses_antimeridian=crosses,
            is_primary=True,
            is_approximate=approximate,
            geometry_version=1,
            verification_status=(
                VerificationStatus.REVIEW_REQUIRED.value
                if approximate
                else VerificationStatus.VERIFIED.value
            ),
            geometry_source_id=(
                source_id_for_slug(item.geometry.source) if item.geometry.source else None
            ),
        )
        self.session.add(row)
        await self.session.flush()

        # Derive the display copy and the representative point in PostGIS,
        # so the same code path runs for seeded and imported data.
        await self.session.execute(
            text(
                """
                UPDATE entity_geometries
                   SET geom_simplified = CASE
                           WHEN :tol > 0 THEN ST_SimplifyPreserveTopology(geom, :tol)
                           ELSE geom
                       END,
                       representative_point = CASE
                           WHEN GeometryType(geom) IN ('POLYGON','MULTIPOLYGON')
                               THEN ST_PointOnSurface(geom)
                           WHEN GeometryType(geom) IN ('LINESTRING','MULTILINESTRING')
                               THEN ST_LineInterpolatePoint(ST_LineMerge(geom), 0.5)
                           ELSE ST_Centroid(geom)
                       END
                 WHERE id = :row_id
                """
            ),
            {"tol": tolerance, "row_id": row.id},
        )

        self.report.geometries += 1
        if approximate:
            self.report.approximate_geometries += 1

    async def _write_relations(self, documents: list[SeedFile]) -> None:
        seen: set[tuple[str, str, str]] = set()
        for doc in documents:
            for relation in doc.relations:
                key = (relation.source, relation.relation.value, relation.target)
                if key in seen:
                    self.report.warnings.append(f"duplicate relation skipped: {key}")
                    continue
                seen.add(key)
                self.session.add(
                    EntityRelation(
                        source_entity_id=entity_id_for_slug(relation.source),
                        relation_type=relation.relation.value,
                        target_entity_id=entity_id_for_slug(relation.target),
                        source_id=(
                            source_id_for_slug(relation.evidence)
                            if relation.evidence
                            else None
                        ),
                        verification_status=VerificationStatus.VERIFIED.value,
                        display_order=relation.display_order,
                        note=relation.note,
                    )
                )
                self.report.relations += 1

    async def _link_region_entities(self, documents: list[SeedFile]) -> None:
        for doc in documents:
            for region in doc.admin_regions:
                if not region.entity_slug:
                    continue
                await self.session.execute(
                    text(
                        "UPDATE admin_regions SET entity_id = :eid WHERE code = :code"
                    ),
                    {
                        "eid": entity_id_for_slug(region.entity_slug),
                        "code": region.code.upper(),
                    },
                )

    # -- orchestration -----------------------------------------------------
    async def run(self) -> ImportReport:
        documents = self.read_files()
        if not self.report.ok:
            return self.report

        self._collect_keys(documents)
        self._validate_references(documents)
        if not self.report.ok:
            return self.report

        await self._wipe()
        await self._write_sources(documents)
        await self._write_admin_regions(documents)

        # Pass 1: parent rows only, flushed before anything references them.
        for doc in documents:
            for entity in doc.entities:
                await self._write_entity_core(entity)
                self.report.entities += 1
        await self.session.flush()

        # Pass 2: everything that points at a geo_entities row.
        for doc in documents:
            for entity in doc.entities:
                await self._write_entity_children(entity)
        await self.session.flush()

        for doc in documents:
            for entity in doc.entities:
                await self._write_geometry(entity)

        await self._write_relations(documents)
        await self.session.flush()
        await self._link_region_entities(documents)

        if not self.report.ok:
            await self.session.rollback()
            return self.report

        await self.session.commit()
        await self.session.execute(text("ANALYZE"))
        return self.report


async def load_seed(session: AsyncSession, seed_dir: Path | None = None) -> ImportReport:
    return await SeedLoader(session, seed_dir).run()


async def catalogue_is_empty(session: AsyncSession) -> bool:
    result = await session.execute(select(GeoEntity.id).limit(1))
    return result.first() is None
