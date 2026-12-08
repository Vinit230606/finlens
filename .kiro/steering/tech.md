---
inclusion: always
---

# Tech stack & commands

- **Python 3.12** (also the version selected on Streamlit Community Cloud). Cross-platform; the developer uses Windows + PowerShell.
- **UI:** Streamlit (`app.py`), deployed on Streamlit Community Cloud (free; secrets in the app's Secrets panel).
- **LLM:** Gemini via `google-genai` (`from google import genai`). Structured output with
  `response_mime_type="application/json"` + `response_schema=<Pydantic model>`, parsed with `model_validate_json`.
  Model names only from `GEMINI_MODELS` (fallback chain). Embeddings: `EMBED_MODEL` (default `gemini-embedding-001`).
- **Retrieval:** `rank-bm25` (BM25Plus) + numpy cosine over embeddings, fused with RRF. No vector DB needed.
- **Parsing:** `pymupdf` for PDFs; `beautifulsoup4` + `lxml` for SEC HTML.
- **Data:** SEC EDGAR (submissions, archives, XBRL companyfacts) via `requests` with `SEC_USER_AGENT`; ≤ 10 req/s.
- **Do NOT add:** LangChain/LlamaIndex, vector databases, PyTorch/sentence-transformers (memory limit on the free
  host), paid APIs, any OCR stack today.

## Configuration
`finlens/config.py` reads env vars, `.env` (local) or `st.secrets` (cloud). Keys: `GEMINI_API_KEY`,
`SEC_USER_AGENT`, `GEMINI_MODELS`, `EMBED_MODEL`, `USE_EMBEDDINGS`, `MAX_CALLS_PER_SESSION`, `MAX_CALLS_PER_DAY`,
`MAX_PAGES`, `SAMPLES_DIR`. Never hard-code keys or model names; never commit `.env` or `.streamlit/secrets.toml`.

## Commands
```powershell
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
python -m pytest -q                                   # must stay green
python -m eval.checker_stress_test --trials 3000      # offline
python -m eval.run_eval --delay 5                     # needs keys + internet
python scripts/precompute.py --ticker AAPL --ticker KO
python scripts/precompute.py --pdf <file.pdf> --title "<Company> Annual Report FY2025"
```
