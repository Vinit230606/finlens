---
inclusion: always
---

# Structure & conventions

```
app.py                     Streamlit UI (sidebar sources, 6 tabs); reads config.* at runtime
finlens/
  config.py                settings from env / .env / st.secrets
  documents.py             Page/Chunk/Document; load_pdf, load_html (tables flattened row-wise), chunk_pages
  numbers.py               find_numbers (Mention), parse_number, tolerance, human() formatting
  retrieval.py             Retriever: BM25+ + embeddings, RRF, search_pages
  llm.py                   GeminiLLM.json()/embed(), retries, model fallback, Budget + daily cap
  extraction.py            METRICS, GROUPS (income/balance/cashflow), Pydantic schemas, extract_all → Metric
  verification.py          verify_value_on_page, verify_quote, build_pool/check_text, highlight_html
  analysis.py              compute_ratios (verified inputs only), balance_sheet_identity
  insights.py              summarize (+ number checks), red_flags (+ quote checks)
  qa.py                    answer_question (+ number & citation checks)
  pipeline.py              analyze() → JSON dict; save_bundle/load_bundle/list_bundles
  edgar.py                 ticker→CIK, latest 10-K, load_10k, XBRL ground_truth
scripts/precompute.py      build samples/ bundles
eval/                      run_eval.py (XBRL accuracy), checker_stress_test.py, tickers.txt, results/
tests/                     conftest.py (fictional report + FakeLLM), test_core.py, test_app.py
samples/                   committed pre-analysed bundles (*.doc.json, *.analysis.json, *.emb.npy)
```

## Conventions
- Focused changes; keep public function names and the analysis JSON shape stable (bump
  `config.PIPELINE_VERSION` if the shape changes, and regenerate samples).
- `from __future__ import annotations`, type hints, small pure functions where possible.
- LLM calls only through `llm.json()` / `llm.embed()` so budgets, retries and fallback apply.
- Every LLM output that reaches the UI passes through a verification function first.
- UI copy is plain and honest: never claim certainty, always show what was checked.
- Run `python -m pytest -q` after every task.
