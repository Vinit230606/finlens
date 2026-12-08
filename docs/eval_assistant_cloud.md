# Finance assistant eval: cloud mode

`python -m eval.assistant_eval --mode cloud`, 8 Dec, model `gemini-3.5-flash-lite` (the Flash models' daily
quota was used up). The per-question results below are copied from the run's console output: the JSON file
wasn't saved because of a Windows encoding bug (₹ can't be written in cp1252), which was fixed afterwards.

| Metric | Result |
|---|---|
| Tool selection | 86.7% (13 of 15) |
| Numeric answer accuracy (13 numeric questions) | 100.0% |
| Answers with unbacked numbers | 13.3% (2 of 15) |
| Average seconds per answer | 24.3 |

| # | Question | Expected tool used | Answer correct | Unbacked numbers (shown red) |
|---|---|---|---|---|
| 1 | EMI on ₹50 lakh at 8.5% for 20 years | yes | yes | - |
| 2 | EMI on a ₹10 lakh car loan at 9% for 5 years | yes | yes | - |
| 3 | SIP of ₹10,000 a month for 10 years at 12% | yes | yes | - |
| 4 | Monthly SIP needed for ₹1 crore in 15 years at 12% | yes | yes | - |
| 5 | CAGR from ₹200 to ₹500 in 6 years | yes | yes | - |
| 6 | ₹1 lakh lump sum for 10 years at 10% | yes | yes | - |
| 7 | ₹50,000 with 6% inflation for 10 years | **no** | yes | ₹89,542 |
| 8 | IRR of −1,00,000 then 30k / 40k / 50k | yes | yes | - |
| 9 | NPV at 10% of −1000, 300, 400, 500 | yes | yes | - |
| 10 | FD of ₹2 lakh at 7% for 3 years, quarterly | yes | yes | - |
| 11 | Emergency fund for ₹40,000 monthly expenses | yes | yes | - |
| 12 | Debt-to-income with ₹1.2 lakh income, ₹55,000 EMIs | yes | yes | 40% |
| 13 | P/E at ₹1,500 price and ₹60 EPS | yes | yes | - |
| 14 | ROCE vs ROE (concept) | **no** | n/a | - |
| 15 | Promoter pledge (concept) | yes | n/a | - |

Misses:
- **#7:** the model answered without calling `inflation_adjust`. Its ₹89,542 happens to be correct, but no tool
  backed it, so it was shown red. That's the checker working as designed.
- **#12:** the model added a "40%" rule-of-thumb threshold that no tool or source gave (shown red).
- **#14:** ROCE vs ROE was explained without `lookup_concept`.

Private mode (`--mode private`) hasn't been run, because Ollama isn't installed yet.
