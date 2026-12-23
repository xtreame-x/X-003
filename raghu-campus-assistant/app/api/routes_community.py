from __future__ import annotations

import secrets
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_rate_limiter, require_staff_user
from app.config import Settings
from app.core.privacy import check_query_privacy
from app.core.rate_limit import EphemeralRateLimiter
from app.db.models import CampusNotice, Complaint, StaffUser, utcnow
from app.db.session import get_db
from app.schemas.community import (
    ComplaintCreateRequest,
    ComplaintListResponse,
    ComplaintOTPRequest,
    ComplaintOTPRequestResponse,
    ComplaintOTPVerifyRequest,
    ComplaintOTPVerifyResponse,
    ComplaintResponse,
    ComplaintSubmitResponse,
    ComplaintUpdateRequest,
    NoticeCreateRequest,
    NoticeListResponse,
    NoticeResponse,
)
from app.services.complaint_guard import assess_complaint_genuineness
from app.services.otp_service import ComplaintOTPService, mask_email, normalize_gmail

router = APIRouter(prefix="/api", tags=["Complaints & Notices"])

_SEVERITY_ORDER = {"urgent": 0, "warning": 1, "info": 2}


def _get_otp_service(request: Request) -> ComplaintOTPService:
    svc = getattr(request.app.state, "otp_service", None)
    if svc is None:
        svc = ComplaintOTPService()
        request.app.state.otp_service = svc
    return svc


