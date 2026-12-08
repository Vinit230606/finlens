"""Offline tests: no API key, no network."""
from __future__ import annotations

import json

import numpy as np
import pytest

from finlens.analysis import balance_sheet_identity, compute_ratios
from finlens.documents import chunk_pages, html_to_text, load_html, load_pdf, split_into_pages
from finlens.edgar import ground_truth, latest_10k
from finlens.llm import Budget, BudgetExceeded
from finlens.numbers import find_numbers, human, parse_number
from finlens.pipeline import analyze, build_retriever, list_bundles, load_bundle, save_bundle
from finlens.qa import answer_question
from finlens.retrieval import Retriever
from finlens.verification import build_pool, check_text, highlight_html, verify_quote, verify_value_on_page


# --------------------------------------------------------------------------
# numbers
# --------------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("394,328", 394328.0), ("(1,234.5)", -1234.5), ("₹ 12,34,567", 1234567.0),
    ("—", 0.0), ("Rs. 5,000", 5000.0), ("-45.2", -45.2), (None, None), ("n/a", None),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_find_numbers_scales_percent_years():
    ms = {m.raw: m for m in find_numbers("Revenue $394.3 billion, up 2.8% in 2024; ₹1,234 crore; 3 risks")}
    assert ms["$394.3 billion"].value == pytest.approx(394.3e9)
    assert ms["2.8%"].is_percent
    assert ms["2024"].is_year and not ms["2024"].is_financial
    assert ms["₹1,234 crore"].value == pytest.approx(1.234e10)
    assert not ms["3"].is_financial


def test_human_format():
    assert human(394.328e9, "USD") == "$394.33B"
    assert human(1.2345e10, "INR") == "₹1,234.5 Cr"
    assert human(6.11, "USD", per_share=True) == "$6.11/share"
    assert human(None) == "—"


# --------------------------------------------------------------------------
# documents
# --------------------------------------------------------------------------
def test_load_pdf_pages(report_pdf):
    doc = load_pdf(report_pdf, "Example")
    assert len(doc.pages) == 6
    assert "Total revenue" in doc.page(3).text
    assert all(c.page in range(1, 7) for c in doc.chunks)
    assert doc.doc_id == load_pdf(report_pdf, "x").doc_id  # stable hash


def test_html_loader_tables_and_hidden_xbrl():
    html = """<html><body><div style="display:none">ix hidden 999,999</div>
    <p>Item 7. Management's Discussion</p>
    <table><tr><td>Total net sales</td><td>$</td><td>394,328</td><td>$</td><td>383,285</td></tr></table>
    </body></html>"""
    text = html_to_text(html)
    assert "999,999" not in text
    assert "Total net sales | 394,328 | 383,285" in text
    doc = load_html(html, "t")
    assert "Item 7" in doc.pages[0].label


def test_split_pages_and_chunks():
    pages = split_into_pages("\n".join(f"line {i} " + "x" * 90 for i in range(200)), target_chars=3000)
    assert len(pages) >= 6 and all(len(p.text) <= 3200 for p in pages)
    chunks = chunk_pages(pages, size=500, overlap=100)
    assert {c.page for c in chunks} == {p.number for p in pages}


# --------------------------------------------------------------------------
# verification
# --------------------------------------------------------------------------
def test_verify_value_statuses(report_pdf):
    doc = load_pdf(report_pdf, "Example")
    assert verify_value_on_page(1250.0, 3, doc) == ("verified", 3)
    assert verify_value_on_page(320.0, 3, doc) == ("relocated", 5)
    assert verify_value_on_page(450.0, 4, doc) == ("unverified", 4)
    assert verify_value_on_page(None, 4, doc) == ("missing", None)


def test_verify_quote_fuzzy():
    page = "The Company is a defendant in a patent lawsuit filed by a competitor seeking damages of $75 million."
    assert verify_quote("defendant in a patent lawsuit filed by a competitor", page)
    assert verify_quote("The company is a defendant in a patent law suit filed by a competitor", page)
    assert not verify_quote("substantial doubt about ability to continue as a going concern", page)
    assert not verify_quote("seeking damages of $95 million", page)   # right words, wrong number


