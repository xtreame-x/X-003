from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CategoryType = Literal["Fees", "Timetable", "Certificates", "Hostel", "General"]
SyncStatusType = Literal["queued", "syncing", "indexed", "failed"]


class PublicDocumentResponse(BaseModel):
    id: str
    filename: str
    title: str
    category: str
    content_type: str
    file_size: int
    page_count: int
    version: int
    sync_status: str
    uploaded_by: str
    uploaded_by_name: str
    created_at: datetime
    updated_at: datetime
    download_url: str
    inline_url: str
    thumbnail_url: str
    preview_url: str


class DocumentPreviewPage(BaseModel):
    page_number: int
    text: str


class DocumentPreviewResponse(BaseModel):
    id: str
    filename: str
    title: str
    category: str
    content_type: str
    file_size: int
    page_count: int
    version: int
    uploaded_by: str
    uploaded_by_name: str
    created_at: datetime
    updated_at: datetime
    download_url: str
    inline_url: str
    thumbnail_url: str
    is_pdf: bool
    pages: list[DocumentPreviewPage] = Field(default_factory=list)


class DocumentVersionResponse(BaseModel):
    id: str
    version: int
    filename: str
    file_size: int
    checksum_sha256: str
    uploaded_by: str
    notes: str | None = None
    created_at: datetime


class DocumentResponse(BaseModel):
    id: str
    filename: str
    title: str
    category: str
    content_type: str
    file_size: int
    checksum_sha256: str
    version: int
    page_count: int
    chunk_count: int
    sync_status: str
    sync_error: str | None = None
    embedding_model: str | None = None
    is_archived: bool
    uploaded_by: str
    created_at: datetime
    updated_at: datetime
    last_synced_at: datetime | None = None
    download_url: str


class DocumentDetailResponse(DocumentResponse):
    versions: list[DocumentVersionResponse] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int


class PublicDocumentListResponse(BaseModel):
    items: list[PublicDocumentResponse]
    total: int


class KBHealthResponse(BaseModel):
    status: Literal["live", "syncing", "degraded", "empty"]
    indexed_documents: int
    syncing_documents: int
    failed_documents: int
    total_documents: int
    total_chunks: int
    embedding_provider: str
    embedding_model: str
    generator_provider: str
    last_embedding_sync_at: datetime | None = None
    privacy_mode: str = "zero-pii"


class ReindexResponse(BaseModel):
    document_id: str | None = None
    queued_count: int
    status: str
    message: str


class AggregateMetricsResponse(BaseModel):
    total_queries: int
    grounded_answers: int
    office_fallbacks: int
    pii_blocked: int
    days_tracked: int
