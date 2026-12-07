"""Chat request/response contract (spec 9.2 / 9.3)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.entity import EntitySummary, RelatedEntityOut, SourceOut
from app.schemas.map import MapAction

ChatStatus = Literal[
    "resolved",
    "clarification_required",
    "not_found",
    "out_of_scope",
    "partial",
]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=8, max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    #: Bounded canonical context, NOT a transcript (spec 3.10).
    context_entity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=8)
    locale: Literal["en-IN", "en-GB", "en-US"] = "en-IN"


class ClarificationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_id: uuid.UUID
    label: str
    description: str | None = None


class Clarification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    options: list[ClarificationOption] = Field(default_factory=list)


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    conversation_id: str | None = None
    status: ChatStatus
    answer: str
    entities: list[EntitySummary] = Field(default_factory=list)
    related: list[RelatedEntityOut] = Field(default_factory=list)
    map_actions: list[MapAction] = Field(default_factory=list)
    sources: list[SourceOut] = Field(default_factory=list)
    clarification: Clarification | None = None
    diagnostic_code: str | None = None
    #: "deterministic" or "ai"; lets the UI and telemetry show which path ran
    #: and proves the fast path is actually being taken.
    resolution_path: Literal["deterministic", "ai", "ai_fallback"] = "deterministic"
    #: True when any returned geometry is flagged approximate, so the UI can
    #: label it honestly rather than implying survey accuracy.
    has_approximate_geometry: bool = False
