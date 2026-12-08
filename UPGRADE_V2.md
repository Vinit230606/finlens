# FinLens v2 upgrade pack

Copy **everything in this folder into your project root** (the folder that contains `app.py`). Nothing you
already have gets overwritten:

| Goes to | What |
|---|---|
| `finlens/`, `scripts/`, `samples/`, `eval/`, `tests/` | **12 new files** (new modules + their tests). These paths don't exist in your project yet. |
| `.kiro/steering/upgrade-v2.md` | New steering file, auto-loaded: explains the upgrade and its rules |
| `.kiro/specs/finlens-upgrade-v2/` | New spec (requirements, merge guide, tasks) next to your existing `finlens` spec |
| `_upgrade_reference/` | Upgraded versions of **10 files you already have** (`app.py`, `config.py`, `llm.py`, `pipeline.py`, `precompute.py`, `conftest.py`, `test_app.py`, `.env.example`, `.gitignore`, `README.md`). Kiro merges these into your current files and then deletes the folder. |

Your existing `.kiro/specs/finlens/` tasks and progress stay untouched.

## What the upgrade adds
- **Excel model** tab in the report analyst (key figures, live-formula ratios, projections, DCF, full statements)
- **💬 Finance assistant**: chat with 13 calculators, a finance knowledge base and report tools
- ~~💳 My money~~: removed (scope cut, 8 Dec)
- **🔒 Private mode**: local AI via Ollama, so nothing leaves the computer

## Paste this into Kiro
> I've added the FinLens v2 upgrade pack. Read `.kiro/steering/upgrade-v2.md` and the new spec in
> `.kiro/specs/finlens-upgrade-v2/` (requirements, design, tasks). The new modules are already in place. The files
> in `_upgrade_reference/` are upgraded versions of files we already have: **merge** their changes into our
> current files following design.md, and don't overwrite our existing work. Start with task 1.1, run
> `python -m pytest -q` after each task, and wait for my OK before the next one.

## Before task 3.2 (private mode)
Install Ollama from ollama.com, then in a terminal:
```
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```
