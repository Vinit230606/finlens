# 📊 FinLens: an AI annual-report analyst that checks its own numbers

**Live demo:** _add your Streamlit link here_ · **Stack:** Gemini · hybrid RAG · Streamlit · Python

LLMs are good at reading financial reports, but they also **invent numbers**, and in finance a made-up figure
is worse than no answer. FinLens reads an annual report (any text-based PDF, or a US company's latest 10-K
pulled live from SEC EDGAR), extracts the key financials, writes an analyst summary, finds red flags and answers
questions. **Every number it shows is checked against the source document by deterministic code.**

![FinLens overview (fictional test data)](docs/screenshot_test_data.png)
<sub>Screenshot uses the fictional test report from `tests/`. Green numbers are backed by the report; the red
"31%" was invented by the model and is flagged.</sub>

---

## What it does

| Feature | How |
|---|---|
| **Key figures** | Revenue, operating income, net income, diluted EPS, assets, liabilities, equity, cash, operating cash flow, capex (current and prior year), each with its page and a verbatim quote |
| **Ratios** | Growth, margins, ROE, ROA, leverage, cash conversion, free cash flow, **computed in Python** from verified figures only |
| **Balance-sheet check** | Assets = Liabilities + Equity, within 2% |
| **Analyst summary** | Headline, highlights, concerns; every number highlighted green (verified) or red (unbacked) |
| **Red flags** | Going concern, audit issues, material weaknesses, litigation, debt, related parties, impairments, concentration, governance; each must quote the report or it's removed |
| **Ask the report** | Cited Q&A with number and citation checks |
| **Sources** | Upload a PDF · SEC 10-K by ticker · pre-analysed samples (open instantly, zero API calls) |

## The core idea: the LLM reads, code verifies

```mermaid
flowchart LR
    A[Report<br/>PDF or SEC 10-K] --> B[Pages → chunks<br/>BM25 + embeddings]
    B --> C[LLM: copy figures<br/>+ page + quote]
    C --> D[✔ Code: is the number<br/>on that page?]
    D --> E[✔ Code: ratios +<br/>A = L + E check]
    E --> F[LLM: summary,<br/>red flags, Q&A]
    F --> G[✔ Code: check every<br/>number & quote]
    G --> H[UI: green / red<br/>highlights]
```

1. **Narrow extraction.** The model is told to *copy* each figure exactly as printed ("394,328", "(1,234)"),
   with the page number and a verbatim quote. It never converts units or calculates (structured JSON output via Pydantic).
2. **Value-on-page check.** Code parses the page and confirms the exact figure is printed there. If it isn't, the whole
   report is searched: `verified` (on cited page) · `relocated` (found elsewhere, citation fixed) · `unverified` (nowhere, so it's flagged and **excluded from every ratio**).
3. **Quote check.** Fuzzy text match, but every number inside the quote must match exactly
   (so "Cash … 450.0" fails against a page that says "Cash … 400.0").
4. **Arithmetic in code.** Unit multipliers (thousands/millions/crores…), growth rates, margins and ratios are
   computed in Python. A ratio whose inputs aren't verified is skipped with the reason shown.
5. **Narrative number check.** Every number in AI-written text must match (a) a number in the retrieved source
   excerpts, scaled only by units the report itself declares, (b) a verified figure, or (c) a computed ratio, with
   tolerance only for normal rounding ("$394.3 billion" ≈ 394,328 million). Anything else is shown in red.
6. **Red flags need receipts.** A flag whose quote can't be found in the report is removed and counted.

Supporting engineering:
- **Hybrid retrieval:** BM25+ keyword search and Gemini embeddings, merged with reciprocal rank fusion, to find the
  right statement pages in 300-page reports. Falls back to BM25 if embeddings fail.
- **Number parsing:** Western (1,234,567) and Indian (12,34,567) grouping, accounting negatives, ₹/$/€/£,
  %, thousand/million/billion/lakh/crore.
- **Resilience:** retry with backoff, Gemini model fallback chain, JSON repair retry.
- **Public-demo protection:** per-session and per-day AI call caps, cached analyses, preloaded samples.

## 📏 Evaluation

### 1. Number-checker stress test (offline, reproducible)
`python -m eval.checker_stress_test --trials 3000` generates random financial statements, then sentences citing
either true figures (in varied formats) or corrupted ones.

| Corruption | Detected |
|---|---|
| Small error (1–3%) | 98.6% |
| Medium error (3–10%) | 98.7% |
| Large error (10–60%) | 99.8% |
| Transposed digits | 100% |
| Wrong scale (×1000) | 100% |
| Invented percentage | 100% |
| **Overall** | **99.7%** |
| False alarms on true numbers | **0.02%** (1 in 6,000) |

Errors smaller than the rounding of the stated number (e.g. "$394 billion" for 394,328 million) are allowed by design.

### 2. Extraction accuracy vs SEC XBRL ground truth
Companies file machine-readable XBRL data with the SEC, which gives an answer key for every 10-K.
`python -m eval.run_eval` has FinLens read the 10-K **text** for 10 companies and compares each extracted figure with
the XBRL value (±0.5%). It also measures whether the verifier is right about itself:

| Metric | Result |
|---|---|
| Extraction accuracy | _run and fill in_ |
| Precision of "verified" figures | _run and fill in_ |
| Verifier catch rate (wrong figures flagged) | _run and fill in_ |
| Coverage (figures found) | _run and fill in_ |

### 3. Unit tests
`python -m pytest -q`: 26 offline tests (no key, no network), including a full pipeline run on a fictional report
with planted errors (an invented cash figure, a wrong-page citation, an invented percentage, a fake red flag), all
of which must be caught, plus a headless UI test.

## 🚀 Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # add GEMINI_API_KEY and SEC_USER_AGENT
streamlit run app.py
```

Pre-analyse sample reports so visitors can open them instantly (no API use):
```bash
python scripts/precompute.py --ticker AAPL --ticker KO --ticker NVDA
python scripts/precompute.py --pdf path/to/annual_report.pdf --title "Company Annual Report FY2025"
```

## ☁️ Deploy (Streamlit Community Cloud, free)
1. Push this repo to GitHub (public), **including** the `samples/` files from `precompute.py`.
2. Go to share.streamlit.io → **Create app** → pick the repo, branch `main`, main file `app.py`.
   Under *Advanced settings* choose Python 3.12.
3. In **Secrets**, paste the contents of `.streamlit/secrets.toml.example` with your real values.
4. Deploy, then put the link at the top of this README.

## ⚖️ Design trade-offs
- **Copy, don't compute:** asking the model only to copy figures makes verification possible, at the cost of
  needing code for every derived number.
- **Strict number matching:** a few correctly rounded paraphrases may be flagged red; we prefer a false alarm to a
  silent error.
- **10 headline figures, not the full statements:** enough for core ratios and an honest evaluation; segment data
  and notes are out of scope.
- **Text PDFs only:** scanned reports would need OCR.

## 🚧 Limitations & next steps
- Banks and insurers use different statement layouts (e.g. no "revenue" line); extraction prompts are tuned for
  operating companies.
- Q&A answers are checked for numbers and citations, not for the correctness of the reasoning itself.
- Next: multi-year trends, peer comparison, segment extraction, OCR for scanned PDFs.

---
*FinLens is a research and education tool. Figures are extracted automatically and may be wrong. Not investment advice.*
