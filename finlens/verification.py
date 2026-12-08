"""The number checker: the core of FinLens.

Three deterministic checks, no AI involved:

1. verify_value_on_page   Is the extracted figure really printed on the cited page?
                          If not, is it anywhere else in the report?
2. verify_quote           Does the quoted text really appear on that page?
3. check_text             Is every number in an AI-written sentence backed by the
                          source text, an extracted figure, or a ratio computed in code?
"""
from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass

from .documents import Document
from .numbers import Mention, close_to, find_numbers, strip_lost_rupee, tolerance

# Multipliers tried when a source table is written "in millions" / "in crores" etc.
SOURCE_MULTIPLIERS = (1.0, 1e3, 1e5, 1e6, 1e7, 1e9)
UNIT_DECLARATION_RE = re.compile(
    r"\bin\s+(thousands|millions|billions|lakhs?|crores?)\b|\((?:[$₹€£]|rs\.?|inr|usd)?\s*in\s+(thousands|millions|"
    r"billions|lakhs?|crores?)"
    # Indian PDFs often lose the rupee glyph in text extraction: '(₹ crore)' comes out as '(H crore)' (TCS) or
    # '(In ` crore)' (Infosys). Only inside a bracket, so ordinary prose can't declare a unit.
    r"|\(\s*(?:in\s+)?(?:[$₹€£`]|rs\.?|inr|usd|h)\s*(?:in\s+)?(thousands|millions|billions|lakhs?|crores?)\b", re.I)
_DECL = {"thousands": 1e3, "millions": 1e6, "billions": 1e9, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7}


def infer_multipliers(texts: list[str]) -> tuple[float, ...]:
    """Units the report itself declares, e.g. '(In millions)' or '(₹ in crore)'.

    Restricting to declared units stops a number written in the wrong scale
    (millions vs billions) from matching by coincidence.
    """
    found = {1.0}
    for t in texts:
        for m in UNIT_DECLARATION_RE.finditer(t):
            word = (m.group(1) or m.group(2) or m.group(3) or "").lower()
            if word in _DECL:
                found.add(_DECL[word])
    return tuple(sorted(found)) if len(found) > 1 else SOURCE_MULTIPLIERS


# --------------------------------------------------------------------------
# 1. Extracted values
# --------------------------------------------------------------------------
def value_on_text(value: float, text: str) -> bool:
    """Is this as-written value (e.g. 394,328 or (1,234)) printed in the text?

    The extractor is told to copy figures exactly, so this is an exact match on
    the magnitude (the sign is often shown with brackets or words instead).
    """
    target = abs(value)
    for m in find_numbers(strip_lost_rupee(text)):
        if m.is_percent or m.is_year:
            continue
        if abs(abs(m.base) - target) < 1e-6:
            return True
    return False


def verify_value_on_page(value: float | None, page: int | None, doc: Document) -> tuple[str, int | None]:
    """Return (status, page): verified | relocated | unverified | missing."""
    if value is None:
        return "missing", None
    if page is not None:
        p = doc.page(page)
        if p and value_on_text(value, p.text):
            return "verified", page
    for p in doc.pages:
        if value_on_text(value, p.text):
            return "relocated", p.number
    return "unverified", page