def test_check_text_against_pool():
    pool = build_pool(["Total revenue | 1,250.0 | 1,100.0 (in millions)"], figures=[210e6],
                      ratios=[(0.24, "%"), (1.52, "x")])
    checks = {c.raw: c for c in check_text(
        "Revenue was $1.25 billion [p. 3], net income $210 million, margin 24.0%, debt up 31%, OCF 1.52x.",
        pool)}
    assert checks["$1.25 billion"].verified
    assert checks["$210 million"].verified
    assert checks["24.0%"].verified
    assert not checks["31%"].verified
    assert "3" not in checks  # page citation skipped
    html = highlight_html("debt up 31%", check_text("debt up 31%", pool))
    assert 'class="num-bad"' in html


def test_percent_backed_by_rate_row_without_percent_sign():
    # Regression (AAPL 10-K p. 36): the table prints "Effective tax rate | 17.0 | 15.6 | 24.1" with no %,
    # so the summary's correct "17.0%" and "15.6%" were shown red.
    source = ("Provision for income taxes | 27,062 | 20,719 | 29,749\n"
              "Effective tax rate | 17.0 | 15.6 | 24.1\n"
              "Units shipped | 18.0 | 12.5")
    pool = build_pool([source])
    ok = {c.raw: c.verified for c in check_text(
        "The effective tax rate rose to 17.0% from 15.6%; not 18.0% or 12.5%.", pool)}
    assert ok == {"17.0%": True, "15.6%": True, "18.0%": False, "12.5%": False}

    # Regression (KO 10-K p. 64): segment shares in a table introduced as "a percentage of" revenues.
    source = ("Information about our net operating revenues by operating segment as a percentage of Company net "
              "operating revenues is as follows:\nYear Ended December 31, | 2025 | 2024\n"
              "EMEA | 22.6 | 21.8\nNorth America | 40.8 | 40.1\n"
              "Unit case volume grew in the following markets:\nEMEA | 33.5 | 32.0")
    ok = {c.raw: c.verified for c in check_text(
        "EMEA was 22.6% of revenues (21.8% in 2024) and North America 40.8%; volume grew 33.5%.",
        build_pool([source]))}
    assert ok == {"22.6%": True, "21.8%": True, "40.8%": True, "33.5%": False}


def test_rounding_tolerance():
    pool = build_pool(["Total net sales 394,328 (in millions)"])
    ok = {c.raw: c.verified for c in check_text("Sales of $394.3 billion or $394 billion; not $401 billion", pool)}
    assert ok == {"$394.3 billion": True, "$394 billion": True, "$401 billion": False}


# --------------------------------------------------------------------------
# retrieval
# --------------------------------------------------------------------------
def test_bm25_finds_statement_pages(report_pdf):
    doc = load_pdf(report_pdf, "Example")
    r = Retriever(doc.chunks)
    assert r.mode == "bm25"
    assert r.search_pages(["consolidated balance sheets total assets total liabilities"], k_pages=1) == [4]


def test_hybrid_with_fake_embedder(report_pdf):
    doc = load_pdf(report_pdf, "Example")

    legal = ("lawsuit", "legal", "dispute", "litigation", "defendant")

    def embed(texts, task):  # toy "semantic" space: legal-ness vs everything else
        v = np.array([[sum(t.lower().count(w) for w in legal) + 0.01, 0.2] for t in texts], float)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    r = Retriever(doc.chunks, embedder=embed)
    assert r.mode == "hybrid"
    assert r.search("legal dispute with a rival", 1)[0][0].page == 6

    def broken(texts, task):
        raise RuntimeError("quota")

    assert Retriever(doc.chunks, embedder=broken).mode == "bm25"  # graceful fallback


def _quota_error(message: str = "Embed content requests per minute limit exceeded"):
    from google.genai import errors

    return errors.ClientError(429, {"error": {"code": 429, "message": message, "status": "RESOURCE_EXHAUSTED"}})


class _FakeEmbedModels:
    """Stands in for client.models: fails with the given errors first, then succeeds."""

    def __init__(self, failures):
        self.failures = list(failures)
        self.calls = 0

    def embed_content(self, model, contents, config):
        from types import SimpleNamespace

        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0, 0.0]) for _ in contents])


def _llm_with_fake_embeddings(monkeypatch, failures, wait):
    from types import SimpleNamespace

    from finlens import llm as llm_mod

    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    llm = llm_mod.GeminiLLM(api_key="test-key", daily=None, wait_for_quota=wait)
    models = _FakeEmbedModels(failures)
    llm.client = SimpleNamespace(models=models)
    return llm, models


