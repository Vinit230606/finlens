---
inclusion: always
---

# Accuracy & safety rules (non-negotiable)

1. **The LLM never does arithmetic.** It copies figures exactly as printed. Unit conversion, growth, margins, ratios,
   sums and differences are computed in Python. Prompts must keep saying this.
2. **Nothing unverified feeds a calculation.** Ratios use only figures with status `verified` or `relocated`
   (prior-year values must be `verified`). Skipped ratios show the reason.
3. **Every generated number is checked** (`check_text`) before display; unbacked numbers render red. Never hide
   or soften red numbers, and never widen tolerances just to make the UI look greener.
4. **Every red flag needs a verbatim quote** that `verify_quote` finds in the report; otherwise it's removed and counted.
5. **Evaluation integrity:** never edit ground truth, loosen the ±0.5% tolerance, or drop companies/metrics to raise
   scores. Improve prompts/retrieval instead and report before/after.
6. **No investment advice.** No buy/sell/hold language, price targets or recommendations, in prompts or UI.
   The disclaimer stays visible.
7. **Public demo protection stays on:** per-session and per-day call caps; uploads limited by `MAX_PAGES` and size.
8. **Secrets:** only via env/.env/st.secrets; never logged, printed, or committed. `SEC_USER_AGENT` must be the
   developer's real name + email (SEC policy).
9. **Privacy:** uploaded reports are processed for analysis only; don't add analytics or send content anywhere but Gemini.
