---
inclusion: always
---

# India focus: data sources and rules

FinLens now targets **Indian listed companies** first. US 10-Ks via SEC EDGAR stay as a secondary option.

## What replaces what
| Purpose | US (before) | India (now) |
|---|---|---|
| Annual report | SEC EDGAR 10-K (HTML) | **NSE annual report PDF** (`finlens/india.py`: `NSEClient`, `load_nse_annual_report`) or user upload |
| Company ID | Ticker → CIK | **NSE symbol** (TCS, INFY, RELIANCE…) |
| Answer key for evaluation | SEC XBRL `companyfacts` | **Year-end results filing in XBRL/iXBRL** filed with NSE/BSE (SEBI LODR Reg. 33), "Integrated Filing - Financials" (`finlens/india_xbrl.py`) |
| Eval runner | `eval/run_eval.py` | `eval/run_eval_india.py` + `eval/india_cases.csv` |

## Rules
- NSE's JSON endpoint is **unofficial**: always warm up cookies (`NSEClient._warm`), keep browser-like headers,
  cache listings and downloads under `.cache/nse`, and on any failure show the manual link
  (`india.manual_link(symbol)`) so the user can download the PDF and upload it. Never retry in a tight loop.
- NSE may block cloud servers: the deployed demo must rely on **pre-analysed samples** made locally with
  `python scripts/precompute.py --nse TCS --nse INFY`.
- Indian reports contain **both standalone and consolidated** statements; FinLens extracts consolidated, so the
  answer key must be the **consolidated** results filing (`filing.info["basis"]`).
- Indian results XBRL has **no standard operating-income line**: `operating_income` has no ground truth; don't invent one.
- XBRL values are in full rupees (the `scale` attribute is applied, e.g. lakhs → ×10^5); EPS is per share. Compare
  with FinLens' normalised values at ±0.5%; never loosen the tolerance.
- Concept names in `india_xbrl.CONCEPTS` must be confirmed on real filings with `python -m eval.inspect_xbrl`.
  Add variants; don't remove the fictional test fixture's names.
- The test fixture `tests/fixtures/sample_results_ixbrl.html` is **fictional** data; never replace it with a real filing.
