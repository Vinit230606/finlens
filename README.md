# 📊 FinLens: verified AI for Indian annual reports

**Website:** https://vinit230606.github.io/finlens/ · **Live app:** https://finlens-egewuhlweazygyvvgknpgl.streamlit.app/ · **Stack:** Gemini / local Ollama · hybrid RAG · Streamlit · openpyxl

**Built for Indian annual reports.** LLMs read financial reports well, but they also **invent numbers**, and in
finance a made-up figure is worse than no answer. FinLens reads an Indian listed company's annual report, extracts
the key financials from the **consolidated** statements, writes an analyst summary, finds red flags, answers
questions and builds a starter Excel model. **Every number it shows is checked against the report by deterministic
code**: green means backed by the report, red means not found.

![FinLens overview (fictional test data)](docs/screenshot_test_data.png)
<sub>Screenshot uses the fictional test report from `tests/`. Green numbers are backed by the report; the red
"31%" was invented by the model and is flagged.</sub>

---

## Where reports come from

| Source | How | Reliability |
|---|---|---|
| **Upload a PDF** | Any Indian annual report (from nseindia.com / bseindia.com → Corporate filings → Annual reports, or the company's investor-relations page), up to 600 pages and 100 MB | Always works (text PDFs; scanned PDFs get a clear error) |
| **NSE company (India)** | Type an NSE symbol (TCS, INFY, MARUTI…) → pick the year → FinLens downloads the report from NSE | Works from Indian connections; NSE's endpoint is unofficial and often blocks cloud servers, so the app shows a manual download link on any failure |
| **US 10-K (SEC)** | Type a US ticker; the latest 10-K is fetched from SEC EDGAR | Secondary source |
| **Sample reports** | Pre-analysed FY2025-26 annual reports of TCS, Infosys and Maruti Suzuki, with full statements for the Excel model | Open instantly, no AI calls (this is what the hosted demo relies on) |

**Scope:** non-financial companies (IT, FMCG, paints, auto, pharma, cement…). Banks, NBFCs and insurers use
different statement formats; FinLens detects them and shows a warning instead of faking figures.

## Two workspaces

### 📊 Report analyst
- **10 key figures × 2 years** (revenue from operations, operating income, profit attributable to owners, diluted
  EPS, total assets, total liabilities, total equity incl. non-controlling interests, cash, operating cash flow,
  capex), each with its page and a verbatim quote, **verified on its page**
- **Consolidated first:** Indian reports contain both standalone and consolidated statements; retrieval is steered
  to the consolidated statement pages, and the Financials tab shows the basis and pages used
- **Ratios in code** (growth, margins, ROE/ROA, leverage, cash conversion, FCF) and an Assets = Liabilities + Equity check
- **Analyst summary** with every number highlighted green/red; **red flags** that must quote the report
- **Cited Q&A** with number and citation checks
- **⬇️ Excel starter model:** Key Figures (verified values only), live-formula Ratios, 5-year driver Projections, DCF,
  line-by-line Income Statement / Balance Sheet / Cash Flow (each value checked), AI Insights. Colour
  conventions: blue inputs, black formulas, green links, yellow assumptions, red = not found in the report.

### 💬 Finance assistant
A chat copilot for finance concepts, loans, SIPs, retirement, valuation and the report you've loaded.
- **13 calculators in code:** EMI, SIP (with step-up), required SIP, lump sum, CAGR, inflation, retirement corpus,
  NPV, IRR, FD maturity, valuation multiples, emergency fund, debt-to-income
- **Knowledge base** of 63 finance concepts (statements, ratios, valuation, red flags, Indian personal finance),
  with no hard-coded tax rates that go stale
- **Backend-agnostic agent loop:** the model returns one JSON step at a time (use a tool / answer), so the same
  agent runs on Gemini or a small local model
- **Number checks:** every number in an answer must come from the question, a tool result or a source

## 🔒 Two AI modes

| | ☁️ Cloud (Gemini) | 🔒 Private (local Ollama) |
|---|---|---|
| Where the AI runs | Google's servers | Your computer |
| Report text and questions | Sent to Gemini | Never leave the machine |
| If the AI isn't available | Error message | Setup instructions; **never falls back to the cloud** |
| Best for | Public reports, the hosted demo | Confidential reports |

Private mode needs FinLens running locally with Ollama (see *Run locally*). Its "no cloud fallback" rule is covered
by a UI test and was checked with a real local model (`qwen2.5:3b`). The accuracy cost of a small local model is
measured below.

## 🧠 How it works: the LLM reads, code verifies

```mermaid
flowchart LR
    A[Annual report<br/>PDF / NSE / 10-K] --> B[Pages → chunks<br/>BM25 + embeddings]
    B --> C[Consolidated<br/>statement pages first]
    C --> D[LLM: copy figures<br/>+ page + quote]
    D --> E[✔ Code: is the number<br/>on that page?]
    E --> F[✔ Code: units, ratios,<br/>A = L + E]
    F --> G[LLM: summary,<br/>red flags, Q&A]
    G --> H[✔ Code: check every<br/>number & quote]
    H --> I[UI + Excel:<br/>green / red]
```

1. **Copy, don't compute.** The model copies each figure exactly as printed ("1,82,372", "(1,467.02)") with the page
   and a verbatim quote (structured JSON via Pydantic). It never converts units or calculates.
2. **Value-on-page check.** Code confirms the exact figure is printed on the cited page: `verified` · `relocated`
   (elsewhere; citation fixed) · `unverified` (nowhere; flagged and **excluded from every ratio** and from the Excel
   Key Figures).
3. **Number-aware quote check.** Fuzzy text match, but every number inside the quote must match exactly.
4. **Arithmetic in code.** ₹ crore / lakh, thousands, millions: the statement's declared unit is applied in Python,
   as are growth rates, margins and ratios. A ratio with an unverified input is skipped and the reason shown.
5. **Narrative number check.** Every number in AI-written text must match the retrieved excerpts (scaled only by
   units the report declares), a verified figure, a computed ratio or a tool result, with tolerance only for rounding.
6. **Red flags need receipts.** A flag whose quote can't be found in the report is removed and counted.

**Indian-report handling:** Indian (12,34,567) and Western grouping; ₹ symbols that PDF text extraction turns into
"H" or "`"; "(₹ in crore)" unit headers; typographic ligatures in headings ("Proﬁt"); standalone vs consolidated
statements; financial-company detection.

**Supporting engineering:** hybrid retrieval (BM25+ and Gemini embeddings, reciprocal rank fusion, BM25 fallback),
Gemini model fallback chain with quota-aware retries, JSON repair retry, per-session and per-day call caps.

## 📏 Evaluation

### 1. Extraction accuracy on Indian companies (main result)
The answer key is each company's own **consolidated** FY2026 results filing in XBRL, filed with NSE under SEBI LODR
("Integrated Filing - Financials"). `python -m eval.run_eval_india` downloads each annual report PDF from NSE, has
FinLens read it like a human would, and compares every extracted figure with the filed value at **±0.5%**.
Companies: TCS, Infosys, HCLTech, Wipro, Hindustan Unilever, ITC, Asian Paints, Maruti Suzuki, Sun Pharma, Titan,
UltraTech Cement (Nestlé India is listed, but NSE's FY2026 file is a broken PDF).

| Metric | Before | After |
|---|---|---|
| Companies scored | 8 | **11** |
| Figures with an answer key | 72 | **99** |
| Extraction accuracy (±0.5%) | 84.7% | **91.9%** |
| Precision of "verified" figures | 92.4% | **98.9%** |
| Coverage (figure found) | 91.7% | 92.9% |

| Figure | Before | After |
|---|---|---|
| Revenue from operations | 87.5% | 100% |
| Profit attributable to owners | 87.5% | 100% |
| Diluted EPS | 75.0% | 100% |
| Total assets | 100% | 100% |
| Total equity | 100% | 100% |
| Cash and cash equivalents | 100% | 100% |
| Operating cash flow | 100% | 100% |
| Capex | 75.0% | 90.9% |
| Total liabilities | 37.5% | 36.4% |

*Before* is the first run; *after* follows fixes found from its misses: a ligature in ITC's "Consolidated
Statement of Proﬁt and Loss" (the standalone P&L had been used), the lost ₹ glyph in Hindustan Unilever's EPS
("H64.00"), and HCLTech's consolidated statements starting after p. 400. Operating income has no standard concept
in Indian results XBRL, so it isn't scored.

What's left (details in `docs/eval_india_analysis.md`):
- **Total liabilities (7 of 8 misses):** Indian balance sheets print no "Total liabilities" line, only non-current
  and current subtotals. FinLens reports *not found* rather than calculating.
- **Asian Paints capex:** FinLens copied the ₹1,467.02 Cr printed in the cash flow statement; the XBRL concept
  gives ₹1,487.32 Cr (a definition difference). It's the only wrong figure marked verified.

Honest notes: the two runs don't cover the same companies, because Gemini returned 503 "high demand" errors for
some companies in each run (ITC was re-run on its own). Model `gemini-3.5-flash-lite`; keyword-only retrieval,
because each Indian report has 1,000+ chunks and the free embedding quota is 1,000 a day. Tables:
`docs/eval_india_baseline.md`, `docs/eval_india_after.md`.

### 2. US 10-Ks vs SEC XBRL (secondary)
`python -m eval.run_eval` does the same for the latest 10-Ks of 10 US companies (Apple, Microsoft, NVIDIA,
Coca-Cola, P&G, J&J, Walmart, Nike, Intel, Cisco) against the XBRL data they filed with the SEC (`companyfacts`), ±0.5%.

| Metric | Before | After |
|---|---|---|
| Figures with an answer key | 92 | 92 |
| Extraction accuracy (±0.5%) | 94.6% | **100%** |
| Precision of "verified" figures | 100% | **100%** |
| Coverage (figure found) | 94.6% | **100%** |

All 5 misses in the first run were figures *not found*, never wrong ones. Two page-selection bugs caused them:
- **J&J:** contents-page lines such as "Consolidated statements of cash flows | 47" were taken for statement headings.
- **Microsoft:** its cash flow statement starts at the bottom of a page, and retrieval ranked only the continuation page.

Both are fixed with regression tests (`docs/eval_us_before.md`, `docs/eval_us_after.md`). Model
`gemini-3.5-flash-lite`, keyword-only retrieval. Total equity is scored as equity including non-controlling
interests (XBRL `StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest`, falling back to
`StockholdersEquity`), the same definition as the Indian answer key. Figures a company doesn't tag in XBRL (e.g.
`Liabilities` for Coca-Cola) are skipped, never guessed.

### 3. Number-checker stress test (offline, reproducible)
`python -m eval.checker_stress_test --trials 3000` generates random statements, then sentences citing either true
figures (in varied formats) or corrupted ones.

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

Errors smaller than the rounding of the stated number are allowed by design.

### 4. Finance assistant
`python -m eval.assistant_eval --mode cloud` / `--mode private`: 15 questions with known answers (EMI, SIP, CAGR,
IRR, NPV, FD, inflation, P/E, concepts).

| Metric | ☁️ Cloud (`gemini-3.5-flash-lite`) | 🔒 Private (`qwen2.5:3b`, 4 GB laptop GPU) |
|---|---|---|
| Tool selection | 86.7% | 100% |
| Numeric answer accuracy | 100% | 61.5% |
| Answers with unbacked numbers (shown red) | 13.3% | 6.7% |
| Average seconds per answer | 24.3 | 12.7 |

The 2 answers with unbacked numbers were both caught by the checker:
- **Inflation question:** the model gave the correct ₹89,542 without calling the calculator.
- **Debt-to-income question:** the model added a "40%" rule of thumb that no tool supplied.

Details are in `docs/eval_assistant_cloud.md`.

The small local model always picks the right calculator, but 5 of its 13 numeric answers are wrong. Two of them
passed wrong inputs to the calculator (₹1 lakh for "₹10 lakh"), so the numbers are tool results and show green,
and the mistake is only visible in the tool-call trace. Two gave no answer. On TCS extraction it scored 5 of 9, and 2 of its wrong figures were still
marked verified, because they really are printed on the page, just in the wrong row or year. On a 4 GB GPU, private
mode protects privacy but costs accuracy; use a 7B+ model with more VRAM, or cloud mode, for real analysis. Details:
`docs/eval_private_mode.md`.

### 5. Tests
`python -m pytest -q`: 80 offline tests (no key, no network, fictional data only; one Excel recalculation test
runs only where LibreOffice is installed), including a full pipeline run on a
fictional report with planted errors (an invented cash figure, a wrong-page citation, an invented percentage, a
fake red flag), all of which must be caught; regression tests for every bug found on real reports; and headless
UI tests (including "private mode never calls the cloud").

## 🚀 Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # add GEMINI_API_KEY and SEC_USER_AGENT
streamlit run app.py
```

**Private mode:** install [Ollama](https://ollama.com), then
```bash
ollama pull qwen2.5:3b          # chat model, 1.9 GB: fits a 4 GB GPU (use qwen2.5:7b with 8 GB+ VRAM)
ollama pull nomic-embed-text    # embeddings
```
and pick **🔒 Private (local AI)** in the sidebar (or set `DEFAULT_MODE=private`).

**Free-tier limits** (Gemini, as observed): Flash models allow 20 requests a day, so Flash-Lite is first in
`GEMINI_MODELS`. Embeddings allow 100 texts a minute and 1,000 a day, so live analyses of documents with more than
`EMBED_MAX_CHUNKS` (100) chunks use keyword-only retrieval. One analysis is 5 AI calls (8 with full statements for
the Excel model).

**Samples** (open instantly, no AI calls), made locally because NSE may block cloud servers:
```bash
python scripts/precompute.py --nse TCS:2026 --nse INFY:2026 --nse MARUTI:2026
python scripts/precompute.py --pdf reports/<file>.pdf --title "<Company> Annual Report FY2026"
python scripts/precompute.py --ticker AAPL
```

**Evaluation:**
```bash
python -m eval.run_eval_india --delay 5                # India (eval/india_cases.csv)
python -m eval.run_eval_india --symbols ITC,TCS        # a subset
python -m eval.inspect_xbrl <results.xml> --truth      # what the answer key picks from a filing
```
`eval/india_answer_key.csv` lets you add hand-checked figures that override the XBRL values.

## ☁️ Deploy (Streamlit Community Cloud, free)
1. Push to a public GitHub repo, **including `samples/`** (the hosted demo relies on the pre-analysed Indian samples).
2. share.streamlit.io → **Create app** → repo, branch `main`, file `app.py`; Advanced settings → Python 3.12.
3. **Secrets:** paste `.streamlit/secrets.toml.example` with real values.

## 📂 Structure
```
app.py                    Streamlit UI: AI mode switch + 2 workspaces
finlens/
  documents.py            PDF / SEC HTML → pages → chunks
  numbers.py              number parsing (₹/$, lakh/crore, (negatives), %, lost ₹ glyphs), tolerance, formatting
  retrieval.py            BM25+ + embeddings, reciprocal rank fusion
  llm.py                  GeminiLLM + OllamaLLM (same interface), budgets, quota-aware retries, fallback
  extraction.py           key-figure extraction (copy, don't compute), consolidated-first page selection
  india.py                NSE annual-report listing and download
  india_profile.py        consolidated statement pages, financial-company detection
  india_xbrl.py           Indian results XBRL / iXBRL → answer key
  verification.py         value-on-page, quote and narrative number checks
  analysis.py             ratios + balance-sheet identity (code only)
  insights.py / qa.py     summary, red flags, cited Q&A (+ checks)
  statements.py           full statements, line by line (+ checks)
  excel_model.py          starter Excel model with live formulas
  finance_tools.py        13 finance calculators
  knowledge.py + data/    63-concept finance knowledge base
  assistant.py            backend-agnostic tool-using agent
  edgar.py                SEC EDGAR 10-K + XBRL ground truth
eval/                     India and US extraction evals, XBRL inspector, stress test, assistant eval
tests/                    80 offline tests (fictional data only)
docs/                     real-run log, eval tables and miss analysis
.kiro/                    steering + specs for spec-driven development
```

## ⚖️ Trade-offs
- **Copy, don't compute:** verification is only possible because the model copies; the cost is that a figure the
  report doesn't print (Indian total liabilities) is reported as not found.
- **Strict checks over smooth text:** a correctly rounded paraphrase is occasionally flagged red; a false alarm is
  better than a silent error.
- **Keyword retrieval for big reports:** the free embedding quota can't cover 1,000+-chunk Indian reports live;
  consolidated-first page selection keeps extraction accurate without it.
- **Scope:** text PDFs only (no OCR); non-financial companies; 10 headline figures plus full statements for Excel.

## 🚧 Limitations & next steps
- Total liabilities for Indian reports (sum of verified subtotals in code), banks/NBFCs/insurers, OCR for scanned
  PDFs, multi-year trends, peer comparison.
- Q&A answers are checked for numbers and citations, not for the correctness of the reasoning itself.

---
*FinLens is a research and education tool. Figures are extracted automatically and may be wrong. Not investment,
tax or financial advice.*
