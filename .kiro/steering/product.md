---
inclusion: always
---

# Product: FinLens, an AI annual-report analyst that checks its own numbers

## Pitch
LLMs read financial reports well but invent numbers. FinLens extracts key figures, writes an analyst summary,
finds red flags and answers questions about an annual report, and **every number it shows is verified against
the source document by deterministic code** (green = backed by evidence, red = not found).

## Users
Students, analysts, consultants and retail investors who need a fast, *trustworthy* read of an annual report
(PDF upload, e.g. Indian annual reports) or a US 10-K (fetched live from SEC EDGAR by ticker).

## Context
A GenAI internship project that must be **deployed (public link), evaluated and demoed today**. Reviewers care
about: GenAI depth (RAG, structured extraction, generation), engineering rigour, **measured accuracy**, and a polished
live demo, not feature count.

## Already implemented (verify, don't rebuild)
- Sources: PDF upload, SEC 10-K by ticker, pre-analysed samples (instant, zero API calls)
- Hybrid retrieval (BM25+ and Gemini embeddings, RRF), 10 key figures × 2 years with page + quote
- Verification: value-on-page, number-aware quote check, narrative number check, red-flag quote check
- Ratios and the balance-sheet identity computed in Python from verified figures only
- Summary, red flags, cited Q&A; Streamlit UI with 6 tabs
- Evaluation: checker stress test (offline) and extraction accuracy vs SEC XBRL ground truth
- 26 offline tests including a headless UI test

## Success criteria for today
1. Public Streamlit Community Cloud link works; at least 3 pre-analysed samples open instantly.
2. `eval.run_eval` completed on ≥ 8 companies; results in README. Targets: extraction accuracy ≥ 85%,
   precision of "verified" ≥ 95%.
3. Works on at least one real Indian annual-report PDF (₹, crore/lakh units, consolidated statements).
4. README complete; 2–3 minute demo video.

## Non-goals today
No user accounts, databases, paid APIs, charts of stock prices, trading signals or investment recommendations.
No bank-statement or personal-spending analysis (the "My money" workspace was removed in the 8 Dec scope cut).
No rewrite of working modules.

## Naming rule
Do not put any company, employer or recruiter name for whom this project is being made anywhere in code, docs,
commits or the UI. (Public companies analysed as *examples*, e.g. tickers in `eval/tickers.txt`, are fine.)
