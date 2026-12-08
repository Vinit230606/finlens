---
inclusion: always
---

# FinLens v2 upgrade: what's new and the rules for it

This project is being upgraded from "annual-report analyst" to **verified AI for annual reports and personal
finance**. The existing steering files still apply; this file adds to them. Where they conflict, this file wins.

## New scope (2 workspaces + 2 AI modes)
1. **📊 Report analyst** (existing) + new **Excel model** tab: downloadable .xlsx starter model.
2. **💬 Finance assistant** (new): chat copilot with 13 finance calculators, a 63-concept knowledge base, and
   tools over the loaded report.
3. ~~💳 My money~~ **Removed (scope cut, 8 Dec):** see `.kiro/steering/scope-cut.md`.
- **AI modes:** ☁️ Cloud (Gemini) and 🔒 **Private (local Ollama model)**: in private mode nothing leaves the computer.

## New modules (already written and tested; drop-in files)
| File | Purpose |
|---|---|
| `finlens/statements.py` | Full statements line by line; every value verified on the statement's own pages |
| `finlens/excel_model.py` | `build_workbook(analysis, statements) -> bytes`: Cover, Key Figures (verified only), Ratios (live formulas), Projections (yellow drivers), DCF (placeholder inputs), statements, AI Insights |
| `finlens/finance_tools.py` | 13 calculators + `CALCULATORS`, `run_calculator()`, `catalog()` |
| `finlens/knowledge.py` + `finlens/data/finance_kb.json` | Finance concepts, BM25 `lookup()` |
| `finlens/assistant.py` | `FinanceAssistant(llm, AssistantContext).ask(question, history)`: JSON-step tool loop, number checks |
| ~~`finlens/money.py`~~ | Removed (scope cut) |
| `eval/assistant_eval.py` | 15 questions with known answers; `--mode cloud|private` |
| ~~`scripts/make_demo_statement.py`, `samples/demo_bank_statement_fictional.csv`~~ | Removed (scope cut) |
| `tests/test_excel.py`, `tests/test_assistant.py` | Offline tests for all of the above |

## Changed modules (must be MERGED, not overwritten)
Reference versions are in `_upgrade_reference/`. The project's current files may contain work done since; merge
the upgrade's changes into them and keep existing improvements. See `.kiro/specs/finlens-upgrade-v2/design.md`
for the exact change list per file.

## Rules for the new features
- **LLM backends share one interface:** `json(prompt, schema, system, temperature)`, `embed(texts, task)`, `calls`,
  `private`. `GeminiLLM` (cloud) and `OllamaLLM` (local, `requests` to `OLLAMA_HOST`). Never assume Gemini in
  new code; get the model through the app's `get_llm()` / `make_llm(mode)`.
- **Private mode is a promise:** no user content may leave the machine. Never silently fall back to Gemini when the
  local model fails; show the setup message instead. Embeddings from one backend are never queried with the other.
- ~~Bank data~~: the bank-statement feature was removed (scope cut). Never commit real statements.
- **Assistant:** all arithmetic via `finance_tools`; every number in the answer is checked with `check_text`; no
  security-specific buy/sell recommendations; the knowledge base never hard-codes tax slabs or scheme rates.
- **Excel:** formulas, not pasted results; blue = from report, black = formula, green = cross-sheet link, yellow
  fill = assumption, red fill = not found in report. Unverified figures are never written into Key Figures.
  The workbook must recalculate with zero errors.
- Keep all existing accuracy rules: copy-don't-compute, verification before display, no weakened tolerances.
