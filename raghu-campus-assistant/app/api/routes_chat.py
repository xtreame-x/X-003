from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_chat_service, get_rate_limiter
from app.config import Settings
from app.core.rate_limit import EphemeralRateLimiter
from app.db.session import get_db
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api", tags=["Student Chatbot"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Anonymous bilingual student Q&A",
    description=(
        "Answers questions in English, Telugu, or mixed Tenglish strictly from indexed "
        "official circulars. Never stores raw queries or personal identifiers."
    ),
)
def ask_campus_assistant(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    chat_service: ChatService = Depends(get_chat_service),
    limiter: EphemeralRateLimiter = Depends(get_rate_limiter),
) -> ChatResponse:
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.allow("chat", client_host, limit=settings.chat_rate_limit_per_min)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please pause briefly and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    return chat_service.answer_question(
        db=db,
        message=payload.message,
        language_hint=payload.language,
    )
