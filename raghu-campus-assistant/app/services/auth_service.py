from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import StaffUser, utcnow

logger = logging.getLogger(__name__)


def bootstrap_staff_user(db: Session, settings: Settings) -> StaffUser:
    """Ensure the configured default staff account exists (idempotent)."""
    existing = db.execute(
        select(StaffUser).where(StaffUser.username == settings.staff_username)
    ).scalar_one_or_none()

    if existing is not None:
        return existing

    user = StaffUser(
        username=settings.staff_username,
        display_name=settings.staff_display_name,
        password_hash=hash_password(settings.staff_password),
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Bootstrapped staff account '%s'.", user.username)
    return user


def authenticate_staff(db: Session, username: str, password: str, settings: Settings) -> tuple[StaffUser, str, int] | None:
    user = db.execute(
        select(StaffUser).where(StaffUser.username == username.strip())
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(subject=user.username, role=user.role, settings=settings)
    return user, token, expires_in
