"""The Indian answer key: parse NSE/BSE financial-results filings in XBRL / inline XBRL (iXBRL).

Listed Indian companies file their quarterly and annual results (SEBI LODR Regulation 33) in XBRL.
Since the March-2025 quarter, NSE shows them under "Integrated Filing - Financials", each with an
iXBRL web page (an XHTML page with the machine-readable facts embedded as <ix:nonFraction> tags).
The year-end filing holds the audited full-year figures, so it works as ground truth for the
figures FinLens extracts from the annual report PDF.

Works for both inline XBRL (.html) and classic XBRL instance documents (.xml).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

# FinLens metric -> candidate concept local-names (case-insensitive), most specific first.
# These follow SEBI's Ind-AS financial-results taxonomy. Confirm them against a real filing with
#     python -m eval.inspect_xbrl <file>
# and add any variants you see; the order decides which concept wins when several exist.
CONCEPTS: dict[str, list[str]] = {
    "revenue": ["RevenueFromOperations"],
    "operating_income": [],  # Indian results formats have no standard operating-profit line
    "net_income": ["ProfitOrLossAttributableToOwnersOfParent", "ProfitLossForPeriod",
                   "ProfitLossForThePeriod", "ProfitLoss"],
    "eps_diluted": ["DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
                    "DilutedEarningsLossPerShareFromContinuingOperations", "DilutedEarningsPerShare"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "total_equity": ["Equity", "EquityAttributableToOwnersOfParent"],   # total equity incl. NCI first
    "cash": ["CashAndCashEquivalents"],
    "operating_cash_flow": ["NetCashFlowsFromUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities",
                            "NetCashFlowFromUsedInOperatingActivities"],
    "capex": ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
              "PurchaseOfPropertyPlantAndEquipment"],
}
STOCK_METRICS = {"total_assets", "total_liabilities", "total_equity", "cash"}   # balance-sheet: point in time
INFO_CONCEPTS = {
    "natureofreportstandaloneconsolidated": "basis",
    "dateofendoffinancialyear": "fy_end",
    "dateofstartoffinancialyear": "fy_start",
    "levelofroundingusedinfinancialstatements": "rounding",
    "levelofroundingusedinfinancialresults": "rounding",
    "nameofthecompany": "company",
    "nameofcompany": "company",
    "symbol": "symbol",
    "nsesymbol": "symbol",
    "descriptionofpresentationcurrency": "currency",
}


@dataclass
class Context:
    id: str
    start: date | None = None
    end: date | None = None
    instant: date | None = None
    has_dimensions: bool = False

    @property
    def days(self) -> int | None:
        return (self.end - self.start).days if self.start and self.end else None


@dataclass
class Fact:
    concept: str          # local name, e.g. RevenueFromOperations
    context: str
    value: float
    unit: str = ""


@dataclass
class Filing:
    facts: list[Fact] = field(default_factory=list)
    contexts: dict[str, Context] = field(default_factory=dict)
    info: dict[str, str] = field(default_factory=dict)
    inline: bool = False


# --------------------------------------------------------------------------
def _local(tag) -> str:
    tag = str(tag)
    if "}" in tag:
        tag = tag.split("}", 1)[1]
    return tag.split(":")[-1]


def _date(text: str | None) -> date | None:
    if not text:
        return None
    t = text.strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(t if fmt != "%d-%b-%Y" else text.strip()[:11], fmt).date()
        except ValueError:
            continue
    return None


def _inline_number(text: str, fmt: str) -> float | None:
    t = (text or "").strip().replace(" ", "").replace(" ", "")
    if "zerodash" in fmt or t in {"-", "—", "–", ""}:
        return 0.0 if t in {"-", "—", "–"} or "zerodash" in fmt else None
    if "commadecimal" in fmt:            # 1.234,56
        t = t.replace(".", "").replace(",", ".")
    else:                                # 1,234.56 or Indian 1,23,456.78
        t = t.replace(",", "")
    t = t.strip("()")
    try:
        return float(t)
    except ValueError:
        return None


def parse_filing(content: bytes) -> Filing:
    from lxml import etree

    parser = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False, no_network=True)
    root = etree.fromstring(content, parser=parser)
    if root is None:
        raise ValueError("Couldn't parse this file as XBRL / XHTML.")
    filing = Filing()

    # Contexts (same structure in XBRL and iXBRL)
    for el in root.iter():
        if not isinstance(el.tag, str) or _local(el.tag) != "context":
            continue
        ctx = Context(id=el.get("id", ""))
        for sub in el.iter():
            if not isinstance(sub.tag, str):
                continue
            name = _local(sub.tag)
            if name == "startDate":
                ctx.start = _date(sub.text)
            elif name == "endDate":
                ctx.end = _date(sub.text)
            elif name == "instant":
                ctx.instant = _date(sub.text)
            elif name in ("explicitMember", "typedMember"):
                ctx.has_dimensions = True
        filing.contexts[ctx.id] = ctx

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        local = _local(el.tag)
        if local == "nonFraction":                      # inline XBRL numeric fact
            filing.inline = True
            value = _inline_number("".join(el.itertext()), el.get("format", ""))
            if value is None:
                continue
            value *= 10 ** int(el.get("scale", "0") or 0)
            if el.get("sign") == "-":
                value = -value
            filing.facts.append(Fact(_local(el.get("name", "")), el.get("contextRef", ""), value,
                                     el.get("unitRef", "")))
        elif local == "nonNumeric":                     # inline XBRL text fact
            filing.inline = True
            key = INFO_CONCEPTS.get(_local(el.get("name", "")).lower())
            if key and key not in filing.info:
                filing.info[key] = " ".join("".join(el.itertext()).split())
        elif el.get("contextRef"):                      # classic XBRL instance fact
            text = (el.text or "").strip()
            key = INFO_CONCEPTS.get(local.lower())
            if key:
                filing.info.setdefault(key, text)
                continue
            try:
                value = float(text)
            except ValueError:
                continue
            filing.facts.append(Fact(local, el.get("contextRef"), value, el.get("unitRef", "")))
    return filing


# --------------------------------------------------------------------------
def fiscal_year_end(filing: Filing) -> date | None:
    d = _date(filing.info.get("fy_end"))
    if d:
        return d
    ends = [c.end for c in filing.contexts.values() if c.end and c.days and 330 <= c.days <= 380]
    return max(ends) if ends else None


def ground_truth(filing: Filing, fy_end: date | None = None) -> dict[str, float]:
    """Full-year (flows) or year-end (balances) value per metric, from non-dimensional contexts."""
    fy_end = fy_end or fiscal_year_end(filing)
    if fy_end is None:
        return {}
    out: dict[str, float] = {}
    by_concept: dict[str, list[Fact]] = {}
    for f in filing.facts:
        by_concept.setdefault(f.concept.lower(), []).append(f)
    for metric, concepts in CONCEPTS.items():
        for concept in concepts:
            for f in by_concept.get(concept.lower(), []):
                ctx = filing.contexts.get(f.context)
                if ctx is None or ctx.has_dimensions:
                    continue
                if metric in STOCK_METRICS:
                    ok = ctx.instant == fy_end
                else:
                    ok = ctx.end == fy_end and ctx.days is not None and 330 <= ctx.days <= 380
                if ok:
                    out[metric] = f.value
                    break
            if metric in out:
                break
    if "capex" in out:
        out["capex"] = abs(out["capex"])
    return out


def inspect(filing: Filing, contains: str = "") -> list[dict]:
    rows = []
    for f in filing.facts:
        if contains and contains.lower() not in f.concept.lower():
            continue
        c = filing.contexts.get(f.context, Context(f.context))
        rows.append({"concept": f.concept, "value": f.value, "start": c.start, "end": c.end or c.instant,
                     "days": c.days, "dimensional": c.has_dimensions})
    return sorted(rows, key=lambda r: (r["concept"], str(r["end"])))
