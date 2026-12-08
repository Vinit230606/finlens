"""Finding and normalising numbers in financial text.

Handles Western (1,234,567) and Indian (12,34,567) digit grouping, accounting
negatives "(1,234)", currencies ($, ₹, Rs.), percentages and scale words
(thousand, million, billion, lakh, crore).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SCALES = {
    "thousand": 1e3, "thousands": 1e3,
    "million": 1e6, "millions": 1e6, "mn": 1e6, "mm": 1e6,
    "billion": 1e9, "billions": 1e9, "bn": 1e9,
    "trillion": 1e12,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
}

UNIT_MULTIPLIERS = {
    "units": 1.0, "thousands": 1e3, "millions": 1e6, "billions": 1e9,
    "lakhs": 1e5, "crores": 1e7,
}

NUM_RE = re.compile(
    r"""
    (?<![\w.,/])
    (?P<open>\()?
    (?P<cur>US\$|\$|₹|Rs\.?|INR|USD|€|£)?\s?
    (?P<sign>[-−–])?
    (?P<int>\d{1,3}(?:,\d{2,3})+(?![\d])|\d+)
    (?P<dec>\.\d+)?
    (?P<close>\))?
    (?:\s?(?P<pct>%|percent\b|per\ cent\b))?
    (?:\s?(?P<scale>thousands?|millions?|billions?|trillion|lakhs?|lacs?|crores?|mn|mm|bn|cr)\b)?
    """,
    re.X | re.I,
)


@dataclass
class Mention:
    raw: str
    base: float            # number as written (signed), no scale applied
    value: float           # base × scale word (if any)
    decimals: int
    is_percent: bool
    scale: float | None
    currency: str | None
    grouped: bool          # had thousands separators
    start: int
    end: int

    @property
    def is_year(self) -> bool:
        return (not self.grouped and self.decimals == 0 and not self.is_percent and not self.scale
                and not self.currency and 1900 <= abs(self.base) <= 2100)

    @property
    def is_financial(self) -> bool:
        """Worth checking: has a currency, scale, %, separators, decimals, or is large."""
        if self.is_year:
            return False
        return bool(self.currency or self.scale or self.is_percent or self.grouped
                    or self.decimals > 0 or abs(self.base) >= 100)


def find_numbers(text: str) -> list[Mention]:
    out: list[Mention] = []
    for m in NUM_RE.finditer(text or ""):
        int_part = m.group("int")
        dec = m.group("dec") or ""
        try:
            base = float(int_part.replace(",", "") + dec)
        except ValueError:
            continue
        negative = bool(m.group("sign")) or (bool(m.group("open")) and bool(m.group("close")))
        if negative:
            base = -base
        scale_word = (m.group("scale") or "").lower().rstrip(".")
        scale = SCALES.get(scale_word) if scale_word else None
        raw = m.group(0).strip()
        # Drop a stray unmatched bracket from the raw text
        if m.group("open") and not m.group("close"):
            raw = raw.lstrip("(").strip()
        out.append(Mention(
            raw=raw, base=base, value=base * (scale or 1.0),
            decimals=len(dec) - 1 if dec else 0,
            is_percent=bool(m.group("pct")), scale=scale,
            currency=m.group("cur"), grouped="," in int_part,
            start=m.start(), end=m.end(),
        ))
    return out


# Indian PDFs often lose the rupee glyph in text extraction and print it as 'H' or '`' glued to the number
# ("H64.00", "`1,234"). Only used for extracted values and their page check, never for generated text.
LOST_RUPEE_RE = re.compile(r"(?<![A-Za-z])[H`](?=\(?\s?\d)")


def strip_lost_rupee(text: str) -> str:
    return LOST_RUPEE_RE.sub("", text)


def parse_number(text: str | None) -> float | None:
    """Parse one value as written in a statement, e.g. '394,328', '(1,234.5)', '₹ 12,345', 'H64.00'."""
    if not text:
        return None
    t = strip_lost_rupee(text.strip())
    if t in {"-", "—", "–", "nil", "Nil", "NIL"}:
        return 0.0
    found = [m for m in find_numbers(t) if not m.is_year] or find_numbers(t)
    return found[0].base if found else None


def tolerance(m: Mention) -> float:
    """How far off a stated number can be and still count as the same figure.

    A rounded "$394.3 billion" is allowed half a unit of its last digit (±$0.05 billion).
    A number written at full precision ("$12,354.6 million") gets almost no slack, so
    transposed digits are caught.
    """
    scale = m.scale or 1.0
    rounding = 0.5 * (10 ** -m.decimals) * scale
    return max(abs(m.value) * 1e-9, rounding)


def close_to(stated: float, candidate: float, tol: float) -> bool:
    return abs(abs(stated) - abs(candidate)) <= tol


def human(value: float | None, currency: str = "", per_share: bool = False) -> str:
    """Readable amount: $394.33B, ₹1,234.5 Cr, $6.11/share."""
    if value is None:
        return "—"
    sign = "-" if value < 0 else ""
    v = abs(value)
    sym = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}.get((currency or "").upper(), "")
    if per_share:
        return f"{sign}{sym}{v:,.2f}/share"
    if (currency or "").upper() == "INR":
        if v >= 1e7:
            return f"{sign}{sym}{v / 1e7:,.1f} Cr"
        if v >= 1e5:
            return f"{sign}{sym}{v / 1e5:,.1f} L"
        return f"{sign}{sym}{v:,.0f}"
    for div, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= div:
            return f"{sign}{sym}{v / div:,.2f}{suffix}"
    return f"{sign}{sym}{v:,.2f}"
