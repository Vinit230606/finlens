"""Indian annual-report quirks: standalone + consolidated statements, financial-company detection (fictional data)."""
from __future__ import annotations

from conftest import FakeLLM, make_pdf

from finlens.documents import load_pdf
from finlens.extraction import extract_all
from finlens.india_profile import company_type, consolidated_statement_pages, prefer_consolidated
from finlens.pipeline import analyze, build_retriever

STANDALONE_THEN_CONSOLIDATED = [
    "Directors' Report\nThe Company performed well.",
    "STANDALONE STATEMENT OF PROFIT AND LOSS\n(₹ in crore)\nRevenue from operations | 3,100.0 | 2,900.0\n"
    "Profit for the year | 250.0 | 230.0",
    "STANDALONE BALANCE SHEET\n(₹ in crore)\nTotal assets | 4,000.0 | 3,800.0",
    "CONSOLIDATED STATEMENT OF PROFIT AND LOSS\n(₹ in crore)\nRevenue from operations | 4,812.6 | 4,205.3\n"
    "Profit for the year | 400.1 | 350.0\nProfit attributable to owners of the Company | 386.4 | 341.9",
    "(continued) Earnings per equity share - Diluted (₹) | 24.15 | 21.40",
    "CONSOLIDATED BALANCE SHEET\n(₹ in crore)\nTotal assets | 5,940.2 | 5,400.0\nTotal equity | 2,615.8 | 2,300.0",
    "CONSOLIDATED STATEMENT OF CASH FLOWS\n(₹ in crore)\nNet cash generated from operating activities | 512.7 | 480.0",
]


def test_consolidated_pages_detected_and_preferred():
    doc = load_pdf(make_pdf(STANDALONE_THEN_CONSOLIDATED), "Example Textiles (fictional)")
    assert consolidated_statement_pages(doc, "income") == [4]
    assert consolidated_statement_pages(doc, "balance") == [6]
    # retrieval ranked the standalone page first; the consolidated page (and its continuation) must win
    assert prefer_consolidated("income", [2, 4, 3], doc, k=2) == [4, 5]
    assert prefer_consolidated("balance", [3, 6], doc, k=1) == [6]


def test_running_text_mentions_are_not_statement_headings():
    # Regression (KO/AAPL/NVDA 10-Ks): notes pages that only MENTION "our consolidated balance sheet" or
    # "recognized in the Consolidated Statements of Operations" were treated as statement pages and pushed
    # the real cash flow / balance sheet pages out of extraction.
    doc = load_pdf(make_pdf([
        "Derivatives are carried at fair value in our consolidated balance sheet in the following line items.",
        "Gains not designated as hedges are recognized in the Consolidated Statements of Operations. The Company "
        "classifies cash flows from hedges with the hedged item.",
        "THE COCA-COLA COMPANY AND SUBSIDIARIES\nCONSOLIDATED BALANCE SHEETS\n(In millions)\nTotal Assets | 104,816",
        "Consolidated Statement of Cash Flows for the year ended 31 March 2025\nNet cash generated | 512.7",
    ]), "Mentions (fictional)")
    assert consolidated_statement_pages(doc, "balance") == [3]
    assert consolidated_statement_pages(doc, "cashflow") == [4]
    assert consolidated_statement_pages(doc, "income") == []


def test_no_consolidated_statements_keeps_retrieval_order():
    doc = load_pdf(make_pdf(["STATEMENT OF PROFIT AND LOSS\nRevenue | 10 | 9", "Notes"]), "Standalone-only (fictional)")
    assert prefer_consolidated("income", [2, 1], doc, k=2) == [2, 1]


def test_extraction_receives_consolidated_pages():
    doc = load_pdf(make_pdf(STANDALONE_THEN_CONSOLIDATED), "Example Textiles (fictional)")
    llm = FakeLLM()
    extract_all(doc, build_retriever(doc), llm)
    income_prompt = next(p for p in llm.prompts if "from the income statement" in p)
    assert "=== PAGE 4 ===" in income_prompt and "=== PAGE 2 ===" not in income_prompt


def test_company_type_detection():
    bank = load_pdf(make_pdf(["Interest earned | 1,000", "Gross NPA ratio 2.1%. Capital adequacy ratio 16%.",
                              "Advances to customers grew."]), "Bank (fictional)")
    assert company_type(bank) == "financial"
    maker = load_pdf(make_pdf(STANDALONE_THEN_CONSOLIDATED), "Maker (fictional)")
    assert company_type(maker) == "non-financial"
    assert analyze(maker, FakeLLM())["company_type"] == "non-financial"


def test_treasury_policy_text_does_not_make_a_company_financial():
    # Regression (Infosys FY2025-26 annual report): an IT company's treasury policy mentions capital adequacy,
    # NPAs, NBFCs and the RBI, which made company_type() say "financial" and would show the bank warning.
    infy_like = load_pdf(make_pdf([
        "Deposits are placed with banks selected on multiple criteria including Tier-I capital, capital adequacy "
        "ratio, credit rating, profitability, non-performing assets (NPA) levels and deposit base of banks.",
        "CDs and CPs represent marketable securities of banks, non-banking financial companies (NBFCs).",
        "Regulators include the GST authorities and the Reserve Bank of India.",
        *STANDALONE_THEN_CONSOLIDATED[3:]]), "IT services (fictional)")
    assert company_type(infy_like) == "non-financial"


def test_rupee_crore_headers_with_lost_glyph_declare_the_unit():
    # Regression (TCS / Infosys FY2025-26 PDFs): the rupee sign comes out of text extraction as 'H' or '`',
    # so '(H crore)' and '(In ` crore, except ...)' declared no unit and the number checker fell back to
    # trying every scale.
    from finlens.verification import infer_multipliers

    assert infer_multipliers(["Consolidated Balance Sheet\n(H crore)\nTotal assets | 1,82,372"]) == (1.0, 1e7)
    assert infer_multipliers(["(In ` crore, except equity share and per equity share data)"]) == (1.0, 1e7)
    assert infer_multipliers(["(₹ in lakhs)"]) == (1.0, 1e5)
    assert 1e7 in infer_multipliers(["Our H-1B visa costs rose; the crore mark was crossed."])  # prose: fallback


def test_app_warns_for_financial_companies(monkeypatch, tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from finlens import config
    from finlens.pipeline import save_bundle
    doc = load_pdf(make_pdf(["Interest earned | 1,000", "Gross NPA 2.1%. Capital adequacy 16%.",
                             "Advances to customers grew.", *STANDALONE_THEN_CONSOLIDATED[3:]]), "Bank (fictional)")
    save_bundle(tmp_path, doc, analyze(doc, FakeLLM()))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=30).run()
    at.sidebar.button[0].click().run()
    assert not at.exception, at.exception
    assert any("non-financial" in w.value for w in at.warning)
