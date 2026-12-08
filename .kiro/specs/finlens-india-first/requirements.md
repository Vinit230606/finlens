# Requirements: India-first hardening

### Requirement F1: Consolidated statements first
F1.1 WHEN a report contains consolidated statement pages THE SYSTEM SHALL extract figures from them in preference to standalone pages, including the continuation page after each heading.
F1.2 WHEN a report has no consolidated statements THE SYSTEM SHALL keep the normal retrieval order.

### Requirement F2: Consistent definitions with the answer key
F2.1 THE extraction hints SHALL define net income as profit attributable to owners of the parent (or total profit if no split), total equity as total equity including non-controlling interests, and revenue as revenue from operations.
F2.2 `india_xbrl.CONCEPTS["total_equity"]` SHALL prefer `Equity` over `EquityAttributableToOwnersOfParent`.
F2.3 Retrieval queries SHALL include Indian statement titles ("statement of profit and loss for the year ended 31 March", "balance sheet as at 31 March", "net cash generated from operating activities").

### Requirement F3: Large Indian reports
F3.1 `MAX_PAGES` SHALL default to 600 and uploads SHALL allow 100 MB.
F3.2 IF a report analysed live in the app has more than `EMBED_MAX_CHUNKS` (default 100) chunks THEN THE SYSTEM SHALL use keyword-only retrieval.

### Requirement F4: Scope guard
F4.1 THE SYSTEM SHALL classify each report as financial (bank/NBFC/insurer) or non-financial and store it as `analysis["company_type"]`.
F4.2 IF the report is financial THEN THE SYSTEM SHALL show a warning that figures may be missing or defined differently.

### Requirement F5: Upload-first UX
F5.1 The upload control SHALL explain where to get Indian annual reports (NSE/BSE corporate filings, company investor-relations pages).
F5.2 The report-source control SHALL explain that NSE download can be blocked and that upload always works.

### Requirement F6: Answer-key fallback
F6.1 `eval/india_answer_key.csv` SHALL let the developer add hand-checked consolidated figures (full rupees) that add to or override XBRL values in `run_eval_india.py`.

### Requirement F7: Evidence of improvement
F7.1 The India evaluation SHALL be run before and after this spec, and both results SHALL appear in the README.
F7.2 THE README SHALL present FinLens as India-first (data sources, scope, Indian accuracy table first; US secondary).
