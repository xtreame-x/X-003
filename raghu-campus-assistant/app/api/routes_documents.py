from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_document_service, require_staff_user
from app.db.models import Document, DocumentChunk, StaffUser, SyncStatus
from app.db.session import get_db, get_session_factory
from app.schemas.documents import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentPreviewPage,
    DocumentPreviewResponse,
    DocumentResponse,
    DocumentVersionResponse,
    PublicDocumentListResponse,
    PublicDocumentResponse,
    ReindexResponse,
)
from app.services.document_service import DocumentService
from app.services.parser import extract_document_pages

router = APIRouter(prefix="/api", tags=["Documents"])


def _resolve_uploader_names(db: Session, usernames: set[str]) -> dict[str, str]:
    mapping: dict[str, str] = {"system": "Raghu Office (Seed)"}
    lookup = [u for u in usernames if u and u != "system"]
    if lookup:
        rows = db.execute(
            select(StaffUser.username, StaffUser.display_name).where(StaffUser.username.in_(lookup))
        ).all()
        for username, display_name in rows:
            mapping[username] = display_name
    return mapping


def _to_public(doc: Document, name_map: dict[str, str]) -> PublicDocumentResponse:
    return PublicDocumentResponse(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        category=doc.category,
        content_type=doc.content_type,
        file_size=doc.file_size,
        page_count=doc.page_count,
        version=doc.version,
        sync_status=doc.sync_status,
        uploaded_by=doc.uploaded_by,
        uploaded_by_name=name_map.get(doc.uploaded_by, doc.uploaded_by),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        download_url=f"/api/documents/{doc.id}/file",
        inline_url=f"/api/documents/{doc.id}/file?inline=true",
        thumbnail_url=f"/api/documents/{doc.id}/thumbnail?v={doc.version}",
        preview_url=f"/api/documents/{doc.id}/preview",
    )


def _to_staff(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        category=doc.category,
        content_type=doc.content_type,
        file_size=doc.file_size,
        checksum_sha256=doc.checksum_sha256,
        version=doc.version,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        sync_status=doc.sync_status,
        sync_error=doc.sync_error,
        embedding_model=doc.embedding_model,
        is_archived=doc.is_archived,
        uploaded_by=doc.uploaded_by,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        last_synced_at=doc.last_synced_at,
        download_url=f"/api/documents/{doc.id}/file",
    )


