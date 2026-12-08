# Requirements: India data sources

### Requirement N1: NSE annual reports
N1.1 WHEN the user enters an NSE symbol and clicks "Find annual reports" THE SYSTEM SHALL list the company's annual reports from NSE, newest first, labelled by fiscal year (e.g. FY2024-25).
N1.2 WHEN the user picks a year and clicks "Download & analyse" THE SYSTEM SHALL download the PDF (or the largest PDF inside a ZIP) and run the normal analysis.
N1.3 IF NSE refuses or fails THEN THE SYSTEM SHALL explain it and link to the company's NSE annual-reports page so the user can upload the PDF manually.
N1.4 THE SYSTEM SHALL cache listings and downloads so repeat requests don't hit NSE again.
N1.5 `scripts/precompute.py --nse SYMBOL[:YEAR]` SHALL create samples from NSE annual reports.

### Requirement N2: Indian answer key (XBRL results filings)
N2.1 THE SYSTEM SHALL parse inline XBRL (iXBRL web pages) and classic XBRL instances of Indian results filings.
N2.2 THE SYSTEM SHALL pick full-year (330–380 day) values for flow items and year-end instant values for balances, ignoring dimensional (segment) contexts and quarterly values.
N2.3 THE SYSTEM SHALL apply the `scale` and `sign` attributes and treat dash values as zero.
N2.4 `eval/inspect_xbrl.py` SHALL list a filing's numeric facts and the ground truth it would use.

### Requirement N3: India evaluation
N3.1 `eval/run_eval_india.py` SHALL evaluate extraction on ≥ 8 Indian companies listed in `eval/india_cases.csv` against their consolidated year-end results filings (±0.5%), reporting the same metrics as the US eval.
N3.2 IF a results filing is standalone THEN THE SYSTEM SHALL warn, because FinLens extracts consolidated figures.
N3.3 Results SHALL be added to the README as the primary accuracy table (the US table becomes secondary).

### Requirement N4: UI
N4.1 THE report sources SHALL be: Sample reports, Upload a PDF, NSE company (India), US 10-K (SEC).
