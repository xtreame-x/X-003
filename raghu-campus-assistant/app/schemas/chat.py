from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000, description="Student question in English, Telugu, or Tenglish.")
    language: Literal["auto", "en", "te"] = "auto"

    @field_validator("message")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be empty.")
        return cleaned


class Citation(BaseModel):
    document_id: str
    filename: str
    title: str
    category: str
    page_number: int | None = None
    section_label: str | None = None
    label: str
    excerpt: str
    score: float
    download_url: str


class ChatResponse(BaseModel):
    answer: str
    fallback: bool
    fallback_headline: str | None = None
    detected_language: Literal["en", "te", "tenglish"]
    privacy_blocked: bool = False
    confidence: float
    citations: list[Citation] = Field(default_factory=list)
    provider: str
    office_desk: str | None = None
    privacy_notice: str = "Anonymous helpdesk — no query or personal ID is stored."
