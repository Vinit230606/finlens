# Requirements: FinLens

## Introduction
FinLens analyses an annual report and verifies every number it shows. The baseline in this repository implements
most requirements; items marked **[NEW]** are still to build today. Notation: EARS.

### Requirement 1: Report sources
**User story:** As a user, I want to analyse a report from a PDF, a US ticker or a ready-made sample.
1.1 WHEN the user uploads a text-based PDF THE SYSTEM SHALL split it into numbered pages (max `MAX_PAGES`).
1.2 IF the PDF has no extractable text THEN THE SYSTEM SHALL explain that scanned PDFs aren't supported.
1.3 WHEN the user enters a US ticker THE SYSTEM SHALL fetch the latest 10-K from SEC EDGAR with `SEC_USER_AGENT`, flatten tables row by row, drop hidden XBRL blocks, and split it into ~3,500-character pages labelled with their 10-K Item.
1.4 WHEN the user opens a sample THE SYSTEM SHALL load its saved analysis without any AI calls.
1.5 WHEN the same document is analysed again THE SYSTEM SHALL reuse the cached analysis.

### Requirement 2: Retrieval
2.1 THE SYSTEM SHALL index page chunks with BM25+ and Gemini embeddings and merge rankings with reciprocal rank fusion.
2.2 IF embeddings fail THEN THE SYSTEM SHALL fall back to BM25 only and report the retrieval mode.

### Requirement 3: Figure extraction
3.1 THE SYSTEM SHALL extract revenue, operating income, net income, diluted EPS, total assets, total liabilities, total equity, cash, operating cash flow and capex for the current and prior year.
3.2 THE LLM SHALL copy each value exactly as printed with its page and a verbatim quote, and SHALL NOT convert units or calculate.
3.3 THE SYSTEM SHALL apply the statement's declared unit (thousands, millions, billions, lakhs, crores) in code; per-share values SHALL NOT be scaled.
3.4 THE SYSTEM SHALL prefer consolidated statements and record basis, unit, currency and periods.

### Requirement 4: Figure verification
4.1 THE SYSTEM SHALL mark a figure `verified` when its exact value is printed on the cited page.
4.2 IF it is not on the cited page but elsewhere THEN THE SYSTEM SHALL mark it `relocated` and correct the page.
4.3 IF it appears nowhere THEN THE SYSTEM SHALL mark it `unverified`, show it as flagged, and exclude it from all calculations.
4.4 THE SYSTEM SHALL check the quote fuzzily, but require every number inside the quote to match exactly.

### Requirement 5: Ratios and consistency
5.1 THE SYSTEM SHALL compute revenue and net-income growth, operating and net margin, ROE, ROA, liabilities-to-equity, equity ratio, cash conversion and free cash flow in Python.
5.2 IF any input is not verified THEN THE SYSTEM SHALL skip the ratio and show why.
5.3 THE SYSTEM SHALL check Assets = Liabilities + Equity within 2% and explain any mismatch.

### Requirement 6: Analyst summary
6.1 THE SYSTEM SHALL generate a headline, 3–5 highlights and 2–4 concerns with page references, using only verified figures, computed ratios and retrieved excerpts.
6.2 THE SYSTEM SHALL check every financial number in the summary against the evidence pool (source excerpts scaled only by units the report declares, verified figures, computed ratios) with rounding-only tolerance, and highlight numbers green or red.

### Requirement 7: Red flags
7.1 THE SYSTEM SHALL search for going-concern, audit, internal-control, litigation, debt, related-party, impairment, concentration and governance issues.
7.2 Each flag SHALL include category, severity, explanation, a verbatim quote and a page.
7.3 IF a flag's quote cannot be found THEN THE SYSTEM SHALL remove it and show how many were removed.

### Requirement 8: Q&A
8.1 WHEN the user asks a question THE SYSTEM SHALL answer from retrieved excerpts with inline page citations.
8.2 THE SYSTEM SHALL check the answer's numbers and flag citations to pages it did not retrieve.
8.3 IF the excerpts don't answer the question THEN THE SYSTEM SHALL say so.

### Requirement 9: Trust UI
9.1 THE SYSTEM SHALL show a verification summary (figures verified/relocated/flagged, summary numbers backed, flags removed) on every report.
9.2 THE SYSTEM SHALL let the user inspect the source page of any figure with the value highlighted.
9.3 THE SYSTEM SHALL show a "not investment advice" disclaimer.
9.4 THE SYSTEM SHALL offer the full analysis as a JSON download.

### Requirement 10: Public-demo protection
10.1 THE SYSTEM SHALL cap AI calls per session (`MAX_CALLS_PER_SESSION`) and per day (`MAX_CALLS_PER_DAY`) with a friendly message.
10.2 THE SYSTEM SHALL retry 429/5xx errors with backoff and fall back through `GEMINI_MODELS`.
10.3 WHEN no API key is configured THE SYSTEM SHALL still serve sample reports.

### Requirement 11: Evaluation
11.1 THE SYSTEM SHALL measure extraction accuracy against SEC XBRL at ±0.5% for ≥ 8 companies, with precision of "verified", catch rate, coverage and per-metric accuracy.
11.2 THE SYSTEM SHALL measure the number checker's detection and false-alarm rates on synthetic corrupted statements.
11.3 Targets: extraction accuracy ≥ 85%; precision of "verified" ≥ 95%; checker false alarms ≤ 1%.

### Requirement 12: Real-world robustness **[NEW]**
12.1 THE SYSTEM SHALL correctly analyse at least one real Indian annual report (₹, crore/lakh, standalone and consolidated statements both present) and at least three US 10-Ks.
12.2 IF the analysis of a real report reveals an extraction or verification bug THEN it SHALL be fixed with a regression test.

### Requirement 13: Deployment & documentation **[NEW]**
13.1 THE SYSTEM SHALL be deployed on Streamlit Community Cloud with secrets configured and ≥ 3 committed samples.
13.2 THE README SHALL include the live link, real evaluation results (including before/after any prompt tuning), architecture, trade-offs and limitations.
13.3 The repository SHALL contain no secrets and no name of the company this project is being built for.
13.4 A 2–3 minute demo video SHALL show: opening a sample, the verification badges, a red (flagged) number, inspecting a source page, a removed red flag, Q&A with checked numbers, and the evaluation table.

### Requirement 14: Multi-year trend **[NEW, optional]**
14.1 WHERE two years of verified values exist THE SYSTEM SHALL show a small current-vs-prior bar chart per key figure in the Financials tab.
