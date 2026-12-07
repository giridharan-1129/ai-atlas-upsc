"""Request correlation.

A single student query has to be traceable across the browser, FastAPI, the
database and (later) the LLM provider. We carry one id in a ContextVar so any
module can log it without threading it through every function signature.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

#: Header the frontend sends and the backend echoes back.
REQUEST_ID_HEADER = "X-Request-Id"


def new_request_id() -> str:
    return str(uuid.uuid4())


def set_request_id(value: str) -> None:
    _request_id.set(value)


def get_request_id() -> str:
    return _request_id.get() or "-"
