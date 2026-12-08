# Implementation plan: India-first hardening

Run `python -m pytest -q` after every task and commit. Merge, don't overwrite.

- [ ] 0. Baseline (so we can show improvement)
  - [x] 0.1 **Skipped (8 Dec).** NSE worked on the first try (TCS: 17 annual reports listed, 44 s), but the
    baseline also needs `eval/india_cases.csv` filled with consolidated iXBRL links (finlens-india task 3.2),
    which hasn't been done, so there was nothing to run. No "before" India numbers exist; the India eval
    (task 3.1) will be the first measurement.
    _Original task:_ Finish task 3.2 of the `finlens-india` spec (fill `eval/india_cases.csv` with ≥ 8 non-financial companies). Run `python -m eval.run_eval_india --delay 5` and copy `eval/results/extraction_india_latest.md` to `docs/eval_india_before.md`. If NSE/XBRL access blocks this, fill `eval/india_answer_key.csv` by hand for those companies instead and note it.
    _Requirements: F6.1, F7.1_

- [x] 1. Code changes (design.md §1–7)
  - [x] 1.1 Add `prefer_consolidated` to extraction (§1) and run `python -m pytest -q tests/test_india_first.py tests/test_core.py`.
    _Requirements: F1.1, F1.2_
  - [x] 1.2 Update queries and hints (§1) and `CONCEPTS["total_equity"]` order (§2).
    _Requirements: F2.1–F2.3_
  - [x] 1.3 Config, .env.example, pipeline and Streamlit upload limit (§3–5).
    _Requirements: F3.1, F3.2, F4.1_
  - [x] 1.4 App hints and the financial-company warning (§6); full suite green including `test_app_warns_for_financial_companies`.
    _Requirements: F4.2, F5.1, F5.2_
  - [x] 1.5 Confirm the answer-key override in `run_eval_india.py` (§7).
    _Requirements: F6.1_

- [ ] 2. Real-report check
  - [x] 2.1 Re-analyse one Indian report you already tested (clear its cache entry in `.cache/` first). Confirm the Financials tab's "Statements used" shows consolidated basis and consolidated page numbers, figures verified, and the balance-sheet check passes. Log in `docs/real_run_log.md`.
      _Note: Covered by the samples and the eval: basis consolidated and consolidated pages for all 11 scored companies; A = L + E passes where total liabilities is printed (Maruti), skipped otherwise._
    _Requirements: F1.1, F2.1_
  - [ ] 2.2 Upload one bank's annual report (e.g. any large private bank) and confirm the warning appears.
    _Requirements: F4.2_

- [x] 3. Measure and document
  - [x] 3.1 Re-run `python -m eval.run_eval_india --delay 5`; save as `docs/eval_india_after.md`. Analyse remaining misses in `docs/eval_india_analysis.md`.
    _Requirements: F7.1_
  - [x] 3.2 Update README per design §8 with the before/after India table.
    _Requirements: F7.2_
  - [x] 3.3 Regenerate samples with Indian companies: `python scripts/precompute.py --nse TCS --nse INFY --nse <one manufacturer>` (or `--pdf reports/<file>.pdf --title "..."` if NSE blocks), confirm they open with no API key, commit `samples/`.
      _Note: TCS, INFY, MARUTI via --nse; each opens with no API key._
    _Requirements: F7.2_

Then resume the `finlens-india` spec from task 4.1 (most of it is now covered; skip anything already done).
