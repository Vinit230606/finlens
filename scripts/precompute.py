"""Pre-analyse reports and save them to samples/ so the deployed demo opens them instantly
(no API calls for visitors).

Examples (from the project root, with GEMINI_API_KEY and SEC_USER_AGENT in .env):
    python scripts/precompute.py --nse TCS --nse INFY:2025
    python scripts/precompute.py --ticker AAPL --ticker KO
    python scripts/precompute.py --pdf reports/infosys_ar_2024.pdf --title "Infosys Annual Report FY2024"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finlens import config, edgar, india  # noqa: E402
from finlens.documents import load_pdf  # noqa: E402
from finlens.llm import Budget, GeminiLLM  # noqa: E402
from finlens.pipeline import analyze, build_retriever, save_bundle  # noqa: E402
from finlens.statements import transcribe_all  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--nse", action="append", default=[],
                   help="NSE symbol, optionally with fiscal year end, e.g. TCS or TCS:2025 (repeatable)")
    p.add_argument("--ticker", action="append", default=[], help="US ticker (repeatable)")
    p.add_argument("--pdf", action="append", default=[], help="path to a PDF (repeatable)")
    p.add_argument("--title", action="append", default=[], help="title for each --pdf, same order")
    p.add_argument("--out", default=str(config.SAMPLES_DIR))
    p.add_argument("--no-statements", action="store_true", help="skip full statements for the Excel model")
    args = p.parse_args()

    out = Path(args.out)
    # Offline job: wait out the per-minute embedding quota so samples get hybrid retrieval.
    llm = GeminiLLM(budget=Budget(10_000), daily=None, wait_for_quota=True)
    docs = []
    for item in args.nse:
        sym, _, yr = item.partition(":")
        print(f"Downloading {sym} annual report from NSE…")
        docs.append(india.load_nse_annual_report(sym, int(yr) if yr else None, cache_dir=config.CACHE_DIR / "nse"))
    for t in args.ticker:
        print(f"Fetching {t} 10-K from SEC EDGAR…")
        docs.append(edgar.load_10k(t, cache_dir=config.CACHE_DIR / "edgar"))
    for i, path in enumerate(args.pdf):
        title = args.title[i] if i < len(args.title) else Path(path).stem
        docs.append(load_pdf(Path(path).read_bytes(), title))

    for doc in docs:
        print(f"\n▶ {doc.title} ({len(doc.pages)} pages)")
        print(f"  · Embedding {len(doc.chunks)} chunks (free tier: 100/min, 1,000/day; waits when needed)")
        retriever = build_retriever(doc, llm)
        result = analyze(doc, llm, retriever=retriever, progress=lambda m: print("  ·", m))
        if not args.no_statements:
            result["full_statements"] = transcribe_all(doc, result, llm, progress=lambda m: print("  ·", m))
        save_bundle(out, doc, result, retriever)
        v = result["verification"]
        print(f"  ✓ saved · figures verified {v['figures_verified'] + v['figures_relocated']}/{v['figures_found']} · "
              f"flags {v['flags_kept']} (removed {v['flags_removed']}) · {result['run']['llm_calls']} calls · "
              f"{result['run']['seconds']} s · retrieval {retriever.mode} {retriever.note}".rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
