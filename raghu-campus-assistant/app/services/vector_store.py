from __future__ import annotations

import math
import threading
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk, SyncStatus
from app.services.embeddings import EmbeddingProvider, deserialize_vector
from app.services.multilingual import (
    detect_query_only_unknown_tokens,
    extract_topic_tokens,
    normalize_and_expand,
    tokenize,
)


@dataclass(frozen=True)
class IndexedEntry:
    chunk_id: str
    document_id: str
    filename: str
    title: str
    category: str
    page_number: int | None
    section_label: str | None
    content: str
    tokens: list[str]
    token_counts: Counter[str]
    token_set: frozenset[str]
    doc_len: int
    embedding: np.ndarray


@dataclass(frozen=True)
class SearchHit:
    entry: IndexedEntry
    score: float
    cosine_score: float
    bm25_score: float
    topic_coverage: float


class HybridVectorStore:
    """Thread-safe in-memory index backed by SQLAlchemy DocumentChunk rows.

    Combines dense vector cosine similarity with BM25 lexical scoring and
    query-topic coverage checks so grounded queries rank accurately while
    unrelated queries are safely rejected instead of hallucinating.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: list[IndexedEntry] = []
        self._matrix: np.ndarray | None = None
        self._doc_freq: Counter[str] = Counter()
        self._avg_doc_len: float = 1.0
        self._loaded = False
        self._generation = 0

    @property
    def generation(self) -> int:
        with self._lock:
            return self._generation

    def invalidate(self) -> None:
        with self._lock:
            self._loaded = False
            self._generation += 1

    def reload(self, db: Session) -> int:
        stmt = (
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(Document.is_archived.is_(False), Document.sync_status == SyncStatus.INDEXED.value)
            .order_by(Document.updated_at.desc(), DocumentChunk.chunk_index.asc())
        )
        rows = db.execute(stmt).all()

        entries: list[IndexedEntry] = []
        doc_freq: Counter[str] = Counter()
        vectors: list[np.ndarray] = []

        for chunk, doc in rows:
            vec = deserialize_vector(chunk.embedding_blob)
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm
            toks = tokenize(chunk.normalized_content or normalize_and_expand(chunk.content))
            counts = Counter(toks)
            tset = frozenset(counts.keys())
            for tok in tset:
                doc_freq[tok] += 1
            entries.append(
                IndexedEntry(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    filename=doc.filename,
                    title=doc.title,
                    category=doc.category,
                    page_number=chunk.page_number,
                    section_label=chunk.section_label,
                    content=chunk.content,
                    tokens=toks,
                    token_counts=counts,
                    token_set=tset,
                    doc_len=max(1, len(toks)),
                    embedding=vec,
                )
            )
            vectors.append(vec)

        matrix: np.ndarray | None = None
        if vectors:
            # Handle mixed embedding dimensions gracefully (e.g., after provider switch before reindex-all)
            target_dim = vectors[0].shape[0]
            compatible = [v for v in vectors if v.shape[0] == target_dim]
            if len(compatible) == len(vectors):
                matrix = np.vstack(vectors).astype(np.float32)

        avg_len = (sum(e.doc_len for e in entries) / len(entries)) if entries else 1.0

        with self._lock:
            self._entries = entries
            self._matrix = matrix
            self._doc_freq = doc_freq
            self._avg_doc_len = avg_len
            self._loaded = True
            self._generation += 1
            return len(entries)

    def ensure_loaded(self, db: Session) -> None:
        with self._lock:
            if self._loaded:
                return
        self.reload(db)

    def search(
        self,
        db: Session,
        query: str,
        embedder: EmbeddingProvider,
        top_k: int = 4,
    ) -> list[SearchHit]:
        self.ensure_loaded(db)

        with self._lock:
            entries = list(self._entries)
            matrix = self._matrix
            doc_freq = self._doc_freq.copy()
            avg_doc_len = self._avg_doc_len

        if not entries:
            return []

        expanded_query = normalize_and_expand(query)
        q_tokens = tokenize(expanded_query)
        _, specific_tokens = extract_topic_tokens(query)
        anchor_tokens = detect_query_only_unknown_tokens(query)

        if not q_tokens:
            return []

        # 1. Dense cosine similarity
        query_vec = embedder.embed_texts([query], is_query=True)[0]
        if matrix is not None and matrix.shape[1] == query_vec.shape[0]:
            cosine_scores = np.clip(matrix @ query_vec, 0.0, 1.0)
        else:
            cosine_scores = np.zeros(len(entries), dtype=np.float32)
            for i, e in enumerate(entries):
                if e.embedding.shape == query_vec.shape:
                    cosine_scores[i] = max(0.0, float(np.dot(e.embedding, query_vec)))

        # 2. BM25 lexical score (normalized to 0..1)
        n_docs = len(entries)
        k1, b = 1.5, 0.75
        bm25_raw = np.zeros(n_docs, dtype=np.float32)
        unique_q = set(q_tokens)

        for i, e in enumerate(entries):
            score = 0.0
            for tok in unique_q:
                tf = e.token_counts.get(tok, 0)
                if tf == 0:
                    continue
                df = doc_freq.get(tok, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (e.doc_len / avg_doc_len))
                score += idf * ((tf * (k1 + 1.0)) / denom)
            bm25_raw[i] = score

        max_bm25 = float(bm25_raw.max()) if n_docs > 0 else 0.0
        # Soft scaling so a single incidental word match never produces a 1.0 normalized BM25 score
        bm25_norm = bm25_raw / max(max_bm25, 3.0) if max_bm25 > 0 else bm25_raw

        # 3. Specific topic coverage guard: prevents matching "Bus pass renewal cost entha?"
        # to Fee Schedule just because both share "cost/fee/entha".
        hits: list[SearchHit] = []
        check_tokens = anchor_tokens or specific_tokens
        for i, e in enumerate(entries):
            matched_specific = 0
            for tok in check_tokens:
                if tok in e.token_set or any(
                    len(tok) >= 4 and (et.startswith(tok[:4]) and abs(len(et) - len(tok)) <= 3)
                    for et in e.token_set
                ):
                    matched_specific += 1
            coverage = (matched_specific / len(check_tokens)) if check_tokens else 0.0

            # Also reward exact hits on non-generic domain keywords
            cos_s = float(cosine_scores[i])
            bm_s = float(bm25_norm[i])
            # In Gemini semantic mode cosine carries higher weight; in local mode lexical + coverage keeps precision sharp
            if embedder.provider_name == "gemini":
                combined = 0.62 * cos_s + 0.23 * bm_s + 0.15 * coverage
            else:
                combined = 0.42 * cos_s + 0.30 * bm_s + 0.28 * coverage

            hits.append(
                SearchHit(
                    entry=e,
                    score=round(combined, 4),
                    cosine_score=round(cos_s, 4),
                    bm25_score=round(bm_s, 4),
                    topic_coverage=round(coverage, 4),
                )
            )

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