def _to_complaint(c: Complaint) -> ComplaintResponse:
    return ComplaintResponse(
        id=c.id,
        reference_code=c.reference_code,
        category=c.category,
        subject=c.subject,
        description=c.description,
        status=c.status,
        verification_status=c.verification_status,
        verified_email_masked=c.verified_email_masked,
        admin_note=c.admin_note,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _to_notice(n: CampusNotice) -> NoticeResponse:
    return NoticeResponse(
        id=n.id,
        title=n.title,
        message=n.message,
        severity=n.severity,
        category=n.category,
        posted_by=n.posted_by,
        created_at=n.created_at,
    )


@router.post("/complaints/request-otp", response_model=ComplaintOTPRequestResponse)
def request_complaint_otp(
    payload: ComplaintOTPRequest,
    request: Request,
    settings: Settings = Depends(get_app_settings),
    limiter: EphemeralRateLimiter = Depends(get_rate_limiter),
    otp_service: ComplaintOTPService = Depends(_get_otp_service),
) -> ComplaintOTPRequestResponse:
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.allow("complaint_otp", client_host, limit=8)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many OTP requests. Please wait a minute and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        delivery_mode, dev_otp = otp_service.request_otp(payload.email, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    msg = (
        "A 6-digit verification OTP has been sent to your Gmail address."
        if delivery_mode == "smtp"
        else "Local dev mode (SMTP not configured): use the preview OTP shown below."
    )
    return ComplaintOTPRequestResponse(
        otp_sent=True,
        delivery_mode=delivery_mode,
        expires_in_seconds=600,
        message=msg,
        dev_otp_preview=dev_otp,
    )


@router.post("/complaints/verify-otp", response_model=ComplaintOTPVerifyResponse)
def verify_complaint_otp(
    payload: ComplaintOTPVerifyRequest,
    settings: Settings = Depends(get_app_settings),
    otp_service: ComplaintOTPService = Depends(_get_otp_service),
) -> ComplaintOTPVerifyResponse:
    try:
        token = otp_service.verify_otp_and_issue_token(payload.email, payload.otp, settings)
        norm = normalize_gmail(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ComplaintOTPVerifyResponse(
        verified=True,
        otp_token=token,
        email_masked=mask_email(norm),
    )


@router.post("/complaints", response_model=ComplaintSubmitResponse, status_code=status.HTTP_201_CREATED)
def submit_complaint(
    payload: ComplaintCreateRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: EphemeralRateLimiter = Depends(get_rate_limiter),
    otp_service: ComplaintOTPService = Depends(_get_otp_service),
) -> ComplaintSubmitResponse:
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.allow("complaint", client_host, limit=15)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many submissions. Please wait a minute and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    combined = f"{payload.subject}\n{payload.description}"
    privacy = check_query_privacy(combined)
    if privacy.blocked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "For your privacy, please do not include Aadhaar numbers, passwords, phone numbers, "
                "emails, or roll numbers in a complaint. Describe only the issue and location/department."
            ),
        )

    verdict = assess_complaint_genuineness(payload.subject, payload.description)
    verification_status = "anonymous_genuine"
    email_masked: str | None = None

    if not verdict.is_genuine:
        if not payload.otp_token:
            response.status_code = status.HTTP_202_ACCEPTED
            return ComplaintSubmitResponse(
                submitted=False,
                verification_required=True,
                reason=verdict.reason,
                message=(
                    f"This complaint looks flagged ({verdict.reason}). "
                    "Are you sure you still want to submit it? If yes, please verify with your Gmail OTP."
                ),
                complaint=None,
            )
        try:
            email_masked = otp_service.verify_complaint_token(payload.otp_token, settings)
            verification_status = "otp_verified"
        except (jwt.PyJWTError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Gmail OTP verification is invalid or expired. Please verify again.",
            ) from exc

    year = datetime.now(timezone.utc).strftime("%Y")
    ref = f"CMP-{year}-{secrets.token_hex(2).upper()}"
    complaint = Complaint(
        reference_code=ref,
        category=payload.category,
        subject=payload.subject,
        description=payload.description,
        status="open",
        verification_status=verification_status,
        verified_email_masked=email_masked,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(complaint)
    db.commit()
    db.refresh(complaint)
    return ComplaintSubmitResponse(
        submitted=True,
        verification_required=False,
        reason=None,
        message=f"Submitted successfully! Reference ID: {complaint.reference_code}.",
        complaint=_to_complaint(complaint),
    )


@router.get("/complaints", response_model=ComplaintListResponse)
def list_complaints(
    db: Session = Depends(get_db),
    _staff: StaffUser = Depends(require_staff_user),
) -> ComplaintListResponse:
    rows = db.execute(select(Complaint).order_by(Complaint.created_at.desc())).scalars().all()
    return ComplaintListResponse(items=[_to_complaint(r) for r in rows], total=len(rows))


@router.patch("/complaints/{complaint_id}", response_model=ComplaintResponse)
def update_complaint(
    complaint_id: str,
    payload: ComplaintUpdateRequest,
    db: Session = Depends(get_db),
    _staff: StaffUser = Depends(require_staff_user),
) -> ComplaintResponse:
    row = db.get(Complaint, complaint_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Complaint not found.")
    row.status = payload.status
    if payload.admin_note is not None:
        row.admin_note = payload.admin_note.strip()[:1000] or None
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _to_complaint(row)


@router.get("/notices", response_model=NoticeListResponse)
def list_public_notices(db: Session = Depends(get_db)) -> NoticeListResponse:
    rows = db.execute(
        select(CampusNotice).where(CampusNotice.is_active.is_(True)).order_by(CampusNotice.created_at.desc())
    ).scalars().all()
    rows.sort(key=lambda n: (_SEVERITY_ORDER.get(n.severity, 2), -n.created_at.timestamp()))
    urgent_count = sum(1 for n in rows if n.severity == "urgent")
    return NoticeListResponse(
        items=[_to_notice(n) for n in rows],
        total=len(rows),
        urgent_count=urgent_count,
    )


@router.post("/notices", response_model=NoticeResponse, status_code=status.HTTP_201_CREATED)
def create_notice(
    payload: NoticeCreateRequest,
    db: Session = Depends(get_db),
    staff: StaffUser = Depends(require_staff_user),
) -> NoticeResponse:
    notice = CampusNotice(
        title=payload.title.strip(),
        message=payload.message.strip(),
        severity=payload.severity,
        category=payload.category.strip() or "General",
        posted_by=staff.display_name,
        is_active=True,
        created_at=utcnow(),
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return _to_notice(notice)


@router.delete("/notices/{notice_id}", status_code=status.HTTP_200_OK)
def remove_notice(
    notice_id: str,
    db: Session = Depends(get_db),
    _staff: StaffUser = Depends(require_staff_user),
) -> dict:
    notice = db.get(CampusNotice, notice_id)
    if notice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notice not found.")
    notice.is_active = False
    db.commit()
    return {"status": "removed", "notice_id": notice_id}
