"""Canonical entity identifiers.

One convention, used everywhere (spec 8.1): the public `entity_id` is a UUID.

To keep seed files and fixtures readable we derive that UUID deterministically
from a human-authored slug with UUIDv5. Re-running the seed loader therefore
produces byte-identical ids, which means bookmarks, caches, tile keys and test
fixtures all stay valid across reloads.
"""

from __future__ import annotations

import re
import uuid

#: Fixed namespace for this product. Changing it would invalidate every id.
GEO_ENTITY_NAMESPACE = uuid.UUID("6f1b3c8e-2a47-5d9b-9c31-7e54a1d0b8f2")
SOURCE_NAMESPACE = uuid.UUID("b2d4a9f1-7c63-5e08-8a5d-10fb3c92e744")
ADMIN_REGION_NAMESPACE = uuid.UUID("c48e1a07-95b2-5f36-ab7c-2d61e089f5a3")

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def entity_id_for_slug(slug: str) -> uuid.UUID:
    return uuid.uuid5(GEO_ENTITY_NAMESPACE, slug)


def source_id_for_slug(slug: str) -> uuid.UUID:
    return uuid.uuid5(SOURCE_NAMESPACE, slug)


def admin_region_id_for_code(code: str) -> uuid.UUID:
    return uuid.uuid5(ADMIN_REGION_NAMESPACE, code.upper())


def is_valid_slug(slug: str) -> bool:
    return bool(_SLUG_RE.match(slug))


def parse_entity_id(raw: str) -> uuid.UUID | None:
    """Parse an externally supplied entity id.

    Returns None rather than raising: callers treat unparseable ids as
    'not found', never as a server error, because these arrive from the
    browser and (indirectly) from model output.
    """
    try:
        return uuid.UUID(str(raw))
    except (ValueError, AttributeError, TypeError):
        return None
