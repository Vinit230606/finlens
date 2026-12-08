"""Financial ratios, computed in plain Python from verified figures only.

The LLM never does arithmetic. If an input figure couldn't be verified on its page,
the ratio that depends on it is skipped and the reason is shown.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .extraction import Metric


@dataclass
class Ratio:
    key: str
    label: str
    value: float | None
    unit: str                 # "%" (stored as a fraction), "x", or "amount"
    formula: str
    inputs: list[str]
    status: str               # "computed" | "skipped"
    note: str = ""

    def display(self, currency: str = "") -> str:
        from .numbers import human

        if self.value is None:
            return "—"
        if self.unit == "%":
            return f"{self.value * 100:.1f}%"
        if self.unit == "x":
            return f"{self.value:.2f}x"
        return human(self.value, currency)


# key, label, unit, formula, numerator spec, denominator spec
# spec = (metric_key, "current" | "prior")
RATIO_SPECS = [
    ("revenue_growth", "Revenue growth (YoY)", "%", "(Revenue − prior Revenue) / |prior Revenue|", None, None),
    ("net_income_growth", "Net income growth (YoY)", "%", "(Net income − prior) / |prior|", None, None),
    ("operating_margin", "Operating margin", "%", "Operating income / Revenue",
     ("operating_income", "current"), ("revenue", "current")),
    ("net_margin", "Net margin", "%", "Net income / Revenue", ("net_income", "current"), ("revenue", "current")),
    ("roe", "Return on equity", "%", "Net income / Total equity", ("net_income", "current"), ("total_equity", "current")),
    ("roa", "Return on assets", "%", "Net income / Total assets", ("net_income", "current"), ("total_assets", "current")),
    ("liabilities_to_equity", "Liabilities to equity", "x", "Total liabilities / Total equity",
     ("total_liabilities", "current"), ("total_equity", "current")),
    ("equity_ratio", "Equity ratio", "%", "Total equity / Total assets", ("total_equity", "current"), ("total_assets", "current")),
    ("cash_conversion", "Cash conversion", "x", "Operating cash flow / Net income",
     ("operating_cash_flow", "current"), ("net_income", "current")),
    ("free_cash_flow", "Free cash flow", "amount", "Operating cash flow − Capex", None, None),
]


def _get(metrics: dict[str, Metric], key: str, which: str) -> tuple[float | None, str]:
    m = metrics.get(key)
    if m is None or not m.found:
        return None, f"{key} not found"
    if which == "current":
        if not m.trusted:
            return None, f"{m.label} could not be verified"
        return m.current, ""
    if m.prior_status != "verified" or m.prior is None:
        return None, f"prior-year {m.label} could not be verified"
    return m.prior, ""


def compute_ratios(metric_list: list[Metric]) -> list[Ratio]:
    metrics = {m.key: m for m in metric_list}
    out: list[Ratio] = []
    for key, label, unit, formula, num, den in RATIO_SPECS:
        value, note, inputs = None, "", []
        if key in ("revenue_growth", "net_income_growth"):
            base = "revenue" if key == "revenue_growth" else "net_income"
            cur, n1 = _get(metrics, base, "current")
            pri, n2 = _get(metrics, base, "prior")
            inputs = [f"{base} (current)", f"{base} (prior)"]
            if cur is not None and pri not in (None, 0):
                value = (cur - pri) / abs(pri)
            note = n1 or n2 or ("prior value is zero" if pri == 0 else "")
        elif key == "free_cash_flow":
            ocf, n1 = _get(metrics, "operating_cash_flow", "current")
            capex, n2 = _get(metrics, "capex", "current")
            inputs = ["operating_cash_flow", "capex"]
            if ocf is not None and capex is not None:
                value = ocf - abs(capex)
            note = n1 or n2
        else:
            a, n1 = _get(metrics, *num)
            b, n2 = _get(metrics, *den)
            inputs = [num[0], den[0]]
            if a is not None and b not in (None, 0):
                value = a / b
            note = n1 or n2 or ("denominator is zero" if b == 0 else "")
        out.append(Ratio(key, label, value, unit, formula, inputs,
                         "computed" if value is not None else "skipped", "" if value is not None else note))
    return out


@dataclass
class IdentityCheck:
    status: str          # "pass" | "warn" | "skipped"
    message: str
    difference_pct: float | None = None


def balance_sheet_identity(metric_list: list[Metric], tolerance: float = 0.02) -> IdentityCheck:
    """Assets should equal Liabilities + Equity. A cheap, powerful sanity check."""
    m = {x.key: x for x in metric_list}
    a, l, e = m.get("total_assets"), m.get("total_liabilities"), m.get("total_equity")
    if not (a and l and e and a.trusted and l.trusted and e.trusted and a.current):
        return IdentityCheck("skipped", "Needs verified total assets, total liabilities and total equity.")
    diff = (a.current - (l.current + e.current)) / a.current
    if abs(diff) <= tolerance:
        return IdentityCheck("pass", "Assets = Liabilities + Equity (within 2%).", diff)
    return IdentityCheck("warn", f"Assets differ from Liabilities + Equity by {diff * 100:.1f}%. Often caused by "
                         "non-controlling interests or mezzanine equity, or a mis-extracted figure.", diff)


def ratio_to_dict(r: Ratio) -> dict:
    return asdict(r)
