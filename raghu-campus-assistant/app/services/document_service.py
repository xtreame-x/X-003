from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.core.security import resolve_safe_storage_path, validate_file_content
from app.db.models import (
    Document,
    DocumentCategory,
    DocumentChunk,
    DocumentVersion,
    KnowledgeBaseMeta,
    SyncStatus,
    utcnow,
)
from app.services.chunker import chunk_pages
from app.services.embeddings import EmbeddingProvider, serialize_vector
from app.services.parser import extract_document_pages
from app.services.thumbnail_service import ThumbnailService
from app.services.vector_store import HybridVectorStore

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {c.value for c in DocumentCategory}


def _normalize_category(category: str | None) -> str:
    if not category:
        return DocumentCategory.GENERAL.value
    cleaned = category.strip().title()
    return cleaned if cleaned in VALID_CATEGORIES else DocumentCategory.GENERAL.value


def _derive_title(filename: str, explicit_title: str | None) -> str:
    if explicit_title and explicit_title.strip():
        return explicit_title.strip()[:255]
    return Path(filename).stem.strip()[:255] or filename


class DocumentService:
    """Manages official college circular storage, versioning, indexing, and KB health."""

    def __init__(
        self,
        settings: Settings,
        embedder: EmbeddingProvider,
        vector_store: HybridVectorStore,
        thumbnail_service: ThumbnailService | None = None,
    ) -> None:
        self.settings = settings
        self.embedder = embedder
        self.vector_store = vector_store
        self.settings.storage_dir.mkdir(parents=True, exist_ok=True)
        self.thumbnail_service = thumbnail_service or ThumbnailService(self.settings.storage_dir)

    def _write_file_atomic(self, doc_id: str, version: int, safe_name: str, data: bytes) -> str:
        rel_name = f"{doc_id}_v{version}_{uuid.uuid4().hex[:8]}_{safe_name}"
        target = resolve_safe_storage_path(self.settings.storage_dir, rel_name)
        tmp_target = target.with_suffix(target.suffix + ".tmp")
        tmp_target.write_bytes(data)
        os.replace(tmp_target, target)
        return rel_name

    def _remove_file_quietly(self, stored_path: str) -> None:
        try:
            target = resolve_safe_storage_path(self.settings.storage_dir, stored_path)
            if target.exists() and target.is_file():
                target.unlink()
        except Exception as exc:
            logger.debug("Could not delete stored file %s: %s", stored_path, exc)

    def create_document(
        self,
        db: Session,
        *,
        filename: str,
        data: bytes,
        category: str | None,
        title: str | None,
        uploaded_by: str,
        notes: str | None = None,
        run_index_sync: bool = False,
    ) -> Document:
        safe_name, content_type, sha256 = validate_file_content(
            filename, data, self.settings.max_upload_size_bytes
        )
        doc_id = str(uuid.uuid4())
        rel_path = self._write_file_atomic(doc_id, 1, safe_name, data)
        now = utcnow()

        doc = Document(
            id=doc_id,
            filename=safe_name,
            title=_derive_title(safe_name, title),
            category=_normalize_category(category),
            stored_path=rel_path,
            content_type=content_type,
            file_size=len(data),
            checksum_sha256=sha256,
            version=1,
            sync_status=SyncStatus.QUEUED.value,
            uploaded_by=uploaded_by,
            created_at=now,
            updated_at=now,
        )
        db.add(doc)
        db.add(
            DocumentVersion(
                document_id=doc_id,
                version=1,
                filename=safe_name,
                stored_path=rel_path,
                file_size=len(data),
                checksum_sha256=sha256,
                uploaded_by=uploaded_by,
                notes=notes or "Initial upload",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(doc)

        if run_index_sync:
            self.index_document(db, doc.id)
            db.refresh(doc)
        return doc

    def replace_document(
        self,
        db: Session,
        *,
        document_id: str,
        filename: str,
        data: bytes,
        uploaded_by: str,
        category: str | None = None,
        title: str | None = None,
        notes: str | None = None,
        run_index_sync: bool = False,
    ) -> Document | None:
        doc = db.get(Document, document_id)
        if doc is None or doc.is_archived:
            return None

        safe_name, content_type, sha256 = validate_file_content(
            filename, data, self.settings.max_upload_size_bytes
        )
        next_version = doc.version + 1
        rel_path = self._write_file_atomic(doc.id, next_version, safe_name, data)
        now = utcnow()

        doc.filename = safe_name
        if title and title.strip():
            doc.title = title.strip()[:255]
        if category:
            doc.category = _normalize_category(category)
        doc.stored_path = rel_path
        doc.content_type = content_type
        doc.file_size = len(data)
        doc.checksum_sha256 = sha256
        doc.version = next_version
        doc.sync_status = SyncStatus.QUEUED.value
        doc.sync_error = None
        doc.uploaded_by = uploaded_by
        doc.updated_at = now

        db.add(
            DocumentVersion(
                document_id=doc.id,
                version=next_version,
                filename=safe_name,
                stored_path=rel_path,
                file_size=len(data),
                checksum_sha256=sha256,
                uploaded_by=uploaded_by,
                notes=notes or f"Replaced with version {next_version}",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(doc)
        self.thumbnail_service.cleanup_document_thumbnails(doc.id)

        if run_index_sync:
            self.index_document(db, doc.id)
            db.refresh(doc)
        return doc

    def archive_document(self, db: Session, document_id: str, hard_delete: bool = False) -> bool:
        doc = db.get(Document, document_id)
        if doc is None:
            return False

        self.thumbnail_service.cleanup_document_thumbnails(doc.id)
        if hard_delete:
            paths = [doc.stored_path] + [v.stored_path for v in doc.versions]
            db.delete(doc)
            db.commit()
            for p in set(paths):
                self._remove_file_quietly(p)
        else:
            doc.is_archived = True
            doc.updated_at = utcnow()
            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
            doc.chunk_count = 0
            db.commit()

        self.refresh_kb_meta(db)
        self.vector_store.reload(db)
        return True

    def list_documents(
        self,
        db: Session,
        *,
        category: str | None = None,
        search: str | None = None,
        include_archived: bool = False,
        sort: str = "newest",
    ) -> list[Document]:
        stmt = select(Document)
        if not include_archived:
            stmt = stmt.where(Document.is_archived.is_(False))
        if category and category.lower() != "all":
            stmt = stmt.where(Document.category == _normalize_category(category))
        if search and search.strip():
            needle = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                func.lower(Document.filename).like(needle) | func.lower(Document.title).like(needle)
            )
        if sort == "oldest":
            stmt = stmt.order_by(Document.updated_at.asc())
        else:
            stmt = stmt.order_by(Document.updated_at.desc())
        return list(db.execute(stmt).scalars().all())

    def get_document(self, db: Session, document_id: str) -> Document | None:
        return db.get(Document, document_id)

    def get_document_file_path(self, doc: Document) -> Path:
        return resolve_safe_storage_path(self.settings.storage_dir, doc.stored_path)

    def index_document(self, db: Session, document_id: str) -> bool:
        """Extract text, chunk with section/page citations, embed, and update search index."""
        doc = db.get(Document, document_id)
        if doc is None or doc.is_archived:
            return False

        doc.sync_status = SyncStatus.SYNCING.value
        doc.sync_error = None
        doc.updated_at = utcnow()
        db.commit()

        try:
            file_path = self.get_document_file_path(doc)
            pages = extract_document_pages(file_path)
            chunks = chunk_pages(pages, title=doc.title)
            if not chunks:
                raise ValueError("Document produced zero searchable text chunks.")

            texts_for_embedding = [f"{doc.title} {c.section_label or ''} {c.content}" for c in chunks]
            vectors = self.embedder.embed_texts(texts_for_embedding, is_query=False)
            if len(vectors) != len(chunks):
                raise RuntimeError("Embedding provider returned an unexpected vector count.")

            now = utcnow()
            # Replace chunks atomically inside a single transaction
            db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
            for chunk, vec in zip(chunks, vectors, strict=True):
                db.add(
                    DocumentChunk(
                        document_id=doc.id,
                        chunk_index=chunk.chunk_index,
                        page_number=chunk.page_number,
                        section_label=chunk.section_label,
                        content=chunk.content,
                        normalized_content=chunk.normalized_content,
                        token_count=chunk.token_count,
                        embedding_model=self.embedder.model_name,
                        embedding_blob=serialize_vector(vec),
                        created_at=now,
                    )
                )

            doc.page_count = len(pages)
            doc.chunk_count = len(chunks)
            doc.embedding_model = self.embedder.model_name
            doc.sync_status = SyncStatus.INDEXED.value
            doc.sync_error = None
            doc.last_synced_at = now
            doc.updated_at = now
            db.commit()

            self.refresh_kb_meta(db, last_sync_at=now)
            self.vector_store.reload(db)
            logger.info("Indexed document '%s' (%d pages, %d chunks).", doc.filename, doc.page_count, doc.chunk_count)
            return True
        except Exception as exc:
            db.rollback()
            doc = db.get(Document, document_id)
            if doc is not None:
                doc.sync_status = SyncStatus.FAILED.value
                doc.sync_error = str(exc)[:500]
                doc.updated_at = utcnow()
                db.commit()
            self.refresh_kb_meta(db)
            logger.warning("Failed to index document id=%s: %s", document_id, exc)
            return False

    def index_document_background(self, session_factory: sessionmaker[Session], document_id: str) -> None:
        db = session_factory()
        try:
            self.index_document(db, document_id)
        finally:
            db.close()

    def reindex_all_background(self, session_factory: sessionmaker[Session], document_ids: list[str]) -> None:
        db = session_factory()
        try:
            for doc_id in document_ids:
                self.index_document(db, doc_id)
        finally:
            db.close()

    def refresh_kb_meta(self, db: Session, last_sync_at=None) -> KnowledgeBaseMeta:
        indexed_docs = db.execute(
            select(func.count(Document.id)).where(
                Document.is_archived.is_(False),
                Document.sync_status == SyncStatus.INDEXED.value,
            )
        ).scalar_one()
        total_chunks = db.execute(
            select(func.count(DocumentChunk.id))
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.is_archived.is_(False), Document.sync_status == SyncStatus.INDEXED.value)
        ).scalar_one()

        meta = db.get(KnowledgeBaseMeta, 1)
        now = utcnow()
        if meta is None:
            meta = KnowledgeBaseMeta(
                id=1,
                last_embedding_sync_at=last_sync_at or (now if indexed_docs > 0 else None),
                embedding_provider=self.embedder.provider_name,
                embedding_model=self.embedder.model_name,
                total_indexed_documents=indexed_docs,
                total_chunks=total_chunks,
                updated_at=now,
            )
            db.add(meta)
        else:
            meta.embedding_provider = self.embedder.provider_name
            meta.embedding_model = self.embedder.model_name
            meta.total_indexed_documents = indexed_docs
            meta.total_chunks = total_chunks
            if last_sync_at is not None:
                meta.last_embedding_sync_at = last_sync_at
            meta.updated_at = now
        db.commit()
        db.refresh(meta)
        return meta

    def get_kb_health(self, db: Session) -> dict:
        rows = db.execute(
            select(Document.sync_status, func.count(Document.id))
            .where(Document.is_archived.is_(False))
            .group_by(Document.sync_status)
        ).all()
        counts = {status: count for status, count in rows}
        indexed = counts.get(SyncStatus.INDEXED.value, 0)
        syncing = counts.get(SyncStatus.SYNCING.value, 0) + counts.get(SyncStatus.QUEUED.value, 0)
        failed = counts.get(SyncStatus.FAILED.value, 0)
        total = indexed + syncing + failed

        total_chunks = db.execute(
            select(func.count(DocumentChunk.id))
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.is_archived.is_(False), Document.sync_status == SyncStatus.INDEXED.value)
        ).scalar_one()

        meta = db.get(KnowledgeBaseMeta, 1)
        if syncing > 0:
            kb_status = "syncing"
        elif failed > 0 and indexed == 0:
            kb_status = "degraded"
        elif indexed == 0:
            kb_status = "empty"
        else:
            kb_status = "live"

        return {
            "status": kb_status,
            "indexed_documents": indexed,
            "syncing_documents": syncing,
            "failed_documents": failed,
            "total_documents": total,
            "total_chunks": total_chunks,
            "embedding_provider": self.embedder.provider_name,
            "embedding_model": self.embedder.model_name,
            "last_embedding_sync_at": meta.last_embedding_sync_at if meta else None,
        }
