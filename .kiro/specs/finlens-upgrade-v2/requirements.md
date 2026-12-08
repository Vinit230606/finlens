# Requirements: FinLens v2 upgrade

## Introduction
Integrate the v2 features into the ongoing FinLens build without losing work already done. New modules are
drop-in files; changed modules are merged from `_upgrade_reference/`. The original `finlens` spec stays valid.

### Requirement U1: Integration without regressions
U1.1 THE SYSTEM SHALL keep every feature and fix made in the current project; merges SHALL add the upgrade's changes rather than replace files wholesale.
U1.2 WHEN integration is done THE SYSTEM SHALL pass the existing tests plus `tests/test_excel.py` and `tests/test_assistant.py` and the new UI tests.
U1.3 WHEN integration is done the `_upgrade_reference/` folder SHALL be deleted.

### Requirement U2: Excel starter model
U2.1 WHEN the user opens the Excel model tab THE SYSTEM SHALL offer a download built by `build_workbook(analysis, full_statements)`.
U2.2 WHERE an AI is available THE SYSTEM SHALL offer "Add full statements (3 AI calls)", store the result in `analysis["full_statements"]` and re-save the bundle.
U2.3 Key Figures SHALL contain only verified values; unverified values SHALL be blank with the AI's reading in a red cell.
U2.4 Ratios, Projections and DCF SHALL be live formulas; the workbook SHALL recalculate with zero errors.
U2.5 `scripts/precompute.py` SHALL include full statements by default (`--no-statements` to skip).

### Requirement U3: AI modes
U3.1 THE SYSTEM SHALL offer ☁️ Cloud (Gemini) and 🔒 Private (Ollama) modes in the sidebar.
U3.2 WHERE Private mode is selected THE SYSTEM SHALL route all AI calls to the local model and SHALL NOT call any cloud AI.
U3.3 IF the local model isn't running or pulled THEN THE SYSTEM SHALL show how to install it and SHALL NOT fall back to the cloud.
U3.4 IF stored embeddings were made by the other backend THEN THE SYSTEM SHALL use keyword-only retrieval.

### Requirement U4: Finance assistant
U4.1 THE SYSTEM SHALL provide a chat workspace powered by `FinanceAssistant` with suggested questions, tool-call trace and highlighted number checks.
U4.2 WHEN a report is loaded THE SYSTEM SHALL pass it in `AssistantContext` so the report tools become available. (Spending tools removed: scope cut.)
U4.3 THE SYSTEM SHALL ask a clarifying question when inputs are missing and SHALL NOT give security-specific buy/sell advice.

### Requirement U5: My money (REMOVED, scope cut 8 Dec; kept for history)
U5.1 WHEN the user uploads a CSV/Excel statement or picks the demo THE SYSTEM SHALL parse, categorise (rules first, AI optional) and show income, spending, savings rate, monthly chart, categories, recurring payments and largest expenses.
U5.2 In Cloud mode THE SYSTEM SHALL warn that unmatched narrations go to Gemini (masked) and offer "Rules only".
U5.3 Statement data SHALL stay in session state only; the downloadable CSV SHALL contain masked descriptions.

### Requirement U6: Evaluation and docs
U6.1 THE SYSTEM SHALL run `eval/assistant_eval.py` in both modes and report tool selection, numeric accuracy, unbacked-number rate and speed in the README.
U6.2 THE README SHALL describe the three workspaces, the privacy table and Ollama setup (see `_upgrade_reference/README.md`).
