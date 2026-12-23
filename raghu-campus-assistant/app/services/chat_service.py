from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from collections import OrderedDict

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.privacy import check_query_privacy
from app.db.session import get_session_factory
from app.schemas.chat import ChatResponse, Citation
from app.services.embeddings import EmbeddingProvider
from app.services.generator import STRICT_FALLBACK_HEADLINE, AnswerGenerator
from app.services.metrics_buffer import BufferedMetricsAggregator
from app.services.multilingual import detect_language
from app.services.vector_store import HybridVectorStore, SearchHit

logger = logging.getLogger(__name__)

_GREETING_RE = re.compile(
    r"^\s*(?:hi+|hlo+|hello+|hey+|helo+|hola|namaste|namaskaram|good\s+(?:morning|afternoon|evening)|"
    r"sup|yo|help|who\s+are\s+you|what\s+can\s+you\s+do|ok+|okay|thanks?|thank\s+you|thx|tq|bye+)\s*[!?.]*\s*$",
    re.IGNORECASE,
)

_GREETING_REPLY = (
    "Namaskaram! I can help you check official Raghu circulars — tuition fees, exam timetables, "
    "Bonafide/TC certificates, hostel rules, library timings, and placement notices. "
    "Ask your question in English, Telugu, or Tenglish!"
)


def _format_citation_label(hit: SearchHit) -> str:
    e = hit.entry
    if e.section_label:
        return f"{e.filename} · {e.section_label}"
    if e.page_number:
        return f"{e.filename} · Page {e.page_number}"
    return e.filename


