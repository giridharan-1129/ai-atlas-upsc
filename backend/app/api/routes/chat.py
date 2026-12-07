"""Natural-language chat endpoint."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends

from app.ai.engine import get_ai_engine
from app.api.deps import SessionDep, SettingsDep, chat_rate_limit
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(chat_rate_limit)])
async def chat(
    payload: ChatRequest, session: SessionDep, settings: SettingsDep
) -> ChatResponse:
    started = time.perf_counter()
    service = ChatService(session, settings, ai_engine=get_ai_engine(settings))
    response = await service.handle(payload)

    # Telemetry without the student's question text (spec 12.1).
    logger.info(
        "chat_handled",
        extra={
            "status": response.status,
            "resolution_path": response.resolution_path,
            "entity_count": len(response.entities),
            "action_count": len(response.map_actions),
            "diagnostic_code": response.diagnostic_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    )
    return response
