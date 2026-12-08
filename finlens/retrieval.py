"""Hybrid retrieval: BM25 keywords + semantic embeddings, merged with reciprocal rank fusion.

Keywords catch exact line items ("Total net sales", "Diluted"); embeddings catch
meaning ("why did profit fall" → "decrease in operating income"). If embeddings
are unavailable (quota, no key) the retriever quietly falls back to BM25 only.
"""
from __future__ import annotations

import re
from typing import Callable

import numpy as np
from rank_bm25 import BM25Plus

from .documents import Chunk

Embedder = Callable[[list[str], str], np.ndarray]
TOKEN_RE = re.compile(r"[a-z0-9]+")
RRF_K = 60


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


class Retriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder | None = None,
                 vectors: np.ndarray | None = None):
        self.chunks = chunks
        # BM25+ keeps term weights positive even for words that appear on most pages
        self.bm25 = BM25Plus([tokenize(c.text) or ["_"] for c in chunks])
        self.embedder = embedder
        self.vectors = vectors
        self.mode = "hybrid" if vectors is not None else "bm25"
        self.note = ""       # why retrieval is keyword-only, shown in the UI
        if self.vectors is None and embedder is not None and chunks:
            try:
                self.vectors = embedder([c.text for c in chunks], "RETRIEVAL_DOCUMENT")
                self.mode = "hybrid"
            except Exception as e:
                self.vectors, self.mode = None, "bm25"
                if getattr(e, "code", None) != 429:
                    self.note = f"embeddings failed ({type(e).__name__})"
                elif "per day" in str(e).lower():
                    self.note = "daily embedding quota reached"
                else:
                    self.note = "embedding quota reached"

    def _bm25_ranks(self, query: str, k: int) -> list[int]:
        scores = self.bm25.get_scores(tokenize(query))
        order = np.argsort(-scores, kind="stable")[:k]
        return [int(i) for i in order]

    def _vector_ranks(self, query: str, k: int) -> list[int]:
        if self.vectors is None or self.embedder is None:
            return []
        try:
            q = self.embedder([query], "RETRIEVAL_QUERY")[0]
        except Exception:
            return []
        sims = self.vectors @ q
        return [int(i) for i in np.argsort(-sims)[:k]]

    def search(self, query: str, k: int = 6) -> list[tuple[Chunk, float]]:
        pool = max(k * 4, 20)
        fused: dict[int, float] = {}
        for ranks in (self._bm25_ranks(query, pool), self._vector_ranks(query, pool)):
            for rank, idx in enumerate(ranks):
                fused[idx] = fused.get(idx, 0.0) + 1.0 / (RRF_K + rank + 1)
        best = sorted(fused.items(), key=lambda x: -x[1])[:k]
        return [(self.chunks[i], s) for i, s in best]

    def search_pages(self, queries: list[str], k_pages: int = 4, per_query: int = 6) -> list[int]:
        """Best pages across several queries (page score = sum of its chunks' fused scores)."""
        page_scores: dict[int, float] = {}
        for q in queries:
            for chunk, score in self.search(q, per_query):
                page_scores[chunk.page] = page_scores.get(chunk.page, 0.0) + score
        return [p for p, _ in sorted(page_scores.items(), key=lambda x: -x[1])[:k_pages]]
