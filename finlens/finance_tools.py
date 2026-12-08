"""Finance calculators. The assistant's LLM chooses a calculator and its inputs;
these functions do the arithmetic, so every number in an answer is computed, not guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


def _r(x: float, n: int = 2) -> float:
    return round(float(x), n)


def emi(principal: float, annual_rate_pct: float, years: float) -> dict:
    n = round(years * 12)
    r = annual_rate_pct / 100 / 12
    if n <= 0:
        raise ValueError("Tenure must be positive.")
    pay = principal / n if r == 0 else principal * r * (1 + r) ** n / ((1 + r) ** n - 1)
    total = pay * n
    return {"monthly_emi": _r(pay), "months": n, "total_payment": _r(total), "total_interest": _r(total - principal),
            "interest_share_pct": _r(100 * (total - principal) / total, 1),
            "formula": "EMI = P·r·(1+r)^n / ((1+r)^n − 1), r = monthly rate, n = months"}


def sip_future_value(monthly_investment: float, annual_return_pct: float, years: float,
                     annual_step_up_pct: float = 0.0) -> dict:
    """Monthly SIP, invested at the start of each month, compounded monthly; optional yearly step-up."""
    r = annual_return_pct / 100 / 12
    months = round(years * 12)
    value, invested, amount = 0.0, 0.0, monthly_investment
    for m in range(months):
        if m and m % 12 == 0:
            amount *= 1 + annual_step_up_pct / 100
        value = (value + amount) * (1 + r)
        invested += amount
    return {"future_value": _r(value), "total_invested": _r(invested), "estimated_gains": _r(value - invested),
            "wealth_ratio_x": _r(value / invested if invested else 0, 2),
            "assumption": "contributions at the start of each month, constant return, no taxes or costs"}


def lumpsum_future_value(amount: float, annual_return_pct: float, years: float) -> dict:
    fv = amount * (1 + annual_return_pct / 100) ** years
    return {"future_value": _r(fv), "invested": _r(amount), "estimated_gains": _r(fv - amount),
            "formula": "FV = PV·(1+r)^t (annual compounding)"}


def required_monthly_sip(target_amount: float, annual_return_pct: float, years: float) -> dict:
    r = annual_return_pct / 100 / 12
    n = round(years * 12)
    if n <= 0:
        raise ValueError("Years must be positive.")
    factor = n if r == 0 else ((1 + r) ** n - 1) / r * (1 + r)
    sip = target_amount / factor
    return {"monthly_sip_needed": _r(sip), "months": n, "total_invested": _r(sip * n),
            "assumption": "contributions at the start of each month, constant return"}


def cagr(start_value: float, end_value: float, years: float) -> dict:
    if start_value <= 0 or end_value <= 0 or years <= 0:
        raise ValueError("Start value, end value and years must be positive.")
    g = (end_value / start_value) ** (1 / years) - 1
    return {"cagr_pct": _r(g * 100), "formula": "CAGR = (End/Start)^(1/years) − 1"}


def inflation_adjust(amount: float, inflation_pct: float, years: float,
                     direction: str = "future_cost") -> dict:
    f = (1 + inflation_pct / 100) ** years
    if direction == "todays_value":
        return {"value_in_todays_money": _r(amount / f), "purchasing_power_lost_pct": _r(100 * (1 - 1 / f), 1)}
    return {"future_cost": _r(amount * f), "increase_pct": _r(100 * (f - 1), 1)}


def retirement_corpus(monthly_expense_today: float, years_to_retirement: float, years_in_retirement: float,
                      inflation_pct: float, return_after_retirement_pct: float) -> dict:
    """Corpus needed at retirement to fund inflation-rising monthly expenses (growing annuity, paid monthly)."""
    exp_at_ret = monthly_expense_today * (1 + inflation_pct / 100) ** years_to_retirement
    r = (1 + return_after_retirement_pct / 100) ** (1 / 12) - 1
    g = (1 + inflation_pct / 100) ** (1 / 12) - 1
    n = round(years_in_retirement * 12)
    if abs(r - g) < 1e-12:
        corpus = exp_at_ret * n
    else:
        corpus = exp_at_ret * (1 - ((1 + g) / (1 + r)) ** n) / (r - g) * (1 + r)  # payments at start of month
    return {"monthly_expense_at_retirement": _r(exp_at_ret), "corpus_needed": _r(corpus),
            "assumption": "expenses rise with inflation; corpus earns a constant return; withdrawals at month start"}


def npv(rate_pct: float, cashflows: list[float]) -> dict:
    """cashflows[0] is today (usually negative), then one per period."""
    r = rate_pct / 100
    v = sum(cf / (1 + r) ** t for t, cf in enumerate(cashflows))
    return {"npv": _r(v), "periods": len(cashflows) - 1}


def irr(cashflows: list[float]) -> dict:
    if not (any(c < 0 for c in cashflows) and any(c > 0 for c in cashflows)):
        raise ValueError("IRR needs at least one negative and one positive cash flow.")

    def f(r: float) -> float:
        return sum(cf / (1 + r) ** t for t, cf in enumerate(cashflows))

    lo, hi = -0.99, 10.0
    if f(lo) * f(hi) > 0:
        raise ValueError("No IRR found between −99% and 1000%.")
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return {"irr_pct": _r(mid * 100)}


def fd_maturity(principal: float, annual_rate_pct: float, years: float, compounding_per_year: int = 4) -> dict:
    k = compounding_per_year
    m = principal * (1 + annual_rate_pct / 100 / k) ** (k * years)
    eff = (1 + annual_rate_pct / 100 / k) ** k - 1
    return {"maturity_amount": _r(m), "interest_earned": _r(m - principal), "effective_annual_yield_pct": _r(eff * 100)}


def valuation_multiples(price: float, eps: float | None = None, book_value_per_share: float | None = None,
                        dividend_per_share: float | None = None) -> dict:
    out: dict[str, Any] = {}
    if eps:
        out["pe_ratio_x"] = _r(price / eps)
        out["earnings_yield_pct"] = _r(100 * eps / price)
    if book_value_per_share:
        out["pb_ratio_x"] = _r(price / book_value_per_share)
    if dividend_per_share:
        out["dividend_yield_pct"] = _r(100 * dividend_per_share / price)
    if not out:
        raise ValueError("Give at least one of eps, book_value_per_share, dividend_per_share.")
    return out


def emergency_fund(monthly_expenses: float, months: int = 6) -> dict:
    return {"emergency_fund_target": _r(monthly_expenses * months), "months_covered": months}


def debt_to_income(total_monthly_emis: float, monthly_income: float) -> dict:
    ratio = total_monthly_emis / monthly_income
    band = "comfortable" if ratio <= 0.35 else "stretched" if ratio <= 0.5 else "high"
    return {"debt_to_income_pct": _r(ratio * 100, 1), "assessment": band,
            "note": "Many lenders look for total EMIs below roughly 40-50% of income; lower is safer."}


@dataclass
class Calculator:
    name: str
    description: str
    params: dict[str, str]
    func: Callable[..., dict]
    required: list[str] = field(default_factory=list)


CALCULATORS = {c.name: c for c in [
    Calculator("emi", "Loan EMI, total interest and interest share for a home/car/personal loan.",
               {"principal": "number", "annual_rate_pct": "number", "years": "number"}, emi,
               ["principal", "annual_rate_pct", "years"]),
    Calculator("sip_future_value", "Future value of a monthly SIP, optional yearly step-up.",
               {"monthly_investment": "number", "annual_return_pct": "number", "years": "number",
                "annual_step_up_pct": "number (optional)"}, sip_future_value,
               ["monthly_investment", "annual_return_pct", "years"]),
    Calculator("lumpsum_future_value", "Future value of a one-time investment.",
               {"amount": "number", "annual_return_pct": "number", "years": "number"}, lumpsum_future_value,
               ["amount", "annual_return_pct", "years"]),
    Calculator("required_monthly_sip", "Monthly SIP needed to reach a target amount.",
               {"target_amount": "number", "annual_return_pct": "number", "years": "number"}, required_monthly_sip,
               ["target_amount", "annual_return_pct", "years"]),
    Calculator("cagr", "Compound annual growth rate between two values.",
               {"start_value": "number", "end_value": "number", "years": "number"}, cagr,
               ["start_value", "end_value", "years"]),
    Calculator("inflation_adjust", "Future cost of something today, or today's value of a future amount.",
               {"amount": "number", "inflation_pct": "number", "years": "number",
                "direction": "'future_cost' or 'todays_value'"}, inflation_adjust,
               ["amount", "inflation_pct", "years"]),
    Calculator("retirement_corpus", "Corpus needed at retirement for inflation-rising monthly expenses.",
               {"monthly_expense_today": "number", "years_to_retirement": "number",
                "years_in_retirement": "number", "inflation_pct": "number", "return_after_retirement_pct": "number"},
               retirement_corpus, ["monthly_expense_today", "years_to_retirement", "years_in_retirement",
                                   "inflation_pct", "return_after_retirement_pct"]),
    Calculator("npv", "Net present value of cash flows (first is today).",
               {"rate_pct": "number", "cashflows": "list of numbers"}, npv, ["rate_pct", "cashflows"]),
    Calculator("irr", "Internal rate of return of cash flows (first is today, usually negative).",
               {"cashflows": "list of numbers"}, irr, ["cashflows"]),
    Calculator("fd_maturity", "Fixed deposit maturity amount and effective yield.",
               {"principal": "number", "annual_rate_pct": "number", "years": "number",
                "compounding_per_year": "integer (optional, default 4)"}, fd_maturity,
               ["principal", "annual_rate_pct", "years"]),
    Calculator("valuation_multiples", "P/E, P/B, earnings yield and dividend yield from per-share data.",
               {"price": "number", "eps": "number (optional)", "book_value_per_share": "number (optional)",
                "dividend_per_share": "number (optional)"}, valuation_multiples, ["price"]),
    Calculator("emergency_fund", "Emergency fund target from monthly expenses.",
               {"monthly_expenses": "number", "months": "integer (optional, default 6)"}, emergency_fund,
               ["monthly_expenses"]),
    Calculator("debt_to_income", "Share of monthly income going to EMIs, with an assessment.",
               {"total_monthly_emis": "number", "monthly_income": "number"}, debt_to_income,
               ["total_monthly_emis", "monthly_income"]),
]}


def run_calculator(name: str, args: dict) -> dict:
    calc = CALCULATORS.get(name)
    if calc is None:
        raise ValueError(f"Unknown calculator: {name}")
    missing = [p for p in calc.required if args.get(p) in (None, "")]
    if missing:
        raise ValueError(f"Missing inputs: {', '.join(missing)}")
    clean: dict[str, Any] = {}
    for k, v in args.items():
        if k not in calc.params:
            continue
        kind = calc.params[k]
        if kind.startswith("list"):
            clean[k] = [float(x) for x in (v if isinstance(v, list) else str(v).replace(";", ",").split(","))]
        elif kind.startswith("integer"):
            clean[k] = int(float(v))
        elif kind.startswith("number"):
            clean[k] = float(str(v).replace(",", "").replace("%", ""))
        else:
            clean[k] = v
    return calc.func(**clean)


def catalog() -> str:
    return "\n".join(f"- {c.name}({', '.join(f'{k}: {t}' for k, t in c.params.items())}): {c.description}"
                     for c in CALCULATORS.values())