def test_income_queries_cover_statements_of_income_naming():
    # Regression (KO 10-K): the income queries all said "statements of operations" / "net sales", so in the
    # 156-page filing the "CONSOLIDATED STATEMENTS OF INCOME" page (with "Net Operating Revenues") fell out of
    # the top 4 and no income-statement figure was extracted. That ranking failure needs the whole filing to
    # reproduce (small corpora distort BM25 IDF), so this guards the fix itself: a query in the
    # "statements of income" naming exists and ranks the statement first among snippets of the pages that
    # outranked it (KO pp. 84, 64, 73). Real-filing result: docs/real_run_log.md.
    from finlens.documents import Document, Page
    from finlens.extraction import GROUPS

    statement = ("THE COCA-COLA COMPANY AND SUBSIDIARIES\nCONSOLIDATED STATEMENTS OF INCOME\n"
                 "(In millions except per share data)\nYear Ended December 31, | 2025 | 2024 | 2023\n"
                 "Net Operating Revenues | 47,941 | 47,061 | 45,754\nGross Profit | 29,544 | 28,737 | 27,234\n"
                 "Operating Income | 13,762 | 9,992 | 11,311\nConsolidated Net Income | 13,181 | 10,649 | 10,703\n"
                 "Diluted Net Income Per Share | 3.04 | 2.46 | 2.47")
    notes = [
        "We exclude from net operating revenues the tax amounts imposed on revenue-producing transactions that "
        "were collected from our customers. Such amounts are recorded in our consolidated balance sheet.",
        "The impact of acquisitions and divestitures is the difference between the change in net operating "
        "revenues and the change in what our net operating revenues would have been.",
        "Basic net income per share and diluted net income per share are calculated using the weighted-average "
        "number of shares. Earnings per share diluted excludes antidilutive stock options.",
    ]
    pages = [Page(i + 1, t) for i, t in enumerate(notes)] + [Page(len(notes) + 1, statement)]
    r = Retriever(Document(doc_id="t", title="t", source="sec-10k", pages=pages).chunks)
    income_style = [q for q in GROUPS["income"]["queries"] if "statements of income" in q]
    assert income_style and r.search(income_style[0], 1)[0][0].page == len(pages)


def test_embed_waits_out_per_minute_quota_when_asked(monkeypatch):
    # Regression (AAPL 10-K, 283 chunks): the free tier allows 100 embedded texts per minute; retrying
    # after 3 s and 6 s stayed inside the same minute, so retrieval silently fell back to BM25.
    llm, models = _llm_with_fake_embeddings(monkeypatch, [_quota_error()], wait=True)
    vecs = llm.embed(["a", "b"])
    assert vecs.shape == (2, 2) and models.calls == 2 and llm.quota_waits == 1


def test_embed_fails_fast_on_quota_for_live_use_and_on_daily_quota(monkeypatch):
    llm, models = _llm_with_fake_embeddings(monkeypatch, [_quota_error()], wait=False)
    with pytest.raises(Exception):
        llm.embed(["a"])
    assert models.calls == 1                  # no pointless retries inside the same minute

    llm, models = _llm_with_fake_embeddings(
        monkeypatch, [_quota_error("Embed content requests per day limit exceeded")], wait=True)
    with pytest.raises(Exception):
        llm.embed(["a"])
    assert models.calls == 1 and llm.quota_waits == 0   # waiting can't fix a daily quota


def test_generate_returns_to_preferred_model_after_transient_outage(monkeypatch):
    # Regression (eval run on KO, AAPL, NVDA): one 503 on the first model made every later call start from the
    # fallbacks, and the AAPL call failed with "All Gemini models are unavailable" when the last one was busy.
    from types import SimpleNamespace

    from google.genai import errors

    from finlens import llm as llm_mod

    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    llm = llm_mod.GeminiLLM(api_key="test-key", models=["best", "lite"], daily=None)
    busy = errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
    script = {"best": [busy, busy, busy], "lite": []}
    used = []

    def generate_content(model, contents, config):
        used.append(model)
        if script[model]:
            raise script[model].pop(0)
        return SimpleNamespace(text="{}")

    llm.client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    llm._generate("q1", None)
    assert llm.last_model == "lite"
    llm._generate("q2", None)
    assert llm.last_model == "best" and used[-1] == "best"


