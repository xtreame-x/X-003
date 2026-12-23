from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_rate_limiter, require_staff_user
from app.config import Settings
from app.core.rate_limit import EphemeralRateLimiter
from app.db.models import StaffUser
from app.db.session import get_db
from app.schemas.auth import StaffLoginRequest, StaffUserProfile, TokenResponse
from app.services.auth_service import authenticate_staff

router = APIRouter(prefix="/api/auth", tags=["Staff Authentication"])


@router.post("/login", response_model=TokenResponse)
def staff_login(
    payload: StaffLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: EphemeralRateLimiter = Depends(get_rate_limiter),
) -> TokenResponse:
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = limiter.allow("login", client_host, limit=settings.login_rate_limit_per_min)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    result = authenticate_staff(db, payload.username, payload.password, settings)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid staff username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user, token, expires_in = result
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=StaffUserProfile(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role,
            last_login_at=user.last_login_at,
        ),
    )


@router.get("/me", response_model=StaffUserProfile)
def get_current_staff_profile(current_user: StaffUser = Depends(require_staff_user)) -> StaffUserProfile:
    return StaffUserProfile(
        id=current_user.id,
        username=current_user.username,
        display_name=current_user.display_name,
        role=current_user.role,
        last_login_at=current_user.last_login_at,
    )