class ChatService:
    """Zero-PII bilingual AI-router RAG orchestrator with burst-safe caching."""

    def __init__(
        self,
        settings: Settings,
        embedder: EmbeddingProvider,
        vector_store: HybridVectorStore,
        generator: AnswerGenerator,
        metrics_buffer: BufferedMetricsAggregator | None = None,
    ) -> None:
        self.settings = settings
        self.embedder = embedder
        self.vector_store = vector_store
        self.generator = generator
        self.metrics_buffer = metrics_buffer or BufferedMetricsAggregator()
        self._cache_lock = threading.Lock()
        self._cache: OrderedDict[str, tuple[float, ChatResponse]] = OrderedDict()
        self._cache_generation = -1

    def _cache_key(self, message: str, effective_lang: str, generation: int) -> str:
        norm = " ".join(message.lower().split())
        return hashlib.blake2b(f"{generation}:{effective_lang}:{norm}".encode("utf-8"), digest_size=16).hexdigest()

    def _cache_get(self, key: str, generation: int) -> ChatResponse | None:
        if self.settings.chat_cache_size <= 0:
            return None
        now = time.monotonic()
        with self._cache_lock:
            if self._cache_generation != generation:
                self._cache.clear()
                self._cache_generation = generation
                return None
            item = self._cache.get(key)
            if item is None:
                return None
            expires_at, response = item
            if now >= expires_at:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return response.model_copy(deep=True)

    def _cache_set(self, key: str, generation: int, response: ChatResponse) -> None:
        if self.settings.chat_cache_size <= 0:
            return
        expires_at = time.monotonic() + self.settings.chat_cache_ttl_seconds
        with self._cache_lock:
            if self._cache_generation != generation:
                self._cache.clear()
                self._cache_generation = generation
            self._cache[key] = (expires_at, response.model_copy(deep=True))
            self._cache.move_to_end(key)
            while len(self._cache) > self.settings.chat_cache_size:
                self._cache.popitem(last=False)

    def _record_metric(self, *, grounded: bool = False, fallback: bool = False, pii_blocked: bool = False) -> None:
        try:
            factory = get_session_factory()
        except RuntimeError:
            factory = None
        self.metrics_buffer.record(
            grounded=grounded,
            fallback=fallback,
            pii_blocked=pii_blocked,
            session_factory=factory,
        )

    def answer_question(self, db: Session, message: str, language_hint: str = "auto") -> ChatResponse:
        detected_lang = detect_language(message)
        effective_lang = language_hint if language_hint in ("te", "en") else detected_lang

        # 1. Zero-PII & personal-record gate — ALWAYS runs before AI/cache/search
        privacy = check_query_privacy(message)
        if privacy.blocked:
            self._record_metric(fallback=True, pii_blocked=True)
            if privacy.is_scholarship_intent:
                detail = (
                    f"I cannot access personal records or accept Aadhaar numbers. "
                    f"Please visit the {self.settings.scholarship_desk}."
                )
                desk = self.settings.scholarship_desk
            else:
                detail = (
                    f"I cannot access personal records, passwords, roll numbers, or Aadhaar details. "
                    f"Please visit the office ({self.settings.office_hours})."
                )
                desk = self.settings.office_hours
            logger.info("Blocked query by zero-PII guard (category=%s).", privacy.reason)
            return ChatResponse(
                answer=detail,
                fallback=True,
                fallback_headline=STRICT_FALLBACK_HEADLINE,
                detected_language=detected_lang,
                privacy_blocked=True,
                confidence=0.0,
                citations=[],
                provider="privacy-guard",
                office_desk=desk,
            )

        # 2. Instant greeting/small-talk check (never triggers false Hostel/Fee citations!)
        if _GREETING_RE.match(message):
            self._record_metric(grounded=True)
            return ChatResponse(
                answer=_GREETING_REPLY,
                fallback=False,
                fallback_headline=None,
                detected_language=detected_lang,
                privacy_blocked=False,
                confidence=1.0,
                citations=[],
                provider="router",
                office_desk=None,
            )

        # 3. Burst cache for repeated non-PII questions (auto-invalidated on doc changes)
        self.vector_store.ensure_loaded(db)
        generation = self.vector_store.generation
        cache_key = self._cache_key(message, effective_lang, generation)
        cached = self._cache_get(cache_key, generation)
        if cached is not None:
            self._record_metric(grounded=not cached.fallback, fallback=cached.fallback)
            return cached

        # 4. AI Workflow Router: send question to AI first; only search circulars if AI says it needs data
        search_query = message
        decision = self.generator.decide_action(message, effective_lang)
        if decision is not None:
            if decision.action == "reply" and decision.reply:
                self._record_metric(grounded=True)
                resp = ChatResponse(
                    answer=decision.reply,
                    fallback=False,
                    fallback_headline=None,
                    detected_language=detected_lang,
                    privacy_blocked=False,
                    confidence=1.0,
                    citations=[],
                    provider=self.generator.provider_name,
                    office_desk=None,
                )
                self._cache_set(cache_key, generation, resp)
                return resp
            if decision.action == "search_circulars" and decision.search_query:
                search_query = decision.search_query

        # 5. Official Circular Retrieval Tool (hybrid cosine + BM25 + topic coverage)
        hits = self.vector_store.search(
            db=db,
            query=search_query,
            embedder=self.embedder,
            top_k=self.settings.retrieval_top_k,
        )

        # 6. Strict grounding threshold & topic coverage gate
        if not hits or not self._passes_grounding_gate(hits[0]):
            self._record_metric(fallback=True)
            resp = ChatResponse(
                answer=(
                    f"{STRICT_FALLBACK_HEADLINE} This topic is not covered in the current official circulars "
                    f"({self.settings.office_hours})."
                ),
                fallback=True,
                fallback_headline=STRICT_FALLBACK_HEADLINE,
                detected_language=detected_lang,
                privacy_blocked=False,
                confidence=hits[0].score if hits else 0.0,
                citations=[],
                provider=self.generator.provider_name,
                office_desk=self.settings.office_hours,
            )
            self._cache_set(cache_key, generation, resp)
            return resp

        best = hits[0]
        selected_hits = [
            h for h in hits if h.score >= max(self.settings.min_similarity_score, best.score * 0.72)
        ][:3]

        # 7. Grounded synthesis strictly from retrieved circular chunks
        answer_text = self.generator.generate_answer(message, selected_hits, effective_lang)
        if answer_text.strip().lower() == STRICT_FALLBACK_HEADLINE.lower():
            self._record_metric(fallback=True)
            resp = ChatResponse(
                answer=(
                    f"{STRICT_FALLBACK_HEADLINE} This topic is not covered in the current official circulars "
                    f"({self.settings.office_hours})."
                ),
                fallback=True,
                fallback_headline=STRICT_FALLBACK_HEADLINE,
                detected_language=detected_lang,
                privacy_blocked=False,
                confidence=best.score,
                citations=[],
                provider=self.generator.provider_name,
                office_desk=self.settings.office_hours,
            )
            self._cache_set(cache_key, generation, resp)
            return resp

        citations: list[Citation] = []
        seen_keys: set[tuple[str, str | None, int | None]] = set()
        for h in selected_hits:
            key = (h.entry.document_id, h.entry.section_label, h.entry.page_number)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            citations.append(
                Citation(
                    document_id=h.entry.document_id,
                    filename=h.entry.filename,
                    title=h.entry.title,
                    category=h.entry.category,
                    page_number=h.entry.page_number,
                    section_label=h.entry.section_label,
                    label=_format_citation_label(h),
                    excerpt=h.entry.content[:280],
                    score=h.score,
                    download_url=f"/api/documents/{h.entry.document_id}/file?inline=true",
                )
            )

        self._record_metric(grounded=True)
        resp = ChatResponse(
            answer=answer_text,
            fallback=False,
            fallback_headline=None,
            detected_language=detected_lang,
            privacy_blocked=False,
            confidence=best.score,
            citations=citations,
            provider=self.generator.provider_name,
            office_desk=None,
        )
        self._cache_set(cache_key, generation, resp)
        return resp

    def _passes_grounding_gate(self, top_hit: SearchHit) -> bool:
        if top_hit.score < self.settings.min_similarity_score:
            return False
        if self.embedder.provider_name == "gemini":
            # Neural embeddings produce ~0.50-0.60 cosine even for greetings/unrelated words;
            # require real topic coverage OR very strong semantic similarity (>= 0.72).
            return top_hit.topic_coverage >= 0.40 or top_hit.cosine_score >= 0.72
        return top_hit.topic_coverage >= 0.45 or top_hit.cosine_score >= 0.52
