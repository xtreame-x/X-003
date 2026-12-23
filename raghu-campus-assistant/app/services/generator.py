from __future__ import annotations

import json
import logging
import re
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.services.multilingual import normalize_and_expand, tokenize
from app.services.vector_store import SearchHit

logger = logging.getLogger(__name__)

STRICT_FALLBACK_HEADLINE = "Please contact the office."
# Protect common Indian & academic abbreviations (Rs., No., Sec., Dr., Mr., Mrs., Prof., St.)
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bRs\.)(?<!\bNo\.)(?<!\bSec\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bProf\.)(?<!\bSt\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<=[.!?])\s+"
)


def _strip_heading_prefix(text: str) -> str:
    if " — " in text[:120]:
        head, rest = text.split(" — ", 1)
        if re.match(r"^(?:Section|Sec\.?|Clause|Rule)\s+\d+", head.strip(), re.IGNORECASE):
            return rest.strip()
    return re.sub(r"^(?:Section|Sec\.?|Clause|Rule)\s+\d+\s*[:\-–—]\s*[^.!?\n]{1,65}[.\n]\s*", "", text).strip()


@dataclass(frozen=True)
class WorkflowDecision:
    action: str  # "reply" | "search_circulars"
    reply: str = ""
    search_query: str = ""


class AnswerGenerator(ABC):
    provider_name: str

    def decide_action(self, query: str, language: str) -> WorkflowDecision | None:
        """Optional AI triage step: decide whether to reply directly or search official circulars."""
        return None

    @abstractmethod
    def generate_answer(self, query: str, hits: list[SearchHit], language: str) -> str:
        """Synthesize a strictly grounded answer using ONLY the provided circular excerpts."""


class LocalExtractiveGenerator(AnswerGenerator):
    """Strict zero-hallucination extractive responder (default offline mode / fallback)."""

    provider_name = "local-extractive"

    def generate_answer(self, query: str, hits: list[SearchHit], language: str) -> str:
        if not hits:
            return STRICT_FALLBACK_HEADLINE

        q_tokens = set(tokenize(normalize_and_expand(query)))
        top_chunk = hits[0].entry.content
        cleaned = _strip_heading_prefix(top_chunk)
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]

        if not sentences:
            return top_chunk[:360].strip()

        scored: list[tuple[int, float, str]] = []
        for idx, sent in enumerate(sentences):
            s_toks = set(tokenize(normalize_and_expand(sent)))
            overlap = len(q_tokens & s_toks)
            scored.append((idx, overlap + (0.05 if idx == 0 else 0.0), sent))

        ranked = sorted(scored, key=lambda x: x[1], reverse=True)
        selected = sorted(ranked[:2], key=lambda x: x[0])
        answer = " ".join(item[2] for item in selected).strip()
        return answer or cleaned[:360].strip()


