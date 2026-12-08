# India evaluation: every miss and its cause

Answer key: each company's consolidated FY2026 results filing (XBRL) from NSE. Tolerance ±0.5%. Model
`gemini-3.5-flash-lite`, keyword-only retrieval. Tables: `docs/eval_india_baseline.md` (before) and
`docs/eval_india_after.md` (after).

The two runs did not score the same companies. Gemini returned 503 "high demand" for INFY, MARUTI and TITAN in
the before run and for ITC in the after run (ITC was re-run on its own). NESTLEIND failed in both runs: NSE serves
its FY2026 annual report as a 1.7 MB PDF that opens with 0 pages (the server sends exactly that many bytes, so
the file itself is broken).

## Before: 61 of 72 correct (84.7%), 8 companies

| Company | Figure | Cause | Fixed by |
|---|---|---|---|
| ITC | revenue, net income, diluted EPS | **Wrong statement**: the consolidated P&L heading is printed "Proﬁt" with the 'ﬁ' ligature, so it wasn't recognised and the standalone P&L was used (revenue ₹81,640 Cr vs ₹89,913 Cr) | ligature-safe heading match |
| HCLTECH | capex | **Wrong statement**: the 485-page report was cut at `MAX_PAGES=400` from `.env`, so the consolidated statements (after p. 400) were never loaded; the standalone cash flow was used | eval run with `MAX_PAGES=600` (the new default) |
| HINDUNILVR | diluted EPS | **Parsing**: the PDF text reads `H64.00` (the ₹ glyph became "H"), which parsed to nothing | lost-rupee-glyph handling for copied values |
| TCS, HINDUNILVR, ITC, ASIANPAINT, ULTRACEMCO | total liabilities | **No such line**: see below | not fixed |
| ASIANPAINT | capex | **Answer-key concept**: see below | not fixed |

## After: 91 of 99 correct (91.9%), 11 companies; precision of "verified" 98.9%

| Company | Figure | Cause |
|---|---|---|
| TCS, INFY, HINDUNILVR, ASIANPAINT, TITAN, ULTRACEMCO, ITC | total liabilities | The consolidated balance sheet has **no "Total liabilities" line**, only "Total non-current liabilities", "Total current liabilities" and "Total equity and liabilities". The extractor correctly reports *not found* (it is told never to calculate), and XBRL's `Liabilities` is a filed subtotal. |
| ASIANPAINT | capex | The cash flow prints "Purchase of property, plant and equipment and other intangible assets (1,467.02)"; XBRL `PurchaseOfPropertyPlantAndEquipment…` is ₹1,487.32 Cr. FinLens copied the number printed in the statement correctly (verified on p. 236), so the difference is in the answer key's concept or a reclassification. |

The verifier's catch rate is 0% because the one wrong figure (Asian Paints capex) really is printed on the cited
page. Value-on-page checks can't catch a correct copy of a differently defined number.

## Not done (needs a decision)

- **Total liabilities** accounts for 7 of the 8 remaining misses. It could be computed in Python as
  non-current + current liabilities, with both inputs verified on the page. The accuracy rules allow that
  (sums are done in code), but it adds two extracted figures and a "computed" status, so it isn't a prompt-only change.
- **Asian Paints capex**: check the XBRL against the notes. If the filing includes an extra item, add a
  hand-checked override to `eval/india_answer_key.csv`, or keep it as a documented definition mismatch.
