# India-first update: what to add and what to tell Kiro

Copy this folder's contents into the project root (next to app.py). It only adds files:
- `finlens/india_profile.py`: consolidated-statement steering + bank/NBFC/insurer detection
- `tests/test_india_first.py`: 5 offline tests (fictional data)
- `eval/india_answer_key.csv`: template for hand-checked figures (fallback answer key)
- `.kiro/steering/india-first.md`: India-first rules (auto-loaded)
- `.kiro/specs/finlens-india-first/`: requirements, design (exact code changes), tasks

## Prompt for Kiro
```
We're at task 3.2 of the finlens-india spec. Before continuing it, I've added an India-first update:
read .kiro/steering/india-first.md and the new spec in .kiro/specs/finlens-india-first/
(requirements, design, tasks). The new files finlens/india_profile.py, tests/test_india_first.py and
eval/india_answer_key.csv are already in place; first check they exist.

Start with task 0.1 of finlens-india-first: finish task 3.2 of finlens-india and record the BEFORE
baseline. Then do tasks 1.1 to 3.3 of finlens-india-first. Design.md lists the exact changes for
existing files: MERGE them into our current code and keep everything we've already built.
Run python -m pytest -q after each task, show me the result, and wait for my OK before the next one.
When finlens-india-first is done, resume finlens-india from task 4.1 and skip anything already covered.
```