def test_generate_skips_models_whose_daily_quota_is_gone(monkeypatch):
    # Regression (8 Dec India run): the Flash models hit "requests per day ... limit: 20"; every later call
    # still retried them with 3 s + 6 s sleeps before reaching the model that worked.
    from types import SimpleNamespace

    from google.genai import errors

    from finlens import llm as llm_mod

    sleeps = []
    monkeypatch.setattr(llm_mod.time, "sleep", sleeps.append)
    llm = llm_mod.GeminiLLM(api_key="test-key", models=["flash", "lite"], daily=None)
    daily = errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                                               "message": "Generate content requests per day limit exceeded"}})
    used = []

    def generate_content(model, contents, config):
        used.append(model)
        if model == "flash":
            raise daily
        return SimpleNamespace(text="{}")

    llm.client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    llm._generate("q1", None)
    llm._generate("q2", None)
    assert used == ["flash", "lite", "lite"] and sleeps == [] and llm.exhausted == {"flash"}


def test_build_retriever_skips_embeddings_over_live_quota(report_pdf):
    doc = load_pdf(report_pdf, "Example")
    calls = []

    class EmbedLLM:
        def embed(self, texts, task):
            calls.append(len(texts))
            return np.ones((len(texts), 2)) / np.sqrt(2)

    r = build_retriever(doc, EmbedLLM(), max_embed_chunks=len(doc.chunks) - 1)
    assert r.mode == "bm25" and not calls and "EMBED_MAX_CHUNKS" in r.note
    assert build_retriever(doc, EmbedLLM(), max_embed_chunks=len(doc.chunks)).mode == "hybrid"

    class LocalLLM(EmbedLLM):   # the cap is a Gemini free-tier limit; a local model has none
        private = True

    assert build_retriever(doc, LocalLLM(), max_embed_chunks=1).mode == "hybrid"

    def quota(texts, task):
        raise _quota_error()

    assert Retriever(doc.chunks, embedder=quota).note == "embedding quota reached"

    def daily(texts, task):
        raise _quota_error("Embed content requests per day limit exceeded on Free Tier")

    assert Retriever(doc.chunks, embedder=daily).note == "daily embedding quota reached"


# --------------------------------------------------------------------------
# ratios
# --------------------------------------------------------------------------
def test_pipeline_end_to_end(report_pdf, fake_llm, tmp_path):
    doc = load_pdf(report_pdf, "Example Corp (fictional)")
    result = analyze(doc, fake_llm)
    metrics = {m["key"]: m for m in result["metrics"]}

    assert metrics["revenue"]["current"] == pytest.approx(1.25e9)
    assert metrics["revenue"]["status"] == "verified" and metrics["revenue"]["quote_ok"]
    assert metrics["eps_diluted"]["current"] == pytest.approx(2.10)          # per-share not scaled
    assert metrics["operating_cash_flow"]["status"] == "relocated"
    assert metrics["operating_cash_flow"]["page"] == 5
    assert metrics["cash"]["status"] == "unverified"                         # hallucination caught
    assert metrics["cash"]["quote_ok"] is False
    assert metrics["capex"]["current"] == pytest.approx(90e6)                # stored positive

    ratios = {r["key"]: r for r in result["ratios"]}
    assert ratios["revenue_growth"]["value"] == pytest.approx(150 / 1100)
    assert ratios["operating_margin"]["value"] == pytest.approx(0.24)
    assert ratios["free_cash_flow"]["value"] == pytest.approx(230e6)
    assert result["identity"]["status"] == "pass"

    summary = result["summary"]
    concern_checks = {c["raw"]: c["verified"] for c in summary["concerns"][0]["checks"]}
    assert concern_checks == {"22%": True, "31%": False}
    assert all(c["verified"] for c in summary["highlights"][0]["checks"])

    flags = result["flags"]
    assert [f["category"] for f in flags["flags"]] == ["litigation"]
    assert flags["removed"][0]["title"] == "Going concern doubt"

    v = result["verification"]
    assert (v["figures_verified"], v["figures_relocated"], v["figures_unverified"]) == (8, 1, 1)
    assert v["flags_removed"] == 1 and result["run"]["llm_calls"] == 5

    save_bundle(tmp_path, doc, result)
    loaded = load_bundle(tmp_path, doc.doc_id)
    assert loaded and loaded[1]["title"] == doc.title and loaded[0].page(3).text == doc.page(3).text
    assert list_bundles(tmp_path)[0]["doc_id"] == doc.doc_id
    json.dumps(result)  # fully serialisable


