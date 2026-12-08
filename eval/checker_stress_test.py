"""Stress-test the number checker on synthetic statements (offline, no API, reproducible).

Generates random financial statements, then sentences that cite either the TRUE figures
(in the varied formats analysts use) or CORRUPTED ones (small/medium/large errors,
transposed digits, wrong scale, invented percentages). Measures:

  * false-alarm rate: true numbers wrongly flagged
  * detection rate:   corrupted numbers correctly flagged, by error type/size

Usage: python -m eval.checker_stress_test [--trials 2000] [--seed 7]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finlens.verification import build_pool, check_text  # noqa: E402

LINE_ITEMS = ["Total revenue", "Cost of revenue", "Gross profit", "Research and development",
              "Selling, general and administrative", "Operating income", "Interest expense",
              "Income before taxes", "Provision for income taxes", "Net income",
              "Total assets", "Total liabilities", "Total equity", "Cash and cash equivalents",
              "Net cash provided by operating activities", "Capital expenditures"]


def make_statement(rng: random.Random) -> tuple[str, dict[str, float], dict[str, float]]:
    """Return (statement text in millions, current values in USD, computed ratios)."""
    rev = rng.uniform(800, 400_000)
    vals = {item: rev * rng.uniform(0.02, 1.6) for item in LINE_ITEMS}
    vals["Total revenue"] = rev
    lines = ["CONSOLIDATED FINANCIAL STATEMENTS", "(In millions)", "Year | 2024 | 2023"]
    for item, v in vals.items():
        lines.append(f"{item} | {v:,.1f} | {v * rng.uniform(0.8, 1.1):,.1f}")
    usd = {k: round(v, 1) * 1e6 for k, v in vals.items()}
    ratios = {"Operating margin": usd["Operating income"] / usd["Total revenue"],
              "Net margin": usd["Net income"] / usd["Total revenue"]}
    return "\n".join(lines), usd, ratios


def fmt_true(rng: random.Random, usd: float) -> str:
    style = rng.choice(["billion", "million", "plain_m"])
    if style == "billion" and usd >= 1e9:
        return f"${usd / 1e9:,.{rng.choice([1, 2])}f} billion"
    if style == "plain_m":
        return f"{usd / 1e6:,.1f}"
    return f"${usd / 1e6:,.{rng.choice([0, 1])}f} million"


def corrupt(rng: random.Random, usd: float) -> tuple[str, str]:
    kind = rng.choice(["small", "medium", "large", "transpose", "scale"])
    if kind == "small":
        f = 1 + rng.choice([-1, 1]) * rng.uniform(0.01, 0.03)
    elif kind == "medium":
        f = 1 + rng.choice([-1, 1]) * rng.uniform(0.03, 0.10)
    elif kind == "large":
        f = 1 + rng.choice([-1, 1]) * rng.uniform(0.10, 0.60)
    elif kind == "scale":
        f = rng.choice([1e3, 1e-3])
    else:  # swap two adjacent digits of the millions figure
        s = f"{usd / 1e6:,.1f}"
        digits = [i for i, ch in enumerate(s) if ch.isdigit()]
        for _ in range(10):
            i = rng.choice(digits[:-1])
            j = i + 1 if s[i + 1].isdigit() else i + 2
            if j < len(s) and s[j].isdigit() and s[i] != s[j]:
                lst = list(s)
                lst[i], lst[j] = lst[j], lst[i]
                return f"${''.join(lst)} million", kind
        f = 1.07
    return fmt_true(rng, usd * f), kind


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--trials", type=int, default=2000)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()
    rng = random.Random(args.seed)

    true_total = true_flagged = 0
    det = defaultdict(lambda: [0, 0])  # kind -> [flagged, total]
    for _ in range(args.trials):
        text, usd, ratios = make_statement(rng)
        pool = build_pool([text], ratios=[(v, "%") for v in ratios.values()])
        item = rng.choice(list(usd))
        # true sentence
        sent = f"{item} was {fmt_true(rng, usd[item])} in 2024 [p. 4]."
        ratio_name, rv = rng.choice(list(ratios.items()))
        sent += f" {ratio_name} was {rv * 100:.1f}%."
        for c in check_text(sent, pool):
            true_total += 1
            true_flagged += not c.verified
        # corrupted sentence
        fake, kind = corrupt(rng, usd[item])
        checks = check_text(f"{item} was {fake}.", pool)
        det[kind][1] += 1
        det[kind][0] += any(not c.verified for c in checks)
        # invented percentage the model "calculated" itself
        invented = rng.uniform(1, 60)
        if all(abs(invented - v * 100) > 0.6 for v in ratios.values()):
            checks = check_text(f"Costs grew {invented:.1f}% year over year.", pool)
            det["invented_percent"][1] += 1
            det["invented_percent"][0] += any(not c.verified for c in checks)

    result = {
        "trials": args.trials,
        "true_numbers_checked": true_total,
        "false_alarm_rate_pct": round(100 * true_flagged / max(1, true_total), 2),
        "detection_rate_pct": {k: round(100 * f / t, 1) for k, (f, t) in sorted(det.items())},
        "overall_detection_pct": round(100 * sum(f for f, _ in det.values()) / sum(t for _, t in det.values()), 1),
    }
    print(json.dumps(result, indent=2))
    out = ROOT / "eval" / "results" / "checker_stress_test.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
