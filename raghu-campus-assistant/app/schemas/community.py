from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ComplaintCategory = Literal["Fees", "Exams", "Hostel", "Transport", "Library", "Infrastructure", "General"]
ComplaintStatus = Literal["open", "in_progress", "resolved"]
NoticeSeverity = Literal["urgent", "warning", "info"]


class ComplaintCreateRequest(BaseModel):
    category: ComplaintCategory = "General"
    subject: str = Field(..., min_length=3, max_length=160)
    description: str = Field(..., min_length=5, max_length=2000)
    otp_token: str | None = Field(default=None, max_length=1024)

    @field_validator("subject", "description")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class ComplaintUpdateRequest(BaseModel):
    status: ComplaintStatus
    admin_note: str | None = Field(default=None, max_length=1000)


class ComplaintResponse(BaseModel):
    id: str
    reference_code: str
    category: str
    subject: str
    description: str
    status: str
    verification_status: str = "anonymous_genuine"
    verified_email_masked: str | None = None
    admin_note: str | None = None
    created_at: datetime
    updated_at: datetime


class ComplaintSubmitResponse(BaseModel):
    submitted: bool
    verification_required: bool = False
    reason: str | None = None
    message: str
    complaint: ComplaintResponse | None = None


class ComplaintOTPRequest(BaseModel):
    email: str = Field(..., min_length=11, max_length=120)


class ComplaintOTPRequestResponse(BaseModel):
    otp_sent: bool
    delivery_mode: Literal["smtp", "dev_preview"]
    expires_in_seconds: int = 600
    message: str
    dev_otp_preview: str | None = None


class ComplaintOTPVerifyRequest(BaseModel):
    email: str = Field(..., min_length=11, max_length=120)
    otp: str = Field(..., min_length=6, max_length=6)


class ComplaintOTPVerifyResponse(BaseModel):
    verified: bool
    otp_token: str
    email_masked: str


class ComplaintListResponse(BaseModel):
    items: list[ComplaintResponse]
    total: int


class NoticeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=180)
    message: str = Field(..., min_length=5, max_length=1500)
    severity: NoticeSeverity = "info"
    category: str = Field(default="General", max_length=64)


class NoticeResponse(BaseModel):
    id: str
    title: str
    message: str
    severity: str
    category: str
    posted_by: str
    created_at: datetime


class NoticeListResponse(BaseModel):
    items: list[NoticeResponse]
    total: int
    urgent_count: int
