# FinLens India pack

Copy everything in this folder into your project root (next to `app.py`). It only **adds** files:

| Goes to | What |
|---|---|
| `finlens/india.py` | Download annual reports from NSE by symbol (TCS, INFY…) |
| `finlens/india_xbrl.py` | Read Indian results filings in XBRL/iXBRL, used as the answer key |
| `eval/run_eval_india.py`, `eval/inspect_xbrl.py`, `eval/india_cases.csv` | India accuracy evaluation |
| `tests/test_india.py`, `tests/fixtures/sample_results_ixbrl.html` | Offline tests (fictional data) |
| `.kiro/steering/india.md`, `.kiro/specs/finlens-india/` | Rules + spec for Kiro |
| `_india_reference/` | Changes for `app.py` and `scripts/precompute.py`, to be **merged** by Kiro |

## Paste into Kiro (after the v2 upgrade tasks are done, or in between)
```
I've added the FinLens India pack into the project root. Read .kiro/steering/india.md and the spec in
.kiro/specs/finlens-india/ (requirements, design, tasks). The new files (finlens/india.py, finlens/india_xbrl.py,
eval/run_eval_india.py, eval/inspect_xbrl.py, eval/india_cases.csv, tests/test_india.py and its fixture) are
already in place; first check they exist. The files in _india_reference/ show the changes for app.py and
scripts/precompute.py: MERGE them into our current files following design.md, keeping everything we already have.
Start with task 1.1, run python -m pytest -q after each task, and wait for my OK before the next one.
Delete _india_reference/ only at the end (task 4.3).
```
