# Implementation plan: v2 upgrade

Run `python -m pytest -q` after every task and commit. Merge, don't overwrite: the current files may contain
work done since the upgrade was written (see design.md).

- [x] 1. Integrate backend changes
  - [x] 1.1 Merge `finlens/config.py` (Ollama settings) and append the private-mode block to `.env.example`; ensure `reports/` is in `.gitignore`.
    _Requirements: U3.1, U1.1_
  - [x] 1.2 Merge `finlens/llm.py` (`private` attribute, `OllamaLLM`, `make_llm`) and `finlens/pipeline.py` (`embed_backend`).
    _Requirements: U3.2, U3.4, U1.1_
  - [x] 1.3 Merge `tests/conftest.py`; run `python -m pytest -q tests/test_excel.py tests/test_assistant.py` until green (fix integration issues in the merge, not by editing the tests' expectations).
    _Requirements: U1.2_
  - [x] 1.4 Merge `scripts/precompute.py` (full statements by default).
    _Requirements: U2.5_

- [x] 2. Integrate the UI
  - [x] 2.1 Merge `app.py` step by step per design.md (mode-aware AI → page functions → Excel tab → assistant page → ~~money page~~ (removed later) → router). After each step run the app and the tests.
    _Requirements: U2.1, U2.2, U3.1–U3.4, U4.1–U4.3_
  - [x] 2.2 Merge `tests/test_app.py` (radio indices, new UI tests). Full suite green.
    _Requirements: U1.2_

- [x] 3. Verify with real data
  - [x] 3.1 Excel: on a real report, add full statements, download, open in Excel/Google Sheets; check 5 lines against the report, change a yellow driver, confirm no `#` errors.
      _Note: Scripted check on AAPL (0 formula errors, 5 lines vs the 10-K, yellow driver); and live on Wipro 9 Dec (256/256 statement values verified). Opening in Excel by hand is still worth doing once._
    _Requirements: U2.1–U2.4_
  - [x] 3.2 Private mode: install Ollama, `ollama pull qwen2.5:7b` and `ollama pull nomic-embed-text`; select 🔒 Private; with Wi-Fi off, analyse a PDF, and ask the assistant a question. With Ollama stopped, confirm the setup message appears and nothing falls back to Gemini.
      _Note: Ollama + qwen2.5:3b on this PC, 9 Dec: private mode works and never creates a cloud client; accuracy measured in docs/eval_private_mode.md._
    _Requirements: U3.1–U3.4_
  - [x] 3.3 Assistant: try the suggested questions; check the tool trace, green/red numbers, a clarifying question for missing inputs, and the report tools when a report is loaded.
      _Note: Live end-to-end run 9 Dec: EMI question answered with calculator-backed numbers._
    _Requirements: U4.1–U4.3_
  - [x] 3.4 ~~My money~~: **skipped (feature removed, scope cut 8 Dec)**.

- [x] 4. Evaluate and document
  - [x] 4.1 `python -m eval.assistant_eval --mode cloud` and `--mode private`; add the results table to the README.
      _Note: Both modes: docs/eval_assistant_cloud.md, docs/eval_private_mode.md._
    _Requirements: U6.1_
  - [x] 4.2 Merge `_upgrade_reference/README.md` into README.md (keep real results/links already there).
    _Requirements: U6.2_
  - [x] 4.3 Delete `_upgrade_reference/`, run the full test suite, commit "Integrate FinLens v2 upgrade".
      _Note: _upgrade_reference/ moved to .cache/ (git-ignored backup) after the merge._
    _Requirements: U1.3_
