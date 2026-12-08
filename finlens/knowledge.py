"""Finance knowledge base: curated definitions and formulas the assistant grounds its explanations in."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Plus

from .retrieval import tokenize

KB_PATH = Path(__file__).resolve().parent / "data" / "finance_kb.json"


@lru_cache(maxsize=1)
def load_kb() -> list[dict]:
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _index() -> BM25Plus:
    docs = [tokenize(" ".join([e["term"], *e.get("aliases", []), e["term"], e["definition"]])) for e in load_kb()]
    return BM25Plus(docs)


def lookup(query: str, k: int = 3) -> list[dict]:
    kb = load_kb()
    q = query.lower().strip()
    exact = [e for e in kb if q == e["term"].lower() or q in [a.lower() for a in e.get("aliases", [])]]
    scores = _index().get_scores(tokenize(query))
    ranked = [kb[i] for i in sorted(range(len(kb)), key=lambda i: -scores[i])]
    out = exact + [e for e in ranked if e not in exact]
    return out[:k]


def as_text(entries: list[dict]) -> str:
    return "\n".join(f"{e['term']}: {e['definition']}" + (f" Formula: {e['formula']}" if e.get("formula") else "")
                     for e in entries)
