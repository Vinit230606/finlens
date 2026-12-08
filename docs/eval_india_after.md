# Extraction accuracy vs XBRL results filings (India): after the India-first fixes

Runs `extraction_india_20261208_2247.json` (12 companies attempted) + `extraction_india_20261208_2249.json` (ITC re-run after a
Gemini 503). Model `gemini-3.5-flash-lite`, keyword-only retrieval (the live-upload rule), tolerance ±0.5%.
Scored: 11 companies (ASIANPAINT, HCLTECH, HINDUNILVR, INFY, ITC, MARUTI, SUNPHARMA, TCS, TITAN, ULTRACEMCO, WIPRO). NESTLEIND not scored: NSE's FY2026 file is a
1.7 MB PDF with no readable pages.

| Metric | Before | After |
|---|---|---|
| figures_with_ground_truth | 72 | 99 |
| coverage_pct | 91.7 | 92.9 |
| extraction_accuracy_pct | 84.7 | 91.9 |
| verified_precision_pct | 92.4 | 98.9 |
| verifier_catch_rate_pct | 0.0 | 0.0 |

| Figure | n (after) | Before % | After % |
|---|---|---|---|
| revenue | 11 | 87.5 | 100.0 |
| net_income | 11 | 87.5 | 100.0 |
| eps_diluted | 11 | 75.0 | 100.0 |
| total_assets | 11 | 100.0 | 100.0 |
| total_liabilities | 11 | 37.5 | 36.4 |
| total_equity | 11 | 100.0 | 100.0 |
| cash | 11 | 100.0 | 100.0 |
| operating_cash_flow | 11 | 100.0 | 100.0 |
| capex | 11 | 75.0 | 90.9 |