class GeminiGroundedGenerator(AnswerGenerator):
    """Fast, timeout-bounded Gemini workflow over the Interactions REST API.

    Uses direct httpx with a strict timeout and circuit breaker (never hangs on
    SDK retry loops when Google returns a temporary 503). Sends `store=False`
    so zero student queries are retained server-side.
    """

    provider_name = "gemini"
    _ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 8.0,
        cooldown_seconds: float = 45.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._cooldown = cooldown_seconds
        self._unavailable_until = 0.0
        self._lock = threading.Lock()
        self._fallback = LocalExtractiveGenerator()

    def _is_circuit_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._unavailable_until

    def _trip_circuit(self, reason: str) -> None:
        with self._lock:
            self._unavailable_until = time.monotonic() + self._cooldown
        logger.warning("Gemini temporarily paused for %.0fs (%s); using fast local fallback.", self._cooldown, reason)

    def _call_interactions(self, system_instruction: str, prompt: str, max_tokens: int = 260) -> str | None:
        if self._is_circuit_open():
            return None

        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
            "Api-Revision": "2026-05-20",
        }
        payload = {
            "model": self._model,
            "system_instruction": system_instruction,
            "input": prompt,
            "store": False,
            "generation_config": {"max_output_tokens": max_tokens},
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(self._ENDPOINT, headers=headers, json=payload)
            if resp.status_code != 200:
                self._trip_circuit(f"HTTP {resp.status_code}")
                return None
            data = resp.json()
            # Extract trailing model output text cleanly from Interactions response
            out_text = data.get("output_text")
            if isinstance(out_text, str) and out_text.strip():
                return out_text.strip()
            steps = data.get("steps") or []
            parts: list[str] = []
            for step in reversed(steps):
                if step.get("type") == "model_output":
                    for c in step.get("content") or []:
                        if c.get("type") == "text" and c.get("text"):
                            parts.append(c["text"])
                    if parts:
                        break
            text = " ".join(parts).strip()
            return text or None
        except Exception as exc:
            self._trip_circuit(type(exc).__name__)
            return None

    def decide_action(self, query: str, language: str) -> WorkflowDecision | None:
        """Step 1 of the AI workflow: decide if official circulars must be checked."""
        system_instruction = (
            "You are the router for Raghu Institute of Science and Technology's campus helpdesk. "
            "Respond with ONLY raw JSON (no markdown fences). "
            "If the user is greeting (hi/hlo/hello/hey/namaskaram), saying thanks/bye, or asking what you can help with, return: "
            '{"action":"reply","reply":"<warm 1-2 sentence reply mentioning fees, exam timetables, Bonafide/TC, hostel rules, library, placements>"} '
            "If the user asks ANY factual question about college fees, exams, timetable, certificates, hostel, mess, library, ID card, revaluation, placements, calendar, bus, scholarships, or campus rules (in English, Telugu, or Tenglish), return: "
            '{"action":"search_circulars","search_query":"<clean concise English search terms capturing their exact topic>"}'
        )
        raw = self._call_interactions(
            system_instruction=system_instruction,
            prompt=f"Student message (language hint: {language}): {query}",
            max_tokens=120,
        )
        if not raw:
            return None
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            obj = json.loads(cleaned)
            action = obj.get("action")
            if action == "reply" and obj.get("reply"):
                return WorkflowDecision(action="reply", reply=str(obj["reply"]).strip())
            if action == "search_circulars":
                return WorkflowDecision(action="search_circulars", search_query=str(obj.get("search_query") or query).strip())
        except (ValueError, TypeError):
            logger.debug("Router returned non-JSON; falling through to circular search.")
        return None

    def generate_answer(self, query: str, hits: list[SearchHit], language: str) -> str:
        if not hits:
            return STRICT_FALLBACK_HEADLINE

        context_blocks = []
        for idx, h in enumerate(hits[:3], start=1):
            label = h.entry.filename
            if h.entry.section_label:
                label += f" · {h.entry.section_label}"
            elif h.entry.page_number:
                label += f" · Page {h.entry.page_number}"
            context_blocks.append(f"[Source {idx}: {label}]\n{h.entry.content}")

        system_instruction = (
            "You are the Raghu Institute of Science and Technology official campus helpdesk bot. "
            "Answer student questions strictly using ONLY the official circular excerpts provided. "
            "Never invent dates, fees, rules, or policies. "
            "Never ask for Aadhaar numbers, roll numbers, passwords, or any personal information. "
            f"If the answer is not explicitly supported by the provided excerpts, reply ONLY with: '{STRICT_FALLBACK_HEADLINE}' "
            "Keep replies concise (1-3 clear sentences). Match the user's language (clear English for English/Tenglish, Telugu for Telugu script)."
        )
        prompt = (
            "Official Circular Excerpts:\n"
            + "\n\n".join(context_blocks)
            + f"\n\nStudent Question (language hint: {language}):\n{query}"
        )

        text = self._call_interactions(system_instruction=system_instruction, prompt=prompt, max_tokens=260)
        if not text:
            return self._fallback.generate_answer(query, hits, language)
        return text


def build_answer_generator(settings: Settings) -> AnswerGenerator:
    if settings.generator_provider == "gemini":
        if not settings.gemini_api_key:
            logger.warning("GENERATOR_PROVIDER=gemini but GEMINI_API_KEY is empty; using local extractive generator.")
            return LocalExtractiveGenerator()
        return GeminiGroundedGenerator(api_key=settings.gemini_api_key, model=settings.gemini_model)
    return LocalExtractiveGenerator()