def test_ratio_skipped_when_input_unverified(report_pdf, fake_llm):
    from finlens.extraction import extract_all

    doc = load_pdf(report_pdf, "x")
    _, metrics = extract_all(doc, build_retriever(doc), fake_llm)
    for m in metrics:
        if m.key == "net_income":
            m.status = "unverified"
    ratios = {r.key: r for r in compute_ratios(metrics)}
    assert ratios["net_margin"].status == "skipped" and "could not be verified" in ratios["net_margin"].note
    assert ratios["operating_margin"].status == "computed"
    assert balance_sheet_identity(metrics).status == "pass"


def test_qa_checks_numbers_and_citations(report_pdf, fake_llm):
    doc = load_pdf(report_pdf, "x")
    res = answer_question("How did revenue change?", doc, build_retriever(doc), fake_llm)
    checks = {c.raw: c.verified for c in res.checks}
    assert checks["$1,250.0 million"] and checks["1,100.0"]
    assert checks["27.5%"] is False          # model-computed number gets flagged
    assert 9 in res.bad_citations            # cited a page it never saw


# --------------------------------------------------------------------------
# budget & EDGAR parsing
# --------------------------------------------------------------------------
def test_budget():
    b = Budget(2)
    b.consume()
    b.consume()
    with pytest.raises(BudgetExceeded):
        b.consume()


def test_edgar_latest_10k_and_ground_truth():
    subs = {"filings": {"recent": {
        "form": ["8-K", "10-Q", "10-K", "10-K"],
        "accessionNumber": ["a1", "a2", "0000320193-24-000123", "old"],
        "primaryDocument": ["x.htm", "y.htm", "aapl-20240928.htm", "z.htm"],
        "reportDate": ["", "", "2024-09-28", "2023-09-30"],
        "filingDate": ["", "", "2024-11-01", "2023-11-03"]}}}
    f = latest_10k(subs)
    assert f["accession"] == "0000320193-24-000123" and f["report_date"] == "2024-09-28"

    acc, end = "0000320193-24-000123", "2024-09-28"
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            {"start": "2022-09-25", "end": "2023-09-30", "val": 383285e6, "accn": acc, "form": "10-K"},
            {"start": "2024-06-30", "end": end, "val": 94930e6, "accn": acc, "form": "10-K"},   # quarter
            {"start": "2023-10-01", "end": end, "val": 391035e6, "accn": acc, "form": "10-K"}]}},
        "Assets": {"units": {"USD": [{"end": end, "val": 364980e6, "accn": acc, "form": "10-K"}]}},
        "EarningsPerShareDiluted": {"units": {"USD/shares": [
            {"start": "2023-10-01", "end": end, "val": 6.08, "accn": acc, "form": "10-K"}]}},
    }}}
    gt = ground_truth(facts, acc, end)
    assert gt == {"revenue": 391035e6, "total_assets": 364980e6, "eps_diluted": 6.08}


def test_edgar_total_equity_prefers_amount_including_noncontrolling_interests():
    # Total equity is defined INCLUDING non-controlling interests (india-first steering; makes A = L + E hold).
    # Regression (KO 10-K): FinLens read "Total Equity | 34,275" but the answer key used parent-only
    # StockholdersEquity (32,169), so a correct reading of the page was scored wrong.
    acc, end = "0000021344-26-000010", "2025-12-31"

    def facts(**concepts):
        return {"facts": {"us-gaap": {c: {"units": {"USD": [{"end": end, "val": v, "accn": acc, "form": "10-K"}]}}
                                      for c, v in concepts.items()}}}

    with_nci = facts(StockholdersEquity=32169e6,
                     StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest=34275e6)
    assert ground_truth(with_nci, acc, end)["total_equity"] == 34275e6
    parent_only = facts(StockholdersEquity=112093e6)          # no NCI: only the parent's equity is tagged
    assert ground_truth(parent_only, acc, end)["total_equity"] == 112093e6
