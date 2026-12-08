---
inclusion: always
---
# Scope cut: remove "My money"

Decision (8 Dec): FinLens has **two workspaces only**, Report analyst and Finance assistant.
The bank-statement feature ("My money") is removed. It does not use the annual-report engine
and it dilutes the project. Private mode stays: the report analyst and the assistant both run on Ollama.

## Do
1. `app.py`: remove "My money" from the workspace radio, delete `page_money()` and any
   statement upload or session state.
2. `finlens/assistant.py`: remove the spending tools (`spending_query`, `summary_facts`, statement
   context) from the tool list and `AssistantContext`. Keep the calculators, knowledge base and report tools.
3. Delete `finlens/money.py`, `scripts/make_demo_statement.py`,
   `samples/demo_bank_statement_fictional.csv`, the money/spending tests and any
   `eval/assistant_eval.py` cases that use spending. If another module imports something from
   `money.py` (e.g. masking), move that function into the module that uses it instead of deleting it.
4. Update `README.md`, `.kiro/steering/product.md`, `.kiro/steering/upgrade-v2.md` and the
   `finlens-upgrade-v2` spec: mark My money as removed. Mark task 3.4 as skipped (removed), and drop
   the bank-statement steps from tasks 3.2 and 3.3.
5. Run the full suite with `python -m pytest -q` until it is green, then commit
   "Remove My money workspace (scope cut)".

## Don't touch
The report pipeline, verification, the Excel model, private mode, or any India work.
