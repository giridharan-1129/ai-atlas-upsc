"""Server-side camera target derivation.

Every camera destination the browser receives is computed here, from PostGIS
geometry. No model output and no client input ever becomes a coordinate
(spec 5.6, 11.1).

The backend decides *where* the camera may go. The frontend decides *how* to
get there - zoom level, padding, duration, easing - because those depend on
viewport size and panel layout, which the server cannot know.
"""

from __future__ import annotations

from app.repositories.entity_repository import POINT_SPAN_EPSILON, EntityRow
from app.schemas.entity import CameraTarget

#: Hard sanity bounds. A camera target outside these is a data bug, and we
#: drop it rather than fly the map somewhere nonsensical.
_MAX_LAT = 85.05112878  # Web Mercator limit
_MIN_LAT = -85.05112878


def _valid_lng(value: float | None) -> bool:
    return value is not None and -180.0 <= value <= 180.0


def _valid_lat(value: float | None) -> bool:
    return value is not None and _MIN_LAT <= value <= _MAX_LAT


def build_camera_target(row: EntityRow) -> CameraTarget | None:
    """Derive a validated camera target, or None when geometry is unusable.

    Returning None is the correct, deliberate outcome for an entity with no
    verified geometry: the caller then omits the map action entirely rather
    than guessing a location (spec 1.3 principle 5).
    """
    if row.geometry_kind is None:
        return None

    centre_lng, centre_lat = row.repr_lng, row.repr_lat
    bbox = row.bbox

    # Fall back to the bbox centre if the representative point is missing.
    if (not _valid_lng(centre_lng) or not _valid_lat(centre_lat)) and bbox:
        west, south, east, north = bbox
        centre_lat = (south + north) / 2.0
        if row.crosses_antimeridian and west > east:
            # Average across the seam: e.g. 120E and -70E -> 175E.
            span = (180.0 - west) + (east + 180.0)
            centre_lng = west + span / 2.0
            if centre_lng > 180.0:
                centre_lng -= 360.0
        else:
            centre_lng = (west + east) / 2.0

    if not _valid_lng(centre_lng) or not _valid_lat(centre_lat):
        return None

    centre = (float(centre_lng), float(centre_lat))

    if bbox is None:
        return CameraTarget(kind="point", center=centre)

    west, south, east, north = bbox
    if not (_valid_lng(west) and _valid_lng(east)):
        return CameraTarget(kind="point", center=centre)
    south = max(_MIN_LAT, min(_MAX_LAT, south))
    north = max(_MIN_LAT, min(_MAX_LAT, north))
    if south > north:
        return CameraTarget(kind="point", center=centre)

    if row.crosses_antimeridian and west > east:
        span_lng = (180.0 - west) + (east + 180.0)
    else:
        span_lng = abs(east - west)
    span_lat = abs(north - south)

    # A true point (a peak, a pass, a dam) has a degenerate bbox and should be
    # flown to at a category zoom, not "fitted". A state stored as a point
    # plus a real bbox is an area and must be fitted.
    if span_lng < POINT_SPAN_EPSILON and span_lat < POINT_SPAN_EPSILON:
        return CameraTarget(kind="point", center=centre)

    return CameraTarget(
        kind="bounds",
        center=centre,
        bounds=(float(west), float(south), float(east), float(north)),
        crosses_antimeridian=row.crosses_antimeridian,
    )


def combined_bounds(
    targets: list[CameraTarget],
) -> tuple[float, float, float, float] | None:
    """Union of several camera targets, for fitting a result set.

    Any antimeridian-crossing member makes a naive union wrong (it would span
    the globe), so we decline rather than produce a bad fit; the caller falls
    back to focusing the single most relevant entity.
    """
    usable = [t for t in targets if t is not None]
    if not usable:
        return None
    if any(t.crosses_antimeridian for t in usable):
        return None

    west = min((t.bounds[0] if t.bounds else t.center[0]) for t in usable)
    south = min((t.bounds[1] if t.bounds else t.center[1]) for t in usable)
    east = max((t.bounds[2] if t.bounds else t.center[0]) for t in usable)
    north = max((t.bounds[3] if t.bounds else t.center[1]) for t in usable)

    if west > east or south > north:
        return None
    return (west, south, east, north)
