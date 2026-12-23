from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class StaffLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=72)


class StaffUserProfile(BaseModel):
    id: str
    username: str
    display_name: str
    role: str
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: StaffUserProfile
