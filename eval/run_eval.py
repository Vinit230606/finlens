"""Extraction accuracy against SEC XBRL ground truth.

For each ticker, FinLens reads the 10-K text (like a human would) and extracts the key
figures. Those are compared with the machine-readable XBRL values the company filed
with the SEC for the same fiscal year, which serve as the answer key.

Also measures whether the verifier is right about itself:
  * precision of "verified": when FinLens says a figure is verified, how often is it correct?
  * catch rate: of the wrong extractions, how many did the verifier flag?

Usage:
    python -m eval.run_eval                       # tickers from eval/tickers.txt
    python -m eval.run_eval --tickers AAPL,KO --delay 5
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from finlens import edgar  # noqa: E402
from finlens.extraction import METRICS, extract_all  # noqa: E402
from finlens.llm import Budget, GeminiLLM  # noqa: E402
from finlens.pipeline import build_retriever  # noqa: E402

CACHE = ROOT / "eval" / "cache"
RESULTS = ROOT / "eval" / "results"
TOL = 0.005  # 0.5 % relative tolerance


def correct(pred: float | None, truth: float | None) -> bool:
    if pred is None or truth is None:
        return False
    if truth == 0:
        return abs(pred) < 1e-6
    return abs(abs(pred) - abs(truth)) / abs(truth) <= TOL


def evaluate_ticker(ticker: str, llm) -> list[dict]:
    doc = edgar.load_10k(ticker, cache_dir=CACHE)
    gt = edgar.fetch_ground_truth(doc.meta["cik"], doc.meta["accession"], doc.meta["report_date"], CACHE)
    # Chunk embeddings don't depend on prompts or queries, so cache them across eval runs.
    emb_path = CACHE / f"{doc.doc_id}.emb.npy"
    vectors = np.load(emb_path).astype(np.float32) if emb_path.exists() else None
    if vectors is not None and len(vectors) != len(doc.chunks):
        vectors = None
    retriever = build_retriever(doc, llm, vectors=vectors)
    if vectors is None and retriever.vectors is not None:
        np.save(emb_path, retriever.vectors.astype(np.float16))
    _, metrics = extract_all(doc, retriever, llm)
    rows = []
    for m in metrics:
        truth = gt.get(m.key)
        rows.append({
            "ticker": ticker, "metric": m.key, "truth": truth, "pred": m.current, "raw": m.current_raw,
            "page": m.page, "status": m.status, "trusted": m.trusted, "retrieval": retriever.mode,
            "correct": correct(m.current, truth) if truth is not None else None,
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    scored = [r for r in rows if r["truth"] is not None]
    trusted = [r for r in scored if r["trusted"]]
    wrong = [r for r in scored if r["pred"] is not None and not r["correct"]]
    per_metric = {}
    for key in METRICS:
        rs = [r for r in scored if r["metric"] == key]
        if rs:
            per_metric[key] = {"n": len(rs), "accuracy_pct": round(100 * sum(r["correct"] for r in rs) / len(rs), 1)}

    def pct(a, b):
        return round(100 * a / b, 1) if b else None

    return {
        "figures_with_ground_truth": len(scored),
        "extraction_accuracy_pct": pct(sum(r["correct"] for r in scored), len(scored)),
        "verified_precision_pct": pct(sum(r["correct"] for r in trusted), len(trusted)),
        "verifier_catch_rate_pct": pct(sum(not r["trusted"] for r in wrong), len(wrong)),
        "coverage_pct": pct(sum(r["pred"] is not None for r in scored), len(scored)),
        "per_metric": per_metric,
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tickers", help="comma-separated; default eval/tickers.txt")
    p.add_argument("--delay", type=float, default=4.0)
    args = p.parse_args()
    tickers = [t.strip().upper() for t in (args.tickers.split(",") if args.tickers else
               (ROOT / "eval" / "tickers.txt").read_text().split()) if t.strip()]

    # Offline job: wait out the per-minute embedding quota so eval uses hybrid retrieval like the samples.
    llm = GeminiLLM(budget=Budget(10_000), daily=None, wait_for_quota=True)
    rows: list[dict] = []
    for i, t in enumerate(tickers, 1):
        try:
            got = evaluate_ticker(t, llm)
            rows += got
            ok = sum(1 for r in got if r["correct"])
            n = sum(1 for r in got if r["truth"] is not None)
            mode = got[0]["retrieval"] if got else "?"
            print(f"[{i}/{len(tickers)}] {t}: {ok}/{n} correct (retrieval: {mode})")
        except Exception as e:
            print(f"[{i}/{len(tickers)}] {t}: ERROR {e}")
        time.sleep(args.delay)

    s = summarize(rows)
    print(json.dumps(s, indent=2))
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    (RESULTS / f"extraction_{stamp}.json").write_text(json.dumps({"summary": s, "rows": rows}, indent=1),
                                                      encoding="utf-8")
    md = ["# Extraction accuracy vs SEC XBRL", "", f"Run {stamp} · {len(tickers)} companies · tolerance ±0.5%", "",
          "| Metric | Value |", "|---|---|"]
    for k in ("figures_with_ground_truth", "coverage_pct", "extraction_accuracy_pct",
              "verified_precision_pct", "verifier_catch_rate_pct"):
        md.append(f"| {k} | {s[k]} |")
    md += ["", "| Figure | n | Accuracy % |", "|---|---|---|"]
    md += [f"| {k} | {v['n']} | {v['accuracy_pct']} |" for k, v in s["per_metric"].items()]
    (RESULTS / "extraction_latest.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Saved eval/results/extraction_{stamp}.json and extraction_latest.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
