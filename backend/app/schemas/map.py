"""Map configuration and the allowlisted map-action contract.

The action list here is the *whole* vocabulary the browser will execute
(spec 5.6 / 10). Anything else is rejected on both sides.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class MapCamera(BaseModel):
    model_config = ConfigDict(extra="forbid")

    center: tuple[float, float]
    zoom: float
    min_zoom: float
    max_zoom: float


class LayerConfig(BaseModel):
    """One entry of the layer registry (spec 6.3).

    A registry entry is a *category group*, not a MapLibre layer. The renderer
    keeps four style layers (fill / line / circle / label) over a single source
    and styles them from the `group` feature property, so toggling a category
    is a filter change rather than adding and removing layers.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    entity_types: list[str]
    default_visible: bool = True
    min_zoom: float = 0.0
    max_zoom: float = 24.0
    color: str
    selectable: bool = True


class MapLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_features: int
    max_bbox_area_sq_deg: float
    max_action_entities: int


class MapConfigResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    style_url: str
    attribution: str
    camera: MapCamera
    layers: list[LayerConfig]
    limits: MapLimits
    layer_registry_version: str
    data_version: str


# ---------------------------------------------------------------------------
# map actions
# ---------------------------------------------------------------------------
class FlyToEntityAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["fly_to_entity"] = "fly_to_entity"
    entity_id: uuid.UUID


class FitEntitiesAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["fit_entities"] = "fit_entities"
    entity_ids: list[uuid.UUID] = Field(min_length=1)
    max_zoom: float | None = Field(default=None, ge=0.0, le=24.0)


class HighlightEntitiesAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["highlight_entities"] = "highlight_entities"
    entity_ids: list[uuid.UUID] = Field(min_length=1)
    #: Lets the renderer distinguish a main feature from its related features
    #: (e.g. a river versus its tributaries) using accessible styling.
    emphasis: Literal["primary", "secondary"] = "primary"


class ShowEntityDetailsAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["show_entity_details"] = "show_entity_details"
    entity_id: uuid.UUID


class ClearSelectionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["clear_selection"] = "clear_selection"


class ResetViewAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["reset_view"] = "reset_view"


MapAction = Annotated[
    FlyToEntityAction
    | FitEntitiesAction
    | HighlightEntitiesAction
    | ShowEntityDetailsAction
    | ClearSelectionAction
    | ResetViewAction,
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# feature delivery
# ---------------------------------------------------------------------------
class MapFeature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: dict[str, Any]


class MapFeatureCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[MapFeature]
    data_version: str
    truncated: bool = False
    returned: int = 0
