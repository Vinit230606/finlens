"""Show the numeric facts in an Indian results XBRL / iXBRL file, to confirm concept names.

Usage:
    python -m eval.inspect_xbrl path/to/filing.html                 # everything
    python -m eval.inspect_xbrl path/to/filing.html --grep profit   # filter by concept name
    python -m eval.inspect_xbrl path/to/filing.html --truth         # what ground_truth() would pick
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from finlens.india_xbrl import fiscal_year_end, ground_truth, inspect, parse_filing  # noqa: E402
from finlens.numbers import human  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--grep", default="")
    p.add_argument("--truth", action="store_true")
    a = p.parse_args()
    f = parse_filing(Path(a.file).read_bytes())
    print(f"inline={f.inline} facts={len(f.facts)} contexts={len(f.contexts)} info={f.info}")
    print(f"fiscal year end: {fiscal_year_end(f)}\n")
    if a.truth:
        for k, v in ground_truth(f).items():
            print(f"{k:<22} {v:>22,.2f}   ({human(v, 'INR', k == 'eps_diluted')})")
        return 0
    for r in inspect(f, a.grep):
        dim = " [dimensional]" if r["dimensional"] else ""
        print(f"{r['concept'][:70]:<70} {str(r['end']):<11} {str(r['days'] or 'instant'):>7}  {r['value']:>20,.2f}{dim}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
