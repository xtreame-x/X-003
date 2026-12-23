from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_chat_service, get_document_service, require_staff_user
from app.config import Settings
from app.db.models import DailyQueryMetric, StaffUser
from app.db.session import get_db
from app.schemas.documents import AggregateMetricsResponse, KBHealthResponse
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api", tags=["Health & Telemetry"])


@router.get("/health")
def liveness(settings: Settings = Depends(get_app_settings)) -> dict:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "privacy_mode": "zero-pii",
    }


@router.get("/health/ready")
def readiness(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection is not ready.",
        ) from exc

    storage_ok = settings.storage_dir.exists() and settings.storage_dir.is_dir()
    if not storage_ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document storage directory is unavailable.",
        )
    return {"status": "ready", "database": "ok", "storage": "ok"}


@router.get("/kb/health", response_model=KBHealthResponse)
def knowledge_base_health(
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    chat_service: ChatService = Depends(get_chat_service),
) -> KBHealthResponse:
    stats = doc_service.get_kb_health(db)
    return KBHealthResponse(
        **stats,
        generator_provider=chat_service.generator.provider_name,
        privacy_mode="zero-pii",
    )


@router.get("/kb/metrics", response_model=AggregateMetricsResponse)
def aggregate_metrics(
    db: Session = Depends(get_db),
    chat_service: ChatService = Depends(get_chat_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> AggregateMetricsResponse:
    # Flush any buffered burst counts before reading aggregate totals
    chat_service.metrics_buffer.flush(db)
    row = db.execute(
        select(
            func.coalesce(func.sum(DailyQueryMetric.total_queries), 0),
            func.coalesce(func.sum(DailyQueryMetric.grounded_answers), 0),
            func.coalesce(func.sum(DailyQueryMetric.office_fallbacks), 0),
            func.coalesce(func.sum(DailyQueryMetric.pii_blocked), 0),
            func.count(DailyQueryMetric.metric_date),
        )
    ).one()
    return AggregateMetricsResponse(
        total_queries=int(row[0]),
        grounded_answers=int(row[1]),
        office_fallbacks=int(row[2]),
        pii_blocked=int(row[3]),
        days_tracked=int(row[4]),
    )
