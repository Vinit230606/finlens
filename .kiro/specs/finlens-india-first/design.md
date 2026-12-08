# Design: India-first hardening (exact changes)

New files already in place: `finlens/india_profile.py`, `tests/test_india_first.py`, `eval/india_answer_key.csv`.
Everything below is a **merge** into existing files; keep any work already done there.

## 1. finlens/extraction.py
```python
from .india_profile import prefer_consolidated          # new import

# in extract_group(), replace the single search_pages line with:
pages = retriever.search_pages(spec["queries"], k_pages=k_pages + 4)
pages = prefer_consolidated(group, pages, doc, k=k_pages)   # Indian reports: standalone AND consolidated
```
Add these queries (keep existing ones):
- income: `"consolidated statement of profit and loss for the year ended 31 march total income profit attributable to owners"`
- balance: `"consolidated balance sheet as at 31 march total equity and liabilities equity attributable to owners"`
- cashflow: `"consolidated statement of cash flows net cash generated from operating activities purchase of property plant and equipment"`

Replace these hints:
- `net_income`: `"Net income attributable to the parent: 'Profit for the year attributable to owners of the Company'; if no owners/non-controlling split is shown, the total 'Net income' / 'Profit for the year'"`
- `total_equity`: `"Total equity, INCLUDING non-controlling interests if shown ('Total equity'); in US reports 'Total stockholders' equity' if no total-equity line exists"`
- `revenue`: keep "Revenue from operations (not 'Total income' ...)" wording; ensure it is present.

## 2. finlens/india_xbrl.py
`CONCEPTS["total_equity"] = ["Equity", "EquityAttributableToOwnersOfParent"]` (total equity first).
Keep any concept variants added during the India spec.

## 3. finlens/config.py and .env.example
```python
MAX_PAGES = int(_secret("MAX_PAGES", "600"))                   # large Indian annual reports run 400+ pages
EMBED_MAX_CHUNKS = int(_secret("EMBED_MAX_CHUNKS", "100"))      # above this, keyword-only search (saves quota)
# (changed from 1500 on 8 Dec: the free embedding quota is 100 texts/min and 1,000/day; replaces the earlier
#  EMBED_REQUESTS_PER_MIN setting)
```
`.env.example`: `MAX_PAGES=600` and add `EMBED_MAX_CHUNKS=100`.

## 4. finlens/pipeline.py
- `build_retriever`: skip embeddings when `len(doc.chunks) > max_embed_chunks`; the app passes
  `config.EMBED_MAX_CHUNKS` for live analyses. Offline jobs pass nothing and wait for the quota (as implemented),
  and a local (private) model is never capped.
- `analyze()` result: add `"company_type": company_type(doc)` (import from `.india_profile`).
  This adds a key only; `PIPELINE_VERSION` stays the same (old samples still load; they just lack the key).

## 5. .streamlit/config.toml
`maxUploadSize = 100`

## 6. app.py
- Report-source radio: add `help="Upload works for any Indian annual report. NSE download is a shortcut that NSE sometimes blocks; US 10-Ks are supported too."`
- PDF uploader: add `help="Get it from nseindia.com / bseindia.com (Corporate filings → Annual reports) or the company's investor-relations page. Up to 100 MB."`
- In `page_reports()`, right after `st.header(analysis["title"])`:
```python
if analysis.get("company_type") == "financial":
    st.warning("This looks like a bank, NBFC or insurer. FinLens is tuned for non-financial companies, so "
               "some figures (e.g. revenue, operating cash flow) may be missing or defined differently.")
```

## 7. eval/run_eval_india.py
Already reads `eval/india_answer_key.csv` if present (overrides by symbol+metric). Confirm; if the current copy
lost that logic, restore it. Comment lines starting with `#` must be skipped.

## 8. README
India-first: one-line pitch "built for Indian annual reports"; data sources (Upload / NSE / US secondary);
scope (non-financial, text PDFs); Indian accuracy table first with before/after columns; US table secondary;
deployment note (pre-analysed Indian samples because NSE may block cloud servers).
