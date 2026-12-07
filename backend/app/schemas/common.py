"""Shared response envelopes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="Stable machine-readable error code.")
    message: str = Field(description="Human-readable message, safe to display.")
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: ErrorBody
    request_id: str


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class ReadyCheck(BaseModel):
    name: str
    ok: bool
    detail: str | None = None
    latency_ms: float | None = None


class ReadyResponse(BaseModel):
    status: Literal["ready", "degraded"]
    checks: list[ReadyCheck]