# --------------------------------------------------------------------------
# 2. Quotes
# --------------------------------------------------------------------------
def _norm(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[–—−]", "-", text)
    text = re.sub(r"[|]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def verify_quote(quote: str | None, text: str, threshold: float = 0.85) -> bool:
    """Fuzzy text match, but every number inside the quote must appear on the page exactly.

    (A fuzzy match alone would accept "Cash … 450.0" against a page that says "Cash … 400.0".)
    """
    if not quote or not text:
        return False
    for m in find_numbers(quote):
        if (m.is_financial or m.grouped) and not m.is_percent and not value_on_text(m.base, text):
            return False
    q, t = _norm(quote), _norm(text)
    if len(q) < 8:
        return q in t
    if q in t:
        return True
    n = len(q)
    step = max(1, n // 5)
    best = 0.0
    sm = difflib.SequenceMatcher(autojunk=False)
    sm.set_seq2(q)
    for i in range(0, max(1, len(t) - n + 1), step):
        sm.set_seq1(t[i:i + n])
        if sm.real_quick_ratio() < threshold or sm.quick_ratio() < threshold:
            continue
        best = max(best, sm.ratio())
        if best >= threshold:
            return True
    return False


# --------------------------------------------------------------------------
# 3. Numbers inside generated text
# --------------------------------------------------------------------------
@dataclass
class NumberCheck:
    raw: str
    start: int
    end: int
    verified: bool
    source: str = ""     # what it matched: "source text", "extracted figure", "computed ratio"


@dataclass
class EvidencePool:
    amounts: list[tuple[float, str]]
    percents: list[tuple[float, str]]
    plain: list[tuple[float, str]]       # small counts/multiples, e.g. "1.8x", "12 segments"

    def to_dict(self) -> dict:
        return asdict(self)


# Row labels whose bare numbers are percentages, e.g. "Effective tax rate | 17.0 | 15.6".
RATE_LABEL_RE = re.compile(r"\b(?:rates?|margins?|percent|percentages?|yields?)\b|%", re.I)


# Sentences that introduce a table of percentages, e.g. "... as a percentage of Company net operating revenues
# is as follows:" or "... on a percentage basis is as follows:" (rows are then labelled by segment, not by rate).
PERCENT_TABLE_INTRO_RE = re.compile(r"\bpercentages?\b|\(\s*%\s*\)|\bin\s+%", re.I)


def rate_row_numbers(text: str) -> list[float]:
    """Bare numbers that the source presents as percentages without a % sign.

    Statements often print "Effective tax rate | 17.0" or a segment table introduced by
    "as a percentage of net revenues" without % signs, while a summary writes "17.0%".
    Only two cases count, so an unrelated "17.0" elsewhere can't back a "17.0%":
    * a row whose label (the text before the first number) says rate/margin/percent/yield;
    * a "|" table row directly under a line that says the table is in percentages.
    """
    out: list[float] = []
    percent_table = False
    for line in text.splitlines():
        if not line.strip():
            continue
        if "|" not in line:
            percent_table = bool(PERCENT_TABLE_INTRO_RE.search(line))
        ms = find_numbers(line)
        if not ms:
            continue
        in_table = percent_table and "|" in line
        if not (in_table or RATE_LABEL_RE.search(line[:ms[0].start])):
            continue
        out += [m.base for m in ms
                if not (m.is_percent or m.is_year or m.grouped or m.scale or m.currency)]
    return out


def build_pool(source_texts: list[str], figures: list[float] | None = None,
               ratios: list[tuple[float, str]] | None = None,
               multipliers: tuple[float, ...] | None = None) -> EvidencePool:
    """Everything a generated sentence is allowed to cite.

    figures  normalised extracted values (e.g. 394_328_000_000)
    ratios   (value, unit) computed in code; unit '%' stores fractions (0.253)
    """
    amounts: list[tuple[float, str]] = []
    percents: list[tuple[float, str]] = []
    plain: list[tuple[float, str]] = []
    mults = multipliers or infer_multipliers(source_texts)
    for text in source_texts:
        for m in find_numbers(text):
            if m.is_year:
                continue
            if m.is_percent:
                percents.append((m.base, "source text"))
            elif m.scale:
                amounts.append((m.value, "source text"))
            else:
                for mult in mults:
                    amounts.append((m.base * mult, "source text"))
        percents += [(v, "source text") for v in rate_row_numbers(text)]
    for f in figures or []:
        amounts.append((f, "extracted figure"))
    for value, unit in ratios or []:
        if unit == "%":
            percents.append((value * 100, "computed ratio"))
        elif unit == "x":
            plain.append((value, "computed ratio"))
        else:
            amounts.append((value, "computed ratio"))
    return EvidencePool(amounts, percents, plain)


def _match(m: Mention, pool: EvidencePool) -> str | None:
    tol = tolerance(m)
    if m.is_percent:
        candidates = pool.percents
        tol = max(tol, 0.051 if m.decimals >= 1 else 0.51)
    else:
        candidates = pool.amounts + pool.plain
    for value, src in candidates:
        if close_to(m.value, value, tol):
            return src
    return None


CITATION_RE = re.compile(r"\[(?:p|pp|page|pages)\.?\s*[\d,\s–\-]+\]|\b(?:page|pages|p\.|pp\.)\s*\d+(?:\s*[–\-,]\s*\d+)*",
                         re.I)


def check_text(text: str, pool: EvidencePool) -> list[NumberCheck]:
    """Check every financial-looking number in generated text (page citations are skipped)."""
    skip = [(c.start(), c.end()) for c in CITATION_RE.finditer(text)]
    checks: list[NumberCheck] = []
    for m in find_numbers(text):
        if not m.is_financial or any(a <= m.start < b for a, b in skip):
            continue
        src = _match(m, pool)
        checks.append(NumberCheck(m.raw, m.start, m.end, src is not None, src or ""))
    return checks


def highlight_html(text: str, checks: list[NumberCheck]) -> str:
    """Wrap checked numbers: green = backed by evidence, red = unverified."""
    import html as _html

    out, pos = [], 0
    for c in sorted(checks, key=lambda c: c.start):
        out.append(_html.escape(text[pos:c.start]))
        frag = _html.escape(text[c.start:c.end])
        if c.verified:
            out.append(f'<span class="num-ok" title="Verified: {c.source}">{frag}</span>')
        else:
            out.append(f'<span class="num-bad" title="Not found in the report or computed figures">{frag}</span>')
        pos = c.end
    out.append(_html.escape(text[pos:]))
    return "".join(out)