@router.get("/documents/public", response_model=PublicDocumentListResponse)
def list_public_circulars(
    category: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$"),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> PublicDocumentListResponse:
    docs = doc_service.list_documents(
        db,
        category=category,
        search=search,
        include_archived=False,
        sort=sort,
    )
    active_indexed = [d for d in docs if d.sync_status == SyncStatus.INDEXED.value]
    name_map = _resolve_uploader_names(db, {d.uploaded_by for d in active_indexed})
    return PublicDocumentListResponse(
        items=[_to_public(d, name_map) for d in active_indexed],
        total=len(active_indexed),
    )


@router.get("/documents", response_model=DocumentListResponse)
def list_staff_documents(
    category: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    include_archived: bool = Query(default=False),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> DocumentListResponse:
    docs = doc_service.list_documents(
        db,
        category=category,
        search=search,
        include_archived=include_archived,
    )
    return DocumentListResponse(items=[_to_staff(d) for d in docs], total=len(docs))


@router.get("/documents/{document_id}", response_model=DocumentDetailResponse)
def get_document_detail(
    document_id: str,
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> DocumentDetailResponse:
    doc = doc_service.get_document(db, document_id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    base = _to_staff(doc).model_dump()
    versions = [
        DocumentVersionResponse(
            id=v.id,
            version=v.version,
            filename=v.filename,
            file_size=v.file_size,
            checksum_sha256=v.checksum_sha256,
            uploaded_by=v.uploaded_by,
            notes=v.notes,
            created_at=v.created_at,
        )
        for v in doc.versions
    ]
    return DocumentDetailResponse(**base, versions=versions)


@router.get("/documents/{document_id}/file")
def download_official_circular(
    document_id: str,
    inline: bool = Query(default=False, description="Render inline in browser preview instead of forcing download."),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> FileResponse:
    doc = doc_service.get_document(db, document_id)
    if doc is None or doc.is_archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Official circular not found.")
    try:
        file_path = doc_service.get_document_file_path(doc)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored circular file is missing.")
    return FileResponse(
        path=str(file_path),
        media_type=doc.content_type,
        filename=doc.filename,
        content_disposition_type="inline" if inline else "attachment",
    )


@router.get("/documents/{document_id}/thumbnail")
def get_document_thumbnail(
    document_id: str,
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> FileResponse:
    doc = doc_service.get_document(db, document_id)
    if doc is None or doc.is_archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Official circular not found.")

    first_chunk = db.execute(
        select(DocumentChunk.content)
        .where(DocumentChunk.document_id == doc.id)
        .order_by(DocumentChunk.chunk_index.asc())
        .limit(1)
    ).scalar_one_or_none()

    try:
        thumb_path = doc_service.thumbnail_service.get_or_create_thumbnail(
            doc_id=doc.id,
            version=doc.version,
            stored_path=doc.stored_path,
            title=doc.title,
            category=doc.category,
            filename=doc.filename,
            excerpt=first_chunk or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    return FileResponse(
        path=str(thumb_path),
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=86400",
            "ETag": f'"{doc.id}-v{doc.version}"',
        },
    )


@router.get("/documents/{document_id}/preview", response_model=DocumentPreviewResponse)
def preview_official_circular(
    document_id: str,
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
) -> DocumentPreviewResponse:
    doc = doc_service.get_document(db, document_id)
    if doc is None or doc.is_archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Official circular not found.")

    name_map = _resolve_uploader_names(db, {doc.uploaded_by})
    pages: list[DocumentPreviewPage] = []
    try:
        file_path = doc_service.get_document_file_path(doc)
        if file_path.exists():
            extracted = extract_document_pages(file_path)
            pages = [DocumentPreviewPage(page_number=p.page_number, text=p.text) for p in extracted[:15]]
    except Exception:
        chunks = db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.chunk_index.asc())
        ).scalars().all()
        if chunks:
            pages = [DocumentPreviewPage(page_number=1, text="\n\n".join(c.content for c in chunks[:10]))]

    return DocumentPreviewResponse(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        category=doc.category,
        content_type=doc.content_type,
        file_size=doc.file_size,
        page_count=doc.page_count,
        version=doc.version,
        uploaded_by=doc.uploaded_by,
        uploaded_by_name=name_map.get(doc.uploaded_by, doc.uploaded_by),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        download_url=f"/api/documents/{doc.id}/file",
        inline_url=f"/api/documents/{doc.id}/file?inline=true",
        thumbnail_url=f"/api/documents/{doc.id}/thumbnail?v={doc.version}",
        is_pdf=doc.content_type == "application/pdf",
        pages=pages,
    )


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_circular(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    category: str = Form("General"),
    title: str | None = Form(None),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    staff: StaffUser = Depends(require_staff_user),
) -> DocumentResponse:
    max_bytes = doc_service.settings.max_upload_size_bytes
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {doc_service.settings.max_upload_size_mb} MB.",
        )

    try:
        doc = doc_service.create_document(
            db=db,
            filename=file.filename or "circular.pdf",
            data=data,
            category=category,
            title=title,
            uploaded_by=staff.username,
            notes=notes,
            run_index_sync=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    background_tasks.add_task(doc_service.index_document_background, get_session_factory(), doc.id)
    return _to_staff(doc)


@router.post("/documents/{document_id}/replace", response_model=DocumentResponse)
async def replace_circular(
    document_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    category: str | None = Form(None),
    title: str | None = Form(None),
    notes: str | None = Form(None),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    staff: StaffUser = Depends(require_staff_user),
) -> DocumentResponse:
    max_bytes = doc_service.settings.max_upload_size_bytes
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {doc_service.settings.max_upload_size_mb} MB.",
        )

    try:
        doc = doc_service.replace_document(
            db=db,
            document_id=document_id,
            filename=file.filename or "circular.pdf",
            data=data,
            uploaded_by=staff.username,
            category=category,
            title=title,
            notes=notes,
            run_index_sync=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    background_tasks.add_task(doc_service.index_document_background, get_session_factory(), doc.id)
    return _to_staff(doc)


@router.post("/documents/{document_id}/reindex", response_model=ReindexResponse)
def reindex_circular(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> ReindexResponse:
    doc = doc_service.get_document(db, document_id)
    if doc is None or doc.is_archived:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    doc.sync_status = SyncStatus.QUEUED.value
    doc.sync_error = None
    db.commit()
    background_tasks.add_task(doc_service.index_document_background, get_session_factory(), doc.id)
    return ReindexResponse(
        document_id=doc.id,
        queued_count=1,
        status="queued",
        message=f"Re-indexing queued for '{doc.filename}'.",
    )


@router.post("/kb/reindex-all", response_model=ReindexResponse)
def reindex_all_circulars(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> ReindexResponse:
    docs = doc_service.list_documents(db, include_archived=False)
    doc_ids = [d.id for d in docs]
    for d in docs:
        d.sync_status = SyncStatus.QUEUED.value
        d.sync_error = None
    db.commit()
    background_tasks.add_task(doc_service.reindex_all_background, get_session_factory(), doc_ids)
    return ReindexResponse(
        document_id=None,
        queued_count=len(doc_ids),
        status="queued",
        message=f"Re-indexing queued for {len(doc_ids)} active circular(s).",
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_200_OK)
def delete_circular(
    document_id: str,
    hard: bool = Query(default=False, description="Permanently delete file bytes and version history."),
    db: Session = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    _staff: StaffUser = Depends(require_staff_user),
) -> dict:
    deleted = doc_service.archive_document(db, document_id, hard_delete=hard)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return {
        "status": "deleted" if hard else "archived",
        "document_id": document_id,
    }
