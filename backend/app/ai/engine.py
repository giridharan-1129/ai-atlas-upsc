"""Provider-neutral AI seam.

The deterministic engine is the product. This module is the single, optional
place where a model gets involved, and `get_ai_engine` returns None whenever a
provider is not configured - so every caller is forced to handle the no-AI case
and the atlas keeps working with the provider switched off (spec 1.3
principle 6, 7.5).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from app.core.config import Settings
from app.schemas.chat import ChatRequest, ChatResponse

if TYPE_CHECKING:
    from app.domain.geography.intent import ParsedIntent
    from app.services.chat_service import ChatService

logger = logging.getLogger(__name__)


@runtime_checkable
class AiEngine(Protocol):
    """What the chat service expects of any model provider.

    An implementation may ONLY return structured intent or explanatory text.
    It never produces entity ids, coordinates, geometry or map actions - those
    are derived server-side from canonical records (spec 11.1).
    """

    async def answer(
        self,
        *,
        request: ChatRequest,
        intent: ParsedIntent,
        chat_service: ChatService,
        deterministic: ChatResponse | None,
    ) -> ChatResponse | None: ...


_cached: AiEngine | None = None
_cache_key: tuple[bool, str, str] | None = None


def get_ai_engine(settings: Settings) -> AiEngine | None:
    """Build (and memoise) the configured engine, or None when unavailable."""
    global _cached, _cache_key

    if not settings.ai_available:
        return None

    key = (settings.ai_enabled, settings.ai_provider, settings.ai_intent_model)
    if _cached is not None and _cache_key == key:
        return _cached

    if settings.ai_provider == "openai":
        try:
            from app.ai.openai_engine import OpenAIEngine
        except ImportError:
            logger.warning("openai_sdk_missing_disabling_ai_path")
            return None
        _cached = OpenAIEngine(settings)
        _cache_key = key
        return _cached

    return None


def reset_ai_engine() -> None:
    """Clear the memoised engine. Used by tests and on config reload."""
    global _cached, _cache_key
    _cached = None
    _cache_key = None
