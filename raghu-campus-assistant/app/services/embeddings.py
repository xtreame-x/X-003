from __future__ import annotations

import hashlib
import logging
from abc import ABC, abstractmethod

import numpy as np

from app.config import Settings
from app.services.multilingual import normalize_and_expand, tokenize

logger = logging.getLogger(__name__)


def _signed_hash_index(token: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8", errors="ignore"), digest_size=8).digest()
    val = int.from_bytes(digest[:4], "little")
    idx = val % dim
    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
    return idx, sign


def serialize_vector(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def deserialize_vector(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


class EmbeddingProvider(ABC):
    provider_name: str
    model_name: str

    @abstractmethod
    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[np.ndarray]:
        """Return L2-normalized float32 embeddings for each input text."""


class LocalHybridEmbedder(EmbeddingProvider):
    """Offline, zero-API-key deterministic multilingual embedding provider.

    Combines signed feature hashing over normalized English + Telugu/Tenglish
    concept tokens, word bigrams, and character n-grams (3-5) into a compact
    L2-normalized dense float32 vector suitable for fast numpy cosine search.
    """

    provider_name = "local"

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim
        self.model_name = f"local-hybrid-multilingual-{dim}"

    def _embed_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        normalized = normalize_and_expand(text)
        tokens = tokenize(normalized)
        if not tokens:
            return vec

        # Unigrams carry strongest semantic weight
        for tok in tokens:
            idx, sign = _signed_hash_index(f"u:{tok}", self.dim)
            vec[idx] += sign * 2.0

            # Character n-grams improve morphological & spelling-variant matching (Tenglish!)
            if len(tok) >= 4:
                padded = f"<{tok}>"
                for n in (3, 4):
                    for i in range(0, len(padded) - n + 1):
                        idx_c, sign_c = _signed_hash_index(f"c{n}:{padded[i:i+n]}", self.dim)
                        vec[idx_c] += sign_c * 0.35

        # Word bigrams capture phrases like "late fine", "gate closes", "exam timetable"
        for i in range(len(tokens) - 1):
            idx_b, sign_b = _signed_hash_index(f"b:{tokens[i]}_{tokens[i+1]}", self.dim)
            vec[idx_b] += sign_b * 1.15

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[np.ndarray]:
        return [self._embed_one(t) for t in texts]


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Optional Gemini Embedding 2 provider using google-genai SDK."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-embedding-2", dimensions: int = 768) -> None:
        self._api_key = api_key
        self.model_name = model
        self.dimensions = dimensions
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> list[np.ndarray]:
        if not texts:
            return []
        client = self._get_client()
        vectors: list[np.ndarray] = []
        # Embed one text per request because gemini-embedding-2 treats a list of
        # parts as a single combined multimodal content item rather than a batch.
        for item in texts:
            response = client.models.embed_content(
                model=self.model_name,
                contents=item,
                config={"output_dimensionality": self.dimensions},
            )
            arr = np.asarray(response.embeddings[0].values, dtype=np.float32)
            norm = float(np.linalg.norm(arr))
            if norm > 0:
                arr /= norm
            vectors.append(arr)
        return vectors


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "gemini":
        if not settings.gemini_api_key:
            logger.warning(
                "EMBEDDING_PROVIDER=gemini but GEMINI_API_KEY is empty; falling back to local embeddings."
            )
            return LocalHybridEmbedder(dim=settings.local_embedding_dim)
        try:
            import google.genai  # noqa: F401
        except ImportError:
            logger.warning("google-genai is not installed; falling back to local embeddings.")
            return LocalHybridEmbedder(dim=settings.local_embedding_dim)
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
            dimensions=settings.gemini_embedding_dimensions,
        )
    return LocalHybridEmbedder(dim=settings.local_embedding_dim)
