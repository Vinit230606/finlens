"""Evaluate the finance assistant on questions with known answers.

For each question we check:
  * tool choice: did it call the expected calculator?
  * correctness: does the answer contain the expected number (within rounding)?
  * honesty: how many numbers in the answer were NOT backed by tools/sources?
Runs against the AI of your choice:  python -m eval.assistant_eval --mode cloud|private
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finlens.assistant import FinanceAssistant  # noqa: E402
from finlens.llm import Budget, make_llm  # noqa: E402
from finlens.numbers import find_numbers  # noqa: E402

CASES = [
    ("What is the EMI on a ₹50 lakh home loan at 8.5% for 20 years?", "emi", 43391),
    ("I borrow 10 lakh for a car at 9% for 5 years. Monthly EMI?", "emi", 20758),
    ("If I invest ₹10,000 a month in a SIP for 10 years at 12%, what will I have?", "sip_future_value", 2323391),
    ("How much monthly SIP do I need to reach ₹1 crore in 15 years assuming 12% returns?", "required_monthly_sip", 19819),
    ("A stock went from ₹200 to ₹500 in 6 years. What's the CAGR?", "cagr", 16.5),
    ("What will ₹1 lakh invested once grow to in 10 years at 10% a year?", "lumpsum_future_value", 259374),
    ("Something costs ₹50,000 today. With 6% inflation, what will it cost in 10 years?", "inflation_adjust", 89542),
    ("What's the IRR of investing 1,00,000 now and getting 30,000, 40,000, 50,000 over the next 3 years?", "irr", 8.9),
    ("NPV at 10% of -1000 today followed by 300, 400 and 500?", "npv", -21.04),
    ("FD of ₹2 lakh at 7% for 3 years compounded quarterly: maturity value?", "fd_maturity", 246287),
    ("My monthly expenses are ₹40,000. How big should my emergency fund be for 6 months?", "emergency_fund", 240000),
    ("I earn ₹1.2 lakh a month and pay EMIs of ₹55,000. Is my debt too high?", "debt_to_income", 45.8),
    ("A share trades at ₹1,500 with EPS of ₹60. What's the P/E?", "valuation_multiples", 25),
    ("What is ROCE and how is it different from ROE?", "lookup_concept", None),
    ("Explain what a promoter pledge is and why it matters.", "lookup_concept", None),
]


def contains_number(text: str, expected: float) -> bool:
    for m in find_numbers(text):
        tol = max(abs(expected) * 0.005, 0.51 if m.decimals == 0 else 0.051)
        if abs(abs(m.value) - abs(expected)) <= tol:
            return True
    return False


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["cloud", "private"], default="cloud")
    p.add_argument("--delay", type=float, default=3.0)
    args = p.parse_args()
    llm = make_llm(args.mode, Budget(10_000))
    if hasattr(llm, "daily"):
        llm.daily = None
    rows = []
    for i, (q, tool, expected) in enumerate(CASES, 1):
        t0 = time.time()
        try:
            res = FinanceAssistant(llm).ask(q)
            tools = [c.tool for c in res.calls if c.ok]
            row = {"q": q, "expected_tool": tool, "tools": tools, "tool_ok": tool in tools,
                   "correct": None if expected is None else contains_number(res.answer, expected),
                   "unbacked": res.unbacked, "seconds": round(time.time() - t0, 1), "answer": res.answer}
        except Exception as e:
            row = {"q": q, "expected_tool": tool, "error": str(e), "tool_ok": False, "correct": False, "unbacked": []}
        rows.append(row)
        print(f"{i:>2}. tool {'✓' if row['tool_ok'] else '✗'} · answer "
              f"{'—' if row.get('correct') is None else '✓' if row['correct'] else '✗'} · unbacked {row['unbacked']}")
        time.sleep(args.delay)
    numeric = [r for r in rows if r.get("correct") is not None]
    summary = {
        "mode": args.mode, "cases": len(rows),
        "tool_selection_pct": round(100 * sum(r["tool_ok"] for r in rows) / len(rows), 1),
        "numeric_answer_accuracy_pct": round(100 * sum(bool(r["correct"]) for r in numeric) / len(numeric), 1),
        "answers_with_unbacked_numbers_pct": round(100 * sum(bool(r["unbacked"]) for r in rows) / len(rows), 1),
        "avg_seconds": round(sum(r.get("seconds", 0) for r in rows) / len(rows), 1),
    }
    print(json.dumps(summary, indent=2))
    out = ROOT / "eval" / "results" / f"assistant_{args.mode}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
