"""Shared fixtures: a small FICTIONAL annual report and a scripted fake LLM.

"Example Corp" is invented test data. It is used only by the offline tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finlens.extraction import ExtractedFigure, StatementExtraction  # noqa: E402
from finlens.insights import FlagOut, FlagsOut, InsightOut, SummaryOut  # noqa: E402
from finlens.qa import AnswerOut  # noqa: E402
from finlens.statements import LineOut, StatementOut  # noqa: E402

PAGES = [
    "Example Corp (fictional) Annual Report 2024\nLetter to shareholders\nWe had a solid year.",
    # p.2 MD&A
    "Management's Discussion and Analysis\nResults of operations\nTotal revenue increased to $1,250.0 million "
    "in fiscal 2024 from $1,100.0 million in fiscal 2023, driven by cloud subscriptions. Operating margin "
    "improved as costs grew slower than revenue. We repurchased $50 million of shares.",
    # p.3 income statement
    "CONSOLIDATED STATEMENTS OF OPERATIONS\n(In millions, except per-share amounts)\n"
    "Year ended December 31 | 2024 | 2023\n"
    "Total revenue | 1,250.0 | 1,100.0\n"
    "Cost of revenue | (500.0) | (460.0)\n"
    "Operating income | 300.0 | 240.0\n"
    "Net income | 210.0 | 168.0\n"
    "Diluted earnings per share | 2.10 | 1.68",
    # p.4 balance sheet
    "CONSOLIDATED BALANCE SHEETS\n(In millions)\nDecember 31 | 2024 | 2023\n"
    "Cash and cash equivalents | 400.0 | 350.0\n"
    "Total assets | 3,000.0 | 2,700.0\n"
    "Total liabilities | 1,800.0 | 1,650.0\n"
    "Total stockholders' equity | 1,200.0 | 1,050.0\n"
    "Total liabilities and stockholders' equity | 3,000.0 | 2,700.0",
    # p.5 cash flow
    "CONSOLIDATED STATEMENTS OF CASH FLOWS\n(In millions)\n"
    "Net cash provided by operating activities | 320.0 | 260.0\n"
    "Purchases of property and equipment | (90.0) | (80.0)",
    # p.6 risks
    "Legal proceedings\nThe Company is a defendant in a patent lawsuit filed by a competitor seeking damages "
    "of $75 million. Management believes the claims are without merit.\n"
    "Customer concentration: one customer accounted for 22% of total revenue in fiscal 2024.",
]


def make_pdf(pages: list[str] = PAGES) -> bytes:
    import pymupdf

    pdf = pymupdf.open()
    for text in pages:
        page = pdf.new_page()
        y = 72
        for line in text.split("\n"):
            page.insert_text((50, y), line, fontsize=9)
            y += 14
    data = pdf.tobytes()
    pdf.close()
    return data


@pytest.fixture
def report_pdf() -> bytes:
    return make_pdf()


def F(metric, value, prior, page, quote, line=None):
    return ExtractedFigure(metric=metric, found=True, line_item=line or metric, current_value=value,
                           prior_value=prior, page=page, quote=quote)


EXTRACTIONS = {
    "income": StatementExtraction(
        statement_found=True, basis="consolidated", unit="millions", currency="USD",
        current_period="FY2024", prior_period="FY2023", figures=[
            F("revenue", "1,250.0", "1,100.0", 3, "Total revenue | 1,250.0 | 1,100.0"),
            F("operating_income", "300.0", "240.0", 3, "Operating income | 300.0 | 240.0"),
            F("net_income", "210.0", "168.0", 3, "Net income | 210.0 | 168.0"),
            F("eps_diluted", "2.10", "1.68", 3, "Diluted earnings per share | 2.10 | 1.68"),
        ]),
    "balance": StatementExtraction(
        statement_found=True, basis="consolidated", unit="millions", currency="USD",
        current_period="FY2024", prior_period="FY2023", figures=[
            F("total_assets", "3,000.0", "2,700.0", 4, "Total assets | 3,000.0 | 2,700.0"),
            F("total_liabilities", "1,800.0", "1,650.0", 4, "Total liabilities | 1,800.0"),
            F("total_equity", "1,200.0", "1,050.0", 4, "Total stockholders' equity | 1,200.0"),
            # Hallucinated cash figure that isn't in the report:
            F("cash", "450.0", "350.0", 4, "Cash and cash equivalents | 450.0"),
        ]),
    "cashflow": StatementExtraction(
        statement_found=True, basis="consolidated", unit="millions", currency="USD",
        current_period="FY2024", prior_period="FY2023", figures=[
            # Right number, wrong page (the model cited p.3; it's on p.5):
            F("operating_cash_flow", "320.0", "260.0", 3, "Net cash provided by operating activities | 320.0"),
            F("capex", "(90.0)", "(80.0)", 5, "Purchases of property and equipment | (90.0)"),
        ]),
}

SUMMARY = SummaryOut(
    headline="Example Corp grew revenue 13.6% to $1,250.0 million with a 24.0% operating margin.",
    highlights=[
        InsightOut(text="Net income rose to $210.0 million [p. 3].", pages=[3]),
        InsightOut(text="Operating cash flow reached $320 million, about 1.52x net income.", pages=[5]),
        InsightOut(text="Free cash flow was $230 million after capex of $90 million.", pages=[5]),
    ],
    concerns=[
        # 31% is invented: nothing in the report or the computed ratios supports it.
        InsightOut(text="One customer is 22% of revenue, and debt rose 31%.", pages=[6]),
    ],
)

FLAGS = FlagsOut(flags=[
    FlagOut(category="litigation", severity="medium", title="Patent lawsuit seeking damages",
            explanation="A competitor seeks damages.", page=6,
            quote="The Company is a defendant in a patent lawsuit filed by a competitor seeking damages of $75 million"),
    FlagOut(category="going_concern", severity="high", title="Going concern doubt",
            explanation="Invented flag.", page=6,
            quote="There is substantial doubt about the Company's ability to continue as a going concern"),
])


def L(label, cur=None, pri=None, page=None, kind="item"):
    return LineOut(label=label, current_value=cur, prior_value=pri, page=page, kind=kind)


FULL_STATEMENTS = {
    "income": StatementOut(found=True, unit="millions", currency="USD", current_period="FY2024",
                           prior_period="FY2023", lines=[
        L("Total revenue", "1,250.0", "1,100.0", 3), L("Cost of revenue", "(500.0)", "(460.0)", 3),
        L("Operating income", "300.0", "240.0", 3, "total"), L("Net income", "210.0", "168.0", 3, "total"),
        L("Diluted earnings per share", "2.10", "1.68", 3)]),
    "balance": StatementOut(found=True, unit="millions", currency="USD", current_period="FY2024",
                            prior_period="FY2023", lines=[
        L("Assets", kind="header"), L("Cash and cash equivalents", "400.0", "350.0", 4),
        L("Total assets", "3,000.0", "2,700.0", 4, "total"),
        # wrong transcription: 1,850.0 is not on the page
        L("Total liabilities", "1,850.0", "1,650.0", 4, "total"),
        L("Total stockholders' equity", "1,200.0", "1,050.0", 4, "total")]),
    "cashflow": StatementOut(found=True, unit="millions", currency="USD", current_period="FY2024",
                             prior_period="FY2023", lines=[
        L("Net cash provided by operating activities", "320.0", "260.0", 4),   # wrong page cited
        L("Purchases of property and equipment", "(90.0)", "(80.0)", 5)]),
}


class FakeLLM:
    """Returns scripted outputs by schema; records prompts."""

    def __init__(self, answer: str = "Revenue was $1,250.0 million in fiscal 2024 [p. 3], up from 1,100.0. "
                                      "Margins were around 27.5%."):
        self.calls = 0
        self.last_model = "fake"
        self.prompts: list[str] = []
        self.answer = answer

    def json(self, prompt, schema, system=None, temperature=0.1):
        self.calls += 1
        self.prompts.append(prompt)
        if schema is StatementExtraction:
            for group, key in (("income", "income statement"), ("balance", "balance sheet"),
                               ("cashflow", "cash flow statement")):
                if f"from the {key}" in prompt:
                    return EXTRACTIONS[group].model_copy(deep=True)
            raise AssertionError("unknown group")
        if schema is SummaryOut:
            return SUMMARY.model_copy(deep=True)
        if schema is FlagsOut:
            return FLAGS.model_copy(deep=True)
        if schema is StatementOut:
            for group, key in (("income", "income statement"), ("balance", "balance sheet"),
                               ("cashflow", "cash flow statement")):
                if f"consolidated {key}" in prompt:
                    return FULL_STATEMENTS[group].model_copy(deep=True)
            raise AssertionError("unknown statement")
        if schema is AnswerOut:
            return AnswerOut(answer=self.answer, cited_pages=[3, 9], answerable=True)
        raise AssertionError(f"unexpected schema {schema}")


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()
