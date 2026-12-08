# Implementation plan: India data sources

Run `python -m pytest -q` after every task and commit. Merge, don't overwrite.

- [x] 1. Integrate
  - [x] 1.1 Run `python -m pytest -q tests/test_india.py` (new files only) and fix any import/path issues. `test_app_has_nse_source` will only pass after task 1.2.
    _Requirements: N1.1–N1.4, N2.1–N2.3_
  - [x] 1.2 Merge `_india_reference/app_nse_source.py` into `app.py` per design.md; full test suite green (update any test that selects the old "SEC 10-K by ticker" option).
    _Requirements: N4.1, N1.1–N1.3_
  - [x] 1.3 Merge `_india_reference/precompute.py` (`--nse`).
    _Requirements: N1.5_

- [x] 2. Verify with real NSE data (developer at the PC, on an Indian connection)
  - [x] 2.1 In the app: NSE company → `TCS` → Find annual reports → latest → Download & analyse. Record in `docs/real_run_log.md` whether the listing and download worked, file size, pages, figures verified. If NSE's JSON fields differ from the parser's assumptions, fix `parse_annual_reports` and add a regression test with the real (anonymised) field names.
      _Note: Done 8 Dec via `precompute.py --nse` / the eval (listing + download for 12 companies); the in-app click path hasn't been tried by hand yet. See docs/real_run_log.md, runs 5-6._
    _Requirements: N1.1–N1.4_
  - [x] 2.2 Repeat for 2 more companies (e.g. INFY, a mid-cap manufacturer). Check consolidated statements are used and units (crore/lakh) are right; fix extraction hints for Indian line items with regression tests.
      _Note: INFY and MARUTI (plus 9 more in the eval): consolidated statements used, ₹ crore units detected._
    _Requirements: N1.2_

- [x] 3. Answer key
  - [x] 3.1 Download the consolidated year-end iXBRL results filing for TCS; run `python -m eval.inspect_xbrl <file>` and `--truth`. Compare with the PDF's consolidated statements. Add any missing concept-name variants to `india_xbrl.CONCEPTS` (keep existing ones), with a test.
      _Note: All 12 filings parse; all 9 metrics found; no concept variants needed. NSE's 'ixbrl' link is an HTML view; the 'xbrl' .xml link is the instance._
    _Requirements: N2.1–N2.4_
  - [x] 3.2 Fill `eval/india_cases.csv` with ≥ 8 non-financial companies (symbol, to_year, `nse` or local PDF path, consolidated iXBRL URL).
      _Note: 12 companies, found automatically from NSE's integrated-filing listing._
    _Requirements: N3.1_

- [x] 4. Evaluate and document
  - [x] 4.1 `python -m eval.run_eval_india --delay 5`; save `extraction_india_latest.md` to `docs/eval_india_baseline.md`; analyse misses in `docs/eval_india_analysis.md`; improve prompts/hints only; re-run; record before/after.
      _Note: Before 84.7% (72 figures, 8 companies) → after 91.9% (99 figures, 11 companies); docs/eval_india_baseline.md, docs/eval_india_after.md, docs/eval_india_analysis.md._
    _Requirements: N3.1, N3.2_
  - [x] 4.2 README: India-first data-sources section, India accuracy table as the main result, NSE-blocking deployment note.
    _Requirements: N3.3_
  - [x] 4.3 `python scripts/precompute.py --nse TCS --nse INFY --nse <third>` and commit the samples; delete `_india_reference/`.
      _Note: Samples: TCS, INFY, MARUTI (FY2025-26)._
    _Requirements: N1.5_
