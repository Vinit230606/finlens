# Design: FinLens

## Overview
Single Streamlit app with a pure-Python analysis package. One analysis = **5 LLM calls** (3 extraction, 1 summary,
1 red flags) + batched embedding calls; everything else is deterministic code.

```mermaid
flowchart LR
  SRC[PDF / SEC 10-K / sample] --> DOC[documents.py<br/>pages + chunks]
  DOC --> RET[retrieval.py<br/>BM25+ ⊕ embeddings RRF]
  RET --> EXT[extraction.py<br/>LLM copies figures]
  EXT --> VER[verification.py<br/>value-on-page · quote]
  VER --> RAT[analysis.py<br/>ratios · A=L+E]
  RAT --> INS[insights.py<br/>summary · red flags]
  INS --> CHK[verification.py<br/>check_text · quotes]
  CHK --> UI[app.py<br/>green/red UI]
```

## Data flow & interfaces
| Step | Function | Output |
|---|---|---|
| Load | `load_pdf(bytes, title)` / `edgar.load_10k(ticker)` | `Document(pages[Page(number,text,label)])` |
| Index | `build_retriever(doc, llm)` | `Retriever` (`mode` = hybrid/bm25) |
| Extract | `extract_all(doc, retriever, llm)` | `[StatementMeta]`, `[Metric]` |
| Verify | inside `extract_group`: `verify_value_on_page`, `verify_quote` | `Metric.status`, `quote_ok`, corrected `page` |
| Compute | `compute_ratios(metrics)`, `balance_sheet_identity(metrics)` | `[Ratio]`, `IdentityCheck` |
| Generate+check | `summarize(...)`, `red_flags(...)` | `Summary` with `NumberCheck`s; `FlagReport(flags, removed)` |
| Orchestrate | `analyze(doc, llm)` | JSON dict (`version`, `metrics`, `ratios`, `summary`, `flags`, `verification`, `run`) |
| Persist | `save_bundle/load_bundle/list_bundles` | `<doc_id>.doc.json`, `.analysis.json`, `.emb.npy` |
| Q&A | `answer_question(q, doc, retriever, llm, figures, ratios, figures_text)` | `QAResult(checks, bad_citations)` |

## Verification rules (key logic)
- `find_numbers` parses currency, Western/Indian grouping, `(x)` negatives, %, scale words; `is_year` and
  `is_financial` filter noise. Page citations like `[p. 12]` are skipped in `check_text`.
- `tolerance(m)` = half a unit of the last written digit (× scale): "$394.3 billion" ±0.05 bn; full-precision
  numbers get ~zero slack (catches transposed digits).
- `build_pool` scales source numbers only by multipliers the report declares (`infer_multipliers`:
  "(In millions)", "(₹ in crore)"…), falling back to all common multipliers if none are declared.
- `verify_quote`: number-aware (all numbers in the quote must be on the page) + normalised fuzzy match ≥ 0.85.

## Design for NEW requirements

### Real-world robustness (Req 12)
Run on real reports, then fix in this order:
1. **Retrieval misses the statement page** (common in 300-page Indian reports with standalone and consolidated
   statements): add queries like "consolidated balance sheet as at March 31" and bump `k_pages` 4→5 for the
   failing group; check `pages_used` in the Financials tab.
2. **Unit mis-detection** (e.g. "₹ in crore" or "(Rupees in lakhs)"): extend the `Unit` enum handling and
   `UNIT_DECLARATION_RE`; add a regression test with the exact header text.
3. **Indian line items**: "Revenue from operations", "Profit for the year attributable to owners of the Company",
   "Net cash generated from operating activities": add to `GROUPS[...]["hints"]`.
4. **Large pages**: `pages_context` truncates at 7,000 chars per page; if a statement is cut, raise it to 9,000 for that group only.

### Deployment (Req 13)
- Streamlit Community Cloud: repo public, main file `app.py`, Python 3.12, secrets from `.streamlit/secrets.toml.example`.
- Commit `samples/*.doc.json|analysis.json|emb.npy` (float16 embeddings keep each sample to a few MB).
- Keep `USE_EMBEDDINGS=true`; if embedding quota errors appear in the cloud logs, set it to `false` (BM25 only).

### Multi-year chart (Req 14, optional)
In the Financials tab, for metrics with `trusted` and `prior_status == "verified"`, build a small pandas frame
`{figure, year, value}` and render `st.bar_chart` (grouped); no new dependencies.

## Error handling
| Failure | Behaviour |
|---|---|
| 429 / 5xx | backoff, then next model in `GEMINI_MODELS`; `LLMError` → `st.error` |
| Malformed JSON | one repair retry, then `LLMError` |
| Budget/daily cap | `BudgetExceeded` → `st.warning`, samples still usable |
| EDGAR 404 / no 10-K | `EdgarError` with a friendly message |
| Scanned PDF | `ValueError` explaining OCR isn't supported |
| Embedding failure | BM25-only retrieval, `run.retrieval_mode = "bm25"` |

## Testing strategy
Offline unit tests with the fictional report and `FakeLLM`; headless `AppTest`; offline checker stress test;
online XBRL extraction eval. Regression tests for every real-report bug.
