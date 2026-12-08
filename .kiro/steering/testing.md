---
inclusion: always
---

# Testing & evaluation conventions

## Unit tests (offline)
- No API key, network or real reports. Use `tests/conftest.py`: `make_pdf()` builds the **fictional**
  "Example Corp" report; `FakeLLM` returns scripted Pydantic objects per schema.
- The fictional report has planted errors (invented cash figure, wrong-page citation, invented "31%", fake
  going-concern flag). Tests assert each is caught; keep these assertions.
- Add a regression test for every bug found on real reports (copy the minimal problematic text into a test string;
  don't commit whole real reports to `tests/`).
- `tests/test_app.py` runs the Streamlit app headlessly with `AppTest`; keep it passing.

## Evaluation
- `eval/run_eval.py`: 10-K text → extraction → compare with SEC XBRL (`edgar.ground_truth`) at ±0.5%. Reports
  extraction accuracy, precision of "verified", verifier catch rate, coverage, per-metric accuracy.
- `eval/checker_stress_test.py`: synthetic statements, corrupted numbers; reports detection by error type and false alarms.
- When changing prompts/retrieval: run the eval before and after; record both in README ("Before vs after").
- XBRL quirks (e.g. a company without a `Liabilities` tag) mean missing ground truth: skip, never guess.
