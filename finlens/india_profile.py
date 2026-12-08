"""Helpers for the quirks of Indian annual reports.

* Indian reports contain BOTH standalone and consolidated statements (standalone usually first).
  FinLens analyses the consolidated ones, so retrieval is steered to consolidated statement pages.
* Banks, NBFCs and insurers use different statement formats; FinLens is tuned for other companies
  and warns when a report looks like a financial company's.
"""
from __future__ import annotations

import re
import unicodedata

from .documents import Document

STATEMENT_WORDS = {
    "income": ("statement of profit and loss", "profit and loss", "statement of operations", "income statement"),
    "balance": ("balance sheet", "statement of financial position"),
    "cashflow": ("cash flow", "cash flows"),
}
FINANCIAL_SIGNALS = ("interest earned", "capital adequacy", "gross npa", "net npa", "non-performing assets",
                     "advances to customers", "premium earned", "policyholders", "solvency ratio",
                     "non-banking financial", "reserve bank of india", "provision for loan losses")
# Line items and ratios that only a bank, NBFC or insurer reports about ITSELF. The other signals also appear
# in ordinary companies' treasury policies ("banks are selected on capital adequacy, NPA levels…", Infosys).
STRONG_SIGNALS = ("interest earned", "gross npa", "net npa", "advances to customers", "premium earned",
                  "policyholders", "solvency ratio", "provision for loan losses")


_TITLES = {
    "income": r"statements?\s+of\s+(?:profit\s+(?:and|&)\s+loss|operations|income|earnings)|income\s+statements?|"
              r"profit\s+(?:and|&)\s+loss\s+(?:statement|account)",
    "balance": r"balance\s+sheets?|statements?\s+of\s+financial\s+position",
    "cashflow": r"statements?\s+of\s+cash\s+flows?|cash\s+flows?\s+statements?",
}
# What may follow the title on a heading line: nothing, a date phrase, a unit/continuation bracket, a page number.
_TAIL = r"\s*(?:$|for\s+the\s+(?:year|period|financial\s+year)|as\s+(?:at|of|on)\b|\(|[-–—|:]|continued)"
HEADING_RE = {g: re.compile(rf"^\s*(?:the\s+)?consolidated\s+(?:{t}){_TAIL}", re.I) for g, t in _TITLES.items()}


def _is_heading(line: str, group: str) -> bool:
    # NFKC turns typographic ligatures back into letters: ITC's PDF prints "Proﬁt" with the 'ﬁ' ligature.
    return len(line) <= 140 and bool(HEADING_RE[group].match(unicodedata.normalize("NFKC", line)))


def consolidated_statement_pages(doc: Document, group: str) -> list[int]:
    """Pages with a heading LINE like 'Consolidated Balance Sheet as at 31 March 2025'.

    Only lines that start with the title count: notes and MD&A pages mention 'our consolidated balance
    sheet' or 'recognised in the Consolidated Statement of Profit and Loss' in running text, and treating
    those as statement pages pushed the real statements out of retrieval (KO/AAPL/NVDA 10-Ks).
    """
    return [p.number for p in doc.pages if any(_is_heading(ln, group) for ln in p.text.splitlines())]


def prefer_consolidated(group: str, retrieved: list[int], doc: Document, k: int = 4) -> list[int]:
    """Keep retrieval's ranking, but if the report has consolidated statement pages for this group,
    use those (and only add standalone/other pages if there aren't enough)."""
    cons = consolidated_statement_pages(doc, group)
    if not cons:
        return retrieved[:k]
    ranked = [p for p in retrieved if p in cons] + [p for p in cons if p not in retrieved]
    # a statement often continues on the next page without repeating the heading
    with_next = []
    for p in ranked:
        for q in (p, p + 1):
            if q not in with_next and doc.page(q):
                with_next.append(q)
    return with_next[:k]


def company_type(doc: Document) -> str:
    text = " ".join(p.text.lower() for p in doc.pages[:400])
    hits = sum(1 for s in FINANCIAL_SIGNALS if s in text)
    strong = sum(1 for s in STRONG_SIGNALS if s in text)
    return "financial" if hits >= 3 and strong >= 2 else "non-financial"
