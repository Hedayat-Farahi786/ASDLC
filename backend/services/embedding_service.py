"""Embeddings for semantic duplicate detection (LangChain).

Uses OpenAI ``text-embedding-3-small`` when an OpenAI key is present, Ollama
``nomic-embed-text`` when the active provider is Ollama, and otherwise a
deterministic local hashing-bag-of-words embedding so duplicate detection always
returns meaningful cosine similarities even with no external embedding service.
"""
from __future__ import annotations

import hashlib
import math
import os
import re

from config import settings
from utils.logger import get_logger

log = get_logger("embedding_service")

_DIM = 256


class EmbeddingService:
    def __init__(self):
        self._embedder = self._build()

    def _build(self):
        try:
            if settings.LLM_PROVIDER == "ollama":
                from langchain_community.embeddings import OllamaEmbeddings  # type: ignore

                return OllamaEmbeddings(
                    model="nomic-embed-text", base_url=settings.OLLAMA_BASE_URL
                )
            if os.getenv("OPENAI_API_KEY"):
                from langchain_openai import OpenAIEmbeddings  # type: ignore

                return OpenAIEmbeddings(model="text-embedding-3-small")
        except Exception as exc:  # pragma: no cover
            log.warning("External embeddings unavailable (%s) — using local hashing.", exc)
        return None

    def embed(self, text: str) -> list[float]:
        if self._embedder is not None:
            try:
                return self._embedder.embed_query(text)
            except Exception as exc:
                log.warning("embed_query failed (%s) — local fallback.", exc)
        return self._local_embed(text)

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if self._embedder is not None:
            try:
                return self._embedder.embed_documents(texts)
            except Exception:
                pass
        return [self._local_embed(t) for t in texts]

    def _local_embed(self, text: str) -> list[float]:
        vec = [0.0] * _DIM
        for tok in re.findall(r"[a-z0-9]+", (text or "").lower()):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            vec[h % _DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    @staticmethod
    def cosine(a: list[float], b: list[float]) -> float:
        if not a or not b:
            return 0.0
        n = min(len(a), len(b))
        dot = sum(a[i] * b[i] for i in range(n))
        na = math.sqrt(sum(x * x for x in a[:n])) or 1.0
        nb = math.sqrt(sum(x * x for x in b[:n])) or 1.0
        return max(0.0, min(1.0, dot / (na * nb)))


_emb_singleton: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _emb_singleton
    if _emb_singleton is None:
        _emb_singleton = EmbeddingService()
    return _emb_singleton
