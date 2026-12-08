# Implementation plan: India data sources

Run `python -m pytest -q` after every task and commit. Merge, don't overwrite.

- [ ] 1. Integrate
  - [ ] 1.1 Run `python -m pytest -q tests/test_india.py` (new files only) and fix any import/path issues. `test_app_has_nse_source` will only pass after task 1.2.
    _Requirements: N1.1–N1.4, N2.1–N2.3_
  - [ ] 1.2 Merge `_india_reference/app_nse_source.py` into `app.py` per design.md; full test suite green (update any test that selects the old "SEC 10-K by ticker" option).
    _Requirements: N4.1, N1.1–N1.3_
  - [ ] 1.3 Merge `_india_reference/precompute.py` (`--nse`).
    _Requirements: N1.5_

- [ ] 2. Verify with real NSE data (developer at the PC, on an Indian connection)
  - [ ] 2.1 In the app: NSE company → `TCS` → Find annual reports → latest → Download & analyse. Record in `docs/real_run_log.md` whether the listing and download worked, file size, pages, figures verified. If NSE's JSON fields differ from the parser's assumptions, fix `parse_annual_reports` and add a regression test with the real (anonymised) field names.
    _Requirements: N1.1–N1.4_
  - [ ] 2.2 Repeat for 2 more companies (e.g. INFY, a mid-cap manufacturer). Check consolidated statements are used and units (crore/lakh) are right; fix extraction hints for Indian line items with regression tests.
    _Requirements: N1.2_

- [ ] 3. Answer key
  - [ ] 3.1 Download the consolidated year-end iXBRL results filing for TCS; run `python -m eval.inspect_xbrl <file>` and `--truth`. Compare with the PDF's consolidated statements. Add any missing concept-name variants to `india_xbrl.CONCEPTS` (keep existing ones), with a test.
    _Requirements: N2.1–N2.4_
  - [ ] 3.2 Fill `eval/india_cases.csv` with ≥ 8 non-financial companies (symbol, to_year, `nse` or local PDF path, consolidated iXBRL URL).
    _Requirements: N3.1_

- [ ] 4. Evaluate and document
  - [ ] 4.1 `python -m eval.run_eval_india --delay 5`; save `extraction_india_latest.md` to `docs/eval_india_baseline.md`; analyse misses in `docs/eval_india_analysis.md`; improve prompts/hints only; re-run; record before/after.
    _Requirements: N3.1, N3.2_
  - [ ] 4.2 README: India-first data-sources section, India accuracy table as the main result, NSE-blocking deployment note.
    _Requirements: N3.3_
  - [ ] 4.3 `python scripts/precompute.py --nse TCS --nse INFY --nse <third>` and commit the samples; delete `_india_reference/`.
    _Requirements: N1.5_
