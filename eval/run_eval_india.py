"""Extraction accuracy on Indian annual reports, against the companies' own XBRL results filings.

For each company in eval/india_cases.csv:
  1. FinLens reads the annual report PDF (downloaded from NSE, or a local file) like a human would.
  2. The year-end consolidated results filing (iXBRL, filed with NSE/BSE) gives the official figures.
  3. Each extracted figure is compared with the official one (±0.5%).
Optionally, eval/india_answer_key.csv (symbol,metric,value_rupees) adds or overrides hand-checked values.

Usage:  python -m eval.run_eval_india [--delay 5]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval.run_eval import correct, summarize  # noqa: E402
from finlens.documents import load_pdf  # noqa: E402
from finlens import config  # noqa: E402
from finlens.extraction import METRICS, extract_all  # noqa: E402
from finlens.india import NSEClient, load_nse_annual_report  # noqa: E402
from finlens.india_xbrl import ground_truth, parse_filing  # noqa: E402
from finlens.llm import Budget, GeminiLLM, OllamaLLM  # noqa: E402
from finlens.pipeline import build_retriever  # noqa: E402

CACHE = ROOT / "eval" / "cache" / "india"
RESULTS = ROOT / "eval" / "results"


def read_rows(path: Path) -> list[dict]:
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


def load_truth(row: dict, client: NSEClient) -> dict[str, float]:
    src = (row.get("results_xbrl") or "").strip()
    if not src:
        return {}
    data = client.download(src) if src.startswith("http") else Path(src).read_bytes()
    filing = parse_filing(data)
    basis = filing.info.get("basis", "")
    if basis and "consolidated" not in basis.lower():
        print(f"   ⚠ {row['symbol']}: the results filing is '{basis}', but FinLens extracts consolidated figures")
    return ground_truth(filing)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--delay", type=float, default=4.0)
    p.add_argument("--symbols", help="comma-separated subset of eval/india_cases.csv, e.g. ITC,HCLTECH")
    p.add_argument("--mode", choices=["cloud", "private"], default="cloud",
                   help="cloud = Gemini; private = the local Ollama model (OLLAMA_MODEL)")
    a = p.parse_args()
    cases = read_rows(ROOT / "eval" / "india_cases.csv")
    if a.symbols:
        wanted = {s.strip().upper() for s in a.symbols.split(",")}
        cases = [c for c in cases if c["symbol"].strip().upper() in wanted]
    if not cases:
        print("Add companies to eval/india_cases.csv first.")
        return 1
    overrides: dict[tuple[str, str], float] = {}
    key_file = ROOT / "eval" / "india_answer_key.csv"
    if key_file.exists():
        for r in read_rows(key_file):
            overrides[(r["symbol"].upper(), r["metric"])] = float(r["value_rupees"])

    client = NSEClient(cache_dir=CACHE)
    if a.mode == "private":
        llm = OllamaLLM(budget=Budget(10_000))
        ok, msg = OllamaLLM.status()
        if not ok:
            print(msg)
            return 1
    else:
        llm = GeminiLLM(budget=Budget(10_000), daily=None)
    rows: list[dict] = []
    for i, case in enumerate(cases, 1):
        sym = case["symbol"].strip().upper()
        try:
            src = (case.get("annual_report") or "nse").strip()
            year = int(case["to_year"]) if case.get("to_year") else None
            doc = load_nse_annual_report(sym, year, client=client) if src == "nse" else \
                load_pdf(Path(src).read_bytes(), f"{sym} annual report")
            truth = load_truth(case, client)
            truth.update({m: v for (s, m), v in overrides.items() if s == sym})
            # Same retrieval rule as a live upload in the app: Indian annual reports have 1,000+ chunks, far
            # beyond the free embedding quota, so they use keyword-only search (EMBED_MAX_CHUNKS).
            retriever = build_retriever(doc, llm, max_embed_chunks=config.EMBED_MAX_CHUNKS)
            metas, metrics = extract_all(doc, retriever, llm)
            basis = {mt.group: mt.basis for mt in metas}
            for m in metrics:
                t = truth.get(m.key)
                rows.append({"ticker": sym, "metric": m.key, "truth": t, "pred": m.current, "raw": m.current_raw,
                             "page": m.page, "status": m.status, "trusted": m.trusted,
                             "retrieval": retriever.mode, "model": llm.last_model,
                             "basis": basis.get(METRICS[m.key][1], ""),
                             "correct": correct(m.current, t) if t is not None else None})
            got = [r for r in rows if r["ticker"] == sym and r["truth"] is not None]
            print(f"[{i}/{len(cases)}] {sym}: {sum(r['correct'] for r in got)}/{len(got)} correct "
                  f"(retrieval: {retriever.mode}, model: {llm.last_model}, basis: {sorted(set(basis.values()))})",
                  flush=True)
        except Exception as e:
            print(f"[{i}/{len(cases)}] {sym}: ERROR {e}")
        time.sleep(a.delay)

    s = summarize(rows)
    print(json.dumps(s, indent=2))
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    tag = "" if a.mode == "cloud" else "private_"          # private-mode results never overwrite cloud ones
    (RESULTS / f"extraction_india_{tag}{stamp}.json").write_text(
        json.dumps({"summary": s, "rows": rows, "mode": a.mode, "model": llm.last_model}, indent=1), encoding="utf-8")
    md = ["# Extraction accuracy vs XBRL results filings (India)", "",
          f"Run {stamp} · {len(cases)} companies · ±0.5% · {a.mode} mode, model {llm.last_model}",
          "", "| Metric | Value |", "|---|---|"]
    md += [f"| {k} | {s[k]} |" for k in ("figures_with_ground_truth", "coverage_pct", "extraction_accuracy_pct",
                                          "verified_precision_pct", "verifier_catch_rate_pct")]
    md += ["", "| Figure | n | Accuracy % |", "|---|---|---|"]
    md += [f"| {k} | {v['n']} | {v['accuracy_pct']} |" for k, v in s["per_metric"].items()]
    (RESULTS / f"extraction_india_{tag}latest.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
