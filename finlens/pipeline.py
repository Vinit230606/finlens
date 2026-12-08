"""End-to-end analysis of one report, producing a JSON-serialisable result.

    retrieve → extract (3 LLM calls) → verify (code) → ratios (code)
    → summary (1 LLM call) + red flags (1 LLM call) → verify (code)
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from . import config
from .analysis import balance_sheet_identity, compute_ratios
from .documents import Document
from .extraction import extract_all, metric_to_dict
from .india_profile import company_type
from .insights import red_flags, summarize
from .retrieval import Retriever


def build_retriever(doc: Document, llm=None, vectors: np.ndarray | None = None,
                    max_embed_chunks: int | None = None) -> Retriever:
    """max_embed_chunks: skip embeddings (BM25 only) for documents with more chunks than this.
    The app passes config.EMBED_MAX_CHUNKS so visitors don't wait for embedding calls the free quota
    can't serve; offline jobs (precompute, eval) pass nothing and wait for the quota instead.
    It's a Gemini free-tier limit, so it doesn't apply to a local (private) model."""
    embedder, note = None, ""
    if llm is not None and config.USE_EMBEDDINGS and hasattr(llm, "embed"):
        embedder = llm.embed
        if (vectors is None and max_embed_chunks is not None and not getattr(llm, "private", False)
                and len(doc.chunks) > max_embed_chunks):
            embedder = None
            note = (f"{len(doc.chunks)} chunks is over the live embedding limit of {max_embed_chunks} "
                    f"(EMBED_MAX_CHUNKS)")
    r = Retriever(doc.chunks, embedder=embedder, vectors=vectors)
    r.note = r.note or note
    return r


def _pick_currency(metas) -> str:
    for m in metas:
        if m.currency:
            return m.currency
    return ""


def analyze(doc: Document, llm, retriever: Retriever | None = None, progress=None) -> dict:
    t0 = time.perf_counter()
    say = progress or (lambda msg: None)
    calls_before = getattr(llm, "calls", 0)

    say("Indexing the report (keyword + semantic search)")
    retriever = retriever or build_retriever(doc, llm)

    metas, metrics = extract_all(doc, retriever, llm, progress=say)
    currency = _pick_currency(metas)

    say("Verifying every figure against its page and computing ratios")
    ratios = compute_ratios(metrics)
    identity = balance_sheet_identity(metrics)

    say("Writing the analyst summary")
    summary = summarize(doc, retriever, llm, metrics, ratios, currency)

    say("Scanning for red flags")
    flags = red_flags(doc, retriever, llm)

    insights = [summary.headline, *summary.highlights, *summary.concerns]
    numbers_checked = sum(len(i.checks) for i in insights)
    numbers_ok = sum(sum(c.verified for c in i.checks) for i in insights)
    found = [m for m in metrics if m.found]
    report = {
        "figures_found": len(found),
        "figures_total": len(metrics),
        "figures_verified": sum(m.status == "verified" for m in found),
        "figures_relocated": sum(m.status == "relocated" for m in found),
        "figures_unverified": sum(m.status == "unverified" for m in found),
        "quotes_ok": sum(m.quote_ok for m in found),
        "narrative_numbers_checked": numbers_checked,
        "narrative_numbers_verified": numbers_ok,
        "flags_kept": len(flags.flags),
        "flags_removed": len(flags.removed),
        "ratios_computed": sum(r.status == "computed" for r in ratios),
        "ratios_skipped": sum(r.status == "skipped" for r in ratios),
        "identity": identity.status,
    }

    return {
        "version": config.PIPELINE_VERSION,
        "doc_id": doc.doc_id,
        "title": doc.title,
        "source": doc.source,
        "meta": doc.meta,
        "currency": currency,
        "company_type": company_type(doc),     # added key only; old bundles just lack it (no version bump)
        "statements": [asdict(m) for m in metas],
        "metrics": [metric_to_dict(m) for m in metrics],
        "ratios": [asdict(r) for r in ratios],
        "identity": asdict(identity),
        "summary": asdict(summary),
        "flags": asdict(flags),
        "verification": report,
        "run": {
            "retrieval_mode": retriever.mode,
            "retrieval_note": getattr(retriever, "note", ""),
            "embed_backend": "private" if getattr(llm, "private", False) else "cloud",
            "llm_calls": getattr(llm, "calls", 0) - calls_before,
            "model": getattr(llm, "last_model", ""),
            "seconds": round(time.perf_counter() - t0, 1),
        },
    }


# --------------------------------------------------------------------------
# Persistence (analysis JSON + document + embeddings)
# --------------------------------------------------------------------------
def save_bundle(folder: Path, doc: Document, analysis: dict, retriever: Retriever | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    stem = doc.doc_id
    (folder / f"{stem}.doc.json").write_text(json.dumps(doc.to_dict()), encoding="utf-8")
    (folder / f"{stem}.analysis.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")
    if retriever is not None and retriever.vectors is not None:
        np.save(folder / f"{stem}.emb.npy", retriever.vectors.astype(np.float16))


def load_bundle(folder: Path, doc_id: str) -> tuple[Document, dict, np.ndarray | None] | None:
    d, a = folder / f"{doc_id}.doc.json", folder / f"{doc_id}.analysis.json"
    if not (d.exists() and a.exists()):
        return None
    doc = Document.from_dict(json.loads(d.read_text(encoding="utf-8")))
    analysis = json.loads(a.read_text(encoding="utf-8"))
    if analysis.get("version") != config.PIPELINE_VERSION:
        return None
    e = folder / f"{doc_id}.emb.npy"
    vectors = np.load(e).astype(np.float32) if e.exists() else None
    if vectors is not None and len(vectors) != len(doc.chunks):
        vectors = None
    return doc, analysis, vectors


def list_bundles(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("*.analysis.json")):
        try:
            a = json.loads(f.read_text(encoding="utf-8"))
            out.append({"doc_id": a["doc_id"], "title": a["title"], "source": a["source"]})
        except Exception:
            continue
    return out
