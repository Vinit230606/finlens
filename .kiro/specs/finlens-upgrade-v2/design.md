# Design: FinLens v2 upgrade (merge guide)

New files are already in place. For each **changed** file below, diff the project's current file against
`_upgrade_reference/<same path>` and apply only the listed changes, keeping any newer work in the current file.

## finlens/config.py
Add, before the SEC settings:
```python
DEFAULT_MODE = _secret("DEFAULT_MODE", "cloud").lower()          # "cloud" | "private"
OLLAMA_HOST = _secret("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = _secret("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_EMBED_MODEL = _secret("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_NUM_CTX = int(_secret("OLLAMA_NUM_CTX", "16384"))
```

## finlens/llm.py
1. Add class attribute `private = False` to `GeminiLLM`.
2. Append the `OllamaLLM` class (`private = True`; `status()` static method; `_post`; `json()` sending
   `format = schema.model_json_schema()` to `/api/chat` with `stream: False` and `num_ctx`; `embed()` via `/api/embed`
   with nomic task prefixes) and the `make_llm(mode, budget)` factory, exactly as in the reference.

## finlens/pipeline.py
In `analyze()`'s `run` dict add `"embed_backend": "private" if getattr(llm, "private", False) else "cloud"`.

## scripts/precompute.py
Import `transcribe_all`; add `--no-statements`; after `analyze(...)` set
`result["full_statements"] = transcribe_all(doc, result, llm, ...)` unless skipped.

## tests/conftest.py
Import `LineOut, StatementOut`; add helper `L(...)` and `FULL_STATEMENTS` (fictional data with one planted wrong
value and one wrong-page citation); in `FakeLLM.json` handle `schema is StatementOut` (match "consolidated income
statement" / "balance sheet" / "cash flow statement" in the prompt).

## tests/test_app.py
Sidebar radios are now: `[0]` AI mode, `[1]` workspace, `[2]` report source. Update any index the current tests
use, add the Excel download assertion, and add ~~`test_money_workspace_with_demo_statement`~~ (removed, scope cut) and
`test_assistant_workspace_without_ai`.

## app.py (largest merge; keep current UI improvements)
1. **Imports:** ~~`money`~~ (removed), `AssistantContext, FinanceAssistant`, `OllamaLLM`, `build_workbook`,
   `statement_stats, transcribe_all`.
2. **Mode-aware AI:** replace `get_llm()` with the reference version (`private_status()` cached 20 s,
   `current_mode()`, one LLM per mode in session state). Replace `get_retriever()` with the reference version
   (rebuild on mode change; drop stored vectors when `analysis["run"]["embed_backend"]` ≠ current mode).
   In `run_analysis`, set `st.session_state.retriever_mode = current_mode()` after `set_report(...)` and update the
   "no AI" error text.
3. **Structure:** wrap the report sidebar in `report_sidebar()` and the report main area in `page_reports()`
   (`st.stop()` → `return`). Remove the old FinLens title/caption and budget/disclaimer from the report sidebar
   (they move to the global sidebar).
4. **Excel tab:** add `"Excel model"` as the 3rd report tab with the reference `with tab_xls:` block.
5. **New pages:** add `page_assistant()`, `_render_chat()` from the reference (~~`page_money()`~~ removed, scope cut).
6. **Router:** add the reference global sidebar (title, AI mode radio with status message, workspace radio) and
   the dispatch to the three pages, then the footer (session call counter for cloud, disclaimer).

## .env.example / .gitignore / README.md
- `.env.example`: append the private-mode block.
- `.gitignore`: ensure `reports/` is ignored.
- `README.md`: merge the reference sections (three workspaces, privacy table, assistant eval table, Ollama setup,
  structure), keeping any real results or links already filled in.

## Existing steering/spec
Leave `.kiro/steering/*` and `.kiro/specs/finlens/*` as they are (task progress preserved). `upgrade-v2.md`
steering and this spec carry the new rules and tasks. Optionally, at the end, fold the module list into
`structure.md`.
