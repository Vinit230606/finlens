# Implementation plan

Order matters. After **every** task run `python -m pytest -q` (must pass) and commit.
Don't rewrite working modules. *(optional)* tasks can be skipped if time runs short.

## Phase 1: Run it locally (≈30 min)
- [x] 1. Setup and first real run
  - [x] 1.1 Create `.venv` (Python 3.12), `pip install -r requirements.txt`, create `.env` from `.env.example` (developer pastes `GEMINI_API_KEY` and `SEC_USER_AGENT`). Run `python -m pytest -q` and `python -m eval.checker_stress_test`. If a default model in `GEMINI_MODELS` returns 404, replace it with current Gemini Flash model names in `.env` and `.env.example`.
      _Note: Python 3.13 venv (3.12 install broken on this PC); model chain updated._
    _Requirements: 10.2, 13.3_
  - [x] 1.2 `streamlit run app.py` → SEC 10-K by ticker → `AAPL`. Record in `docs/real_run_log.md`: figures verified/relocated/unverified, red flags kept/removed, LLM calls, seconds, and anything wrong (compare figures with the 10-K manually for 3 of them).
    Also check: re-running the same ticker loads the cached analysis instantly; "Inspect the source" highlights the value; the disclaimer is visible; the JSON download works; the caption shows `retrieval: hybrid` (if it says `bm25`, note why).
    _Requirements: 1.3, 1.5, 2.1, 2.2, 3.1–3.4, 4.1–4.4, 5.1–5.3, 6.1–6.2, 7.1–7.3, 9.1–9.4_

## Phase 2: Real-world robustness (≈75 min)
- [x] 2. US 10-Ks
  - [x] 2.1 Run two more tickers (e.g. KO, NVDA). Fix extraction/verification issues found, following design §"Real-world robustness". Add a regression test per fix (minimal text snippet, not the whole filing).
    _Requirements: 12.1, 12.2_
- [x] 3. Indian annual report
  - [x] 3.1 The developer downloads one Indian annual report PDF (e.g. from a listed company's investor-relations page) into a git-ignored `reports/` folder. Upload it in the app. Also upload a scanned/image-only PDF (any) and confirm the friendly error. Check: consolidated (not standalone) figures chosen, unit = crores/lakhs, ₹ formatting (`human()` shows "₹x Cr"), statement pages found.
      _Note: Done via NSE (12 companies) instead of a manual download._
    _Requirements: 1.1, 1.2, 3.3, 3.4, 12.1_
  - [x] 3.2 Fix issues found (queries/hints for Indian line items, unit header regex, `k_pages`), each with a regression test. Re-run until ≥ 8/10 figures are verified or relocated.
    _Requirements: 12.2_
- [x] 4. Q&A spot-check
  - [x] 4.1 Ask 5 questions on one report (2 numeric, 1 risk, 1 unanswerable, 1 requiring a calculation). Confirm citations, red numbers for model-computed values, and the "not in excerpts" behaviour. Log results in `docs/real_run_log.md`; fix prompt issues in `qa.py` if any.
      _Note: Live check 9 Dec on Wipro: cited answer with pages read._
    _Requirements: 8.1–8.3_

## Phase 3: Evaluation (≈60 min)
- [x] 5. Measure
  - [x] 5.1 `python -m eval.run_eval --delay 5` on `eval/tickers.txt`. Save `eval/results/extraction_latest.md` as `docs/eval_baseline.md`.
    _Requirements: 11.1_
  - [x] 5.2 Write `docs/eval_analysis.md`: every wrong or missing figure, with the cause (retrieval / wrong line item / unit / XBRL concept mismatch). Improve prompts, hints or queries only (never the tolerance or the ground truth); re-run failing tickers with `--tickers`, then the full set. Keep both runs.
    _Requirements: 11.1, 11.3_
  - [x] 5.3 Paste final numbers and a "Before vs after" table into the README Evaluation section, plus the stress-test table output.
    _Requirements: 11.2, 13.2_

## Phase 4: Deploy (≈45 min)
- [ ] 6. Samples and cloud
  - [ ] 6.1 `python scripts/precompute.py --ticker AAPL --ticker KO --ticker NVDA` and `--pdf reports/<indian>.pdf --title "..."`. Confirm each opens instantly in the app with no API key (`GEMINI_API_KEY=` empty). Commit `samples/`.
    _Requirements: 1.4, 10.3, 13.1_
  - [ ] 6.2 Push to a public GitHub repo; deploy on Streamlit Community Cloud (main file `app.py`, Python 3.12) with secrets from `.streamlit/secrets.toml.example`. Test: sample opens; one ticker analysis works; session cap message appears when exceeded (temporarily set `MAX_CALLS_PER_SESSION=3` in secrets, then restore).
    _Requirements: 10.1, 13.1_

## Phase 5: Polish & demo (≈45 min)
- [ ] 7. *(optional)* Current-vs-prior bar chart in the Financials tab per design §"Multi-year chart".
  _Requirements: 14.1_
- [ ] 8. Finish
  - [ ] 8.1 README: live link at top, real screenshot of a real sample (replace the test-data screenshot), final results.
    _Requirements: 13.2_
  - [ ] 8.2 Final checks: tests green; `git grep -i` for API keys finds nothing; `.env` and `secrets.toml` untracked; the internship company's name appears nowhere.
    _Requirements: 13.3_
  - [ ] 8.3 `docs/demo_script.md` with the shot list from Requirement 13.4 and exact on-screen actions; record the video.
    _Requirements: 13.4_
