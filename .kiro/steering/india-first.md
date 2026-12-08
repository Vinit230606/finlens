---
inclusion: always
---

# India-first positioning (overrides older steering where they conflict)

FinLens is **built for Indian listed companies**. The promises we make, in order of reliability:
1. **Upload any Indian annual report PDF → it works.** This is the core path and must never depend on NSE.
2. **NSE symbol → automatic download** when NSE allows it, with a one-click manual fallback link when it doesn't.
3. **Accuracy measured on Indian companies** against their own XBRL results filings (or a hand-checked answer key).
US 10-Ks remain supported as a secondary source.

## Scope
- **Non-financial companies only** (manufacturing, IT, FMCG, pharma, auto…). Banks, NBFCs and insurers use
  different statement formats: detect them (`india_profile.company_type`) and show a warning; never fake figures.
- Text-based PDFs (large and mid caps). Scanned PDFs → friendly error.
- Reports up to `MAX_PAGES` = 600 pages and 100 MB uploads.

## Indian report rules
- Reports contain **standalone and consolidated** statements. Always analyse **consolidated**:
  retrieval is steered by `india_profile.prefer_consolidated()`; `basis` must read "consolidated" when available.
- Definitions must match the answer key:
  - `net_income` = profit **attributable to owners of the parent** (else total profit if no split)
  - `total_equity` = **Total equity including non-controlling interests** (matches XBRL `Equity`, and makes
    Assets = Liabilities + Equity hold)
  - `revenue` = **Revenue from operations** (never "Total income")
- Units: ₹ crore / lakh handled in code; display with `human(..., "INR")` (₹x Cr).
- Very large reports: in **live** analyses, above `EMBED_MAX_CHUNKS` chunks (default **100**, the free tier's
  per-minute embedding quota; the daily quota is 1,000) use keyword-only retrieval to protect the free quota.
  Offline jobs (precompute, eval) wait for the quota instead, so samples get hybrid retrieval.
- The deployed demo relies on **pre-analysed Indian samples**; NSE may block cloud servers.
