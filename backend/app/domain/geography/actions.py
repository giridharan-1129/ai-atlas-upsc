"""Map-action construction and validation.

Two rules enforced here, both from spec 10:

1. An action may only reference an entity id that is present in THIS response's
   entity set. That makes it impossible for an action to point at something the
   client cannot resolve, and closes the door on model-invented ids.
2. An entity with no usable camera target never produces a camera action.
"""

from __future__ import annotations

import uuid

from app.schemas.entity import EntitySummary
from app.schemas.map import (
    ClearSelectionAction,
    FitEntitiesAction,
    FlyToEntityAction,
    HighlightEntitiesAction,
    MapAction,
    ShowEntityDetailsAction,
)


def mappable(entities: list[EntitySummary]) -> list[EntitySummary]:
    """Entities that can actually be shown on the map."""
    return [e for e in entities if e.camera is not None]


def build_focus_actions(
    entities: list[EntitySummary],
    *,
    max_entities: int,
    show_details: bool = True,
) -> list[MapAction]:
    """Actions for a single-entity answer ("Show the Nathu La pass")."""
    targets = mappable(entities)
    if not targets:
        return []

    primary = targets[0]
    actions: list[MapAction] = [
        HighlightEntitiesAction(
            entity_ids=[e.id for e in targets[:max_entities]], emphasis="primary"
        )
    ]
    if primary.camera and primary.camera.kind == "point":
        actions.append(FlyToEntityAction(entity_id=primary.id))
    else:
        actions.append(FitEntitiesAction(entity_ids=[primary.id]))

    if show_details:
        actions.append(ShowEntityDetailsAction(entity_id=primary.id))
    return actions


def build_collection_actions(
    entities: list[EntitySummary], *, max_entities: int
) -> list[MapAction]:
    """Actions for a result set ("National parks in Madhya Pradesh")."""
    targets = mappable(entities)[:max_entities]
    if not targets:
        return []
    ids = [e.id for e in targets]
    return [
        HighlightEntitiesAction(entity_ids=ids, emphasis="primary"),
        FitEntitiesAction(entity_ids=ids, max_zoom=9.0),
    ]


def build_relation_actions(
    main: EntitySummary | None,
    related: list[EntitySummary],
    *,
    max_entities: int,
) -> list[MapAction]:
    """Actions for a relation answer, styling the main feature distinctly."""
    actions: list[MapAction] = []
    related_targets = mappable(related)[:max_entities]
    main_mappable = main is not None and main.camera is not None

    if main_mappable:
        actions.append(
            HighlightEntitiesAction(entity_ids=[main.id], emphasis="primary")  # type: ignore[union-attr]
        )
    if related_targets:
        actions.append(
            HighlightEntitiesAction(
                entity_ids=[e.id for e in related_targets], emphasis="secondary"
            )
        )

    fit_ids = [e.id for e in related_targets]
    if main_mappable:
        fit_ids = [main.id] + fit_ids  # type: ignore[union-attr]
    if fit_ids:
        actions.append(FitEntitiesAction(entity_ids=fit_ids, max_zoom=9.0))
    if main_mappable:
        actions.append(ShowEntityDetailsAction(entity_id=main.id))  # type: ignore[union-attr]
    return actions


def validate_actions(
    actions: list[MapAction],
    entities: list[EntitySummary],
    *,
    max_entities: int,
) -> list[MapAction]:
    """Final gate before the response leaves the server.

    Drops any action referencing an unknown id, and truncates oversized id
    arrays. An action that becomes empty is removed entirely rather than sent
    as a no-op the frontend would have to special-case.
    """
    known: set[uuid.UUID] = {e.id for e in entities if e.camera is not None}
    cleaned: list[MapAction] = []

    for action in actions:
        if isinstance(action, (FlyToEntityAction, ShowEntityDetailsAction)):
            if action.entity_id in known:
                cleaned.append(action)
            continue

        if isinstance(action, (FitEntitiesAction, HighlightEntitiesAction)):
            ids = [i for i in action.entity_ids if i in known][:max_entities]
            if not ids:
                continue
            cleaned.append(action.model_copy(update={"entity_ids": ids}))
            continue

        if isinstance(action, ClearSelectionAction):
            cleaned.append(action)
            continue

        # Any other action type is outside the allowlist: drop silently.
    return cleaned
