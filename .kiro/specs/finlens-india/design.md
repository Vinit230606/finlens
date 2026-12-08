# Design: India data sources

## New files (already in place)
- `finlens/india.py`: `NSEClient` (requests session, browser headers, cookie warm-up, 401/403 retry once,
  disk cache), `parse_annual_reports()` (defensive field mapping: any http value under a key containing
  file/url/link/attach; `fromYr`/`toYr`), `pdf_from_download()` (PDF or largest PDF in ZIP),
  `load_nse_annual_report(symbol, to_year)` → `Document(source="nse-annual-report")`, `manual_link()`, `fy_label()`.
- `finlens/india_xbrl.py`: `parse_filing(bytes)` → `Filing(facts, contexts, info, inline)`;
  `ground_truth(filing)` → `{metric: value_in_rupees}`; `CONCEPTS` map; `inspect()`.
- `eval/inspect_xbrl.py`, `eval/run_eval_india.py`, `eval/india_cases.csv` (template).
- `tests/test_india.py` + `tests/fixtures/sample_results_ixbrl.html` (fictional).

## Merges (reference copies in `_india_reference/`)
- **app.py** (`_india_reference/app_nse_source.py`): import `india`; new radio options; add the
  "NSE company (India)" branch (symbol → "Find annual reports" → year selectbox → "Download & analyse");
  rename the SEC branch to `elif source == "US 10-K (SEC)":`. Keep all existing behaviour.
- **scripts/precompute.py** (`_india_reference/precompute.py`): import `india`; `--nse SYMBOL[:YEAR]` option
  loading via `india.load_nse_annual_report(...)` before the ticker loop.
- **README.md**: data-sources section (India first), India eval table, deployment note about NSE blocking cloud IPs.

## Getting the answer-key files
For each company: NSE → company page → Corporate Filings → **Integrated Filing - Financials** → the filing made
in April–May for the year ended 31 March, **consolidated** → copy the XBRL/iXBRL link (an `nsearchives` URL)
into `eval/india_cases.csv`. Before 2025, results are under "Financial Results" with an XBRL link.

## Known gaps
- No standard operating-income concept in Indian results XBRL → `operating_income` is excluded from India accuracy.
- Banks/NBFCs/insurers use different taxonomies; start the eval with operating companies.
