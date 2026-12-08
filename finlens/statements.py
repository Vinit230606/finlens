"""Full financial statements, transcribed line by line, every value checked on its page.

Used to build the Excel model. Same principle as the key figures: the LLM only
COPIES rows exactly as printed; code parses and verifies every number.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from .documents import Document
from .extraction import GROUPS, Unit, pages_context
from .numbers import UNIT_MULTIPLIERS, parse_number
from .verification import value_on_text

STATEMENT_TITLES = {"income": "Income Statement", "balance": "Balance Sheet", "cashflow": "Cash Flow"}


class LineOut(BaseModel):
    label: str = Field(description="row label exactly as printed")
    current_value: Optional[str] = Field(None, description="current-year value copied exactly, or null")
    prior_value: Optional[str] = Field(None, description="prior-year value copied exactly, or null")
    page: Optional[int] = Field(None, description="PAGE number where the row appears")
    kind: Literal["header", "item", "total"] = Field(description="section header (no numbers), line item, or total/subtotal")


class StatementOut(BaseModel):
    found: bool
    unit: Unit
    currency: str
    current_period: str
    prior_period: Optional[str] = None
    lines: list[LineOut]


SYSTEM = """You transcribe financial statements from annual reports into structured rows.
Rules:
- Transcribe the CONSOLIDATED statement (not standalone) in the original order, top to bottom.
- Include section headers (kind=header), line items (kind=item) and totals/subtotals (kind=total).
- Copy labels and numbers EXACTLY as printed (same digits, commas, brackets). Never round or calculate.
- Ignore note-reference columns (e.g. 'Note 12'). Current year = first numeric column, prior year = second.
- 'page' is the number in the '=== PAGE n ===' header where the row appears.
- At most 70 rows. If the statement isn't in the pages, return found=false and no lines.
"""


def transcribe_statement(group: str, doc: Document, pages: list[int], llm) -> dict:
    title = GROUPS[group]["title"]
    prompt = (f"Transcribe the full consolidated {title} row by row.\n\n"
              f"PAGES:\n{pages_context(doc, pages, max_chars=9000)}")
    out: StatementOut = llm.json(prompt, StatementOut, system=SYSTEM)

    lines = []
    for ln in out.lines:
        row = {"label": ln.label.strip(), "kind": ln.kind, "page": ln.page,
               "current_raw": ln.current_value, "prior_raw": ln.prior_value}
        for i, col in enumerate(("current", "prior")):
            raw = row[f"{col}_raw"]
            val = parse_number(raw) if raw else None
            row[col] = val
            if raw and raw.strip() in NIL_TOKENS:
                row[f"{col}_status"] = _check_nil(row["label"], i, ln.page, pages, doc)
            else:
                row[f"{col}_status"] = _check(val, ln.page, pages, doc)
        if row["current_status"] == "relocated" or row["prior_status"] == "relocated":
            row["page"] = _locate(row["current"] if row["current"] is not None else row["prior"], pages, doc) or ln.page
        lines.append(row)

    return {"group": group, "title": STATEMENT_TITLES[group], "found": out.found, "unit": out.unit,
            "multiplier": UNIT_MULTIPLIERS.get(out.unit, 1.0), "currency": (out.currency or "").upper()[:3],
            "current_period": out.current_period, "prior_period": out.prior_period,
            "pages": pages, "lines": lines}


NIL_TOKENS = {"-", "—", "–", "−", "nil", "Nil", "NIL"}


def _row_cells(label: str, text: str) -> list[str] | None:
    """Value cells of the table row on this page whose label matches, e.g. 'Debt, net | — | 4,481'."""
    want = " ".join(label.lower().split())
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 1 and " ".join(cells[0].lower().split()) == want:
            return [c for c in cells[1:] if c]
    return None


def _check_nil(label: str, col: int, page: int | None, pages: list[int], doc: Document) -> str:
    """A value printed as a dash ('—' = nil). parse_number gives 0, which isn't written on the page,
    so check the row itself: the cell in this column position must be a dash."""
    for n in [page, *pages] if page else pages:
        p = doc.page(n) if n else None
        cells = _row_cells(label, p.text) if p else None
        if cells is not None and col < len(cells) and cells[col] in NIL_TOKENS:
            return "verified" if n == page else "relocated"
    return "unverified"


def _locate(value: float | None, pages: list[int], doc: Document) -> int | None:
    if value is None:
        return None
    for n in pages:
        p = doc.page(n)
        if p and value_on_text(value, p.text):
            return n
    return None


def _check(value: float | None, page: int | None, pages: list[int], doc: Document) -> str:
    """verified (on cited page) · relocated (on another statement page) · unverified · missing.

    Only the statement's own pages are searched: small numbers like '12.3' appear all over a
    report, so a whole-document search would 'verify' them by coincidence.
    """
    if value is None:
        return "missing"
    p = doc.page(page) if page else None
    if p and value_on_text(value, p.text):
        return "verified"
    return "relocated" if _locate(value, pages, doc) else "unverified"


def transcribe_all(doc: Document, analysis: dict, llm, progress=None) -> list[dict]:
    pages_by_group = {s["group"]: s["pages_used"] for s in analysis["statements"]}
    out = []
    for i, group in enumerate(GROUPS):
        if progress:
            progress(f"Transcribing the {STATEMENT_TITLES[group].lower()} ({i + 1}/{len(GROUPS)})")
        out.append(transcribe_statement(group, doc, pages_by_group.get(group, []), llm))
    return out


def statement_stats(statements: list[dict]) -> dict:
    vals = [(ln[f"{c}_status"]) for s in statements for ln in s["lines"] for c in ("current", "prior")
            if ln[c] is not None]
    return {"values": len(vals), "verified": sum(v == "verified" for v in vals),
            "relocated": sum(v == "relocated" for v in vals), "unverified": sum(v == "unverified" for v in vals)}
