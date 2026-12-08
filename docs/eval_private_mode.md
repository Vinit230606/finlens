# Private mode (local Ollama) on this PC, 9 Dec

**Setup:** Ollama 0.40.21; models `qwen2.5:3b` (1.9 GB) and `nomic-embed-text` (0.27 GB), stored on H:
(`OLLAMA_MODELS=H:\ollama\models`, because C: had 4 GB free). Hardware: NVIDIA RTX 3050 Laptop GPU with 4 GB VRAM
(compute 8.6, driver 610.60), 7.7 GB RAM, Intel i5-12500H. With `OLLAMA_NUM_CTX=12288` the 3B model loads as
2.78 GB, 2.37 GB of it in VRAM. A 7B model (4.7 GB) would not fit in VRAM.

**Speed:** first structured-JSON call 25 s (model load), then about 2.6 s per short call. Embedding a 1,213-chunk
annual report locally works (no quota), but it takes several minutes.

**App check (headless, real Ollama):** in 🔒 Private mode the sidebar shows "qwen2.5:3b running locally", a sample
opens, and the assistant's chat input is available. No Gemini client is created.

## Finance assistant: `python -m eval.assistant_eval --mode private`

| Metric | ☁️ Cloud (gemini-3.5-flash-lite) | 🔒 Private (qwen2.5:3b) |
|---|---|---|
| Tool selection | 86.7% | **100%** |
| Numeric answer accuracy (13 questions) | 100% | **61.5%** |
| Answers with unbacked numbers (shown red) | 13.3% | 6.7% |
| Average seconds per answer | 24.3 | **12.7** |

The 3B model always picks the right calculator, but 5 of its 13 numeric answers are wrong:
- **Wrong inputs to the calculator.** It called each tool twice. The EMI answer "₹2,075.84" (right: ₹20,758) and
  the lump-sum answer "₹25,937.42" (right: ₹2,59,374) are exactly what the calculators return for ₹1 lakh and
  ₹10,000. The model misread "10 lakh" and "1 lakh" when filling in the arguments. Because the numbers really did
  come from a tool, the checker shows them green.
- **No answer:** "Sorry, I couldn't put together an answer" for the required-SIP and IRR questions.
- **Wrong NPV:** "197.4" instead of −21.04.

So the number check proves an answer's numbers came from a calculator, not that the calculator got the right
inputs. The tool-call trace in the app shows the arguments, which is where these mistakes are visible. A larger
local model (qwen2.5:7b on a GPU with 8 GB+) should do better.

## Extraction: `python -m eval.run_eval_india --mode private --symbols TCS`

| | Cloud (11 companies) | Private, TCS only |
|---|---|---|
| Figures correct (±0.5%) | 91.9% | **55.6%** (5 of 9) |
| Precision of "verified" | 98.9% | **71.4%** (5 of 7) |
| Retrieval | keyword-only | hybrid (local embeddings) |

TCS misses on the 3B model:
- **cash:** it copied ₹8,342 Cr, last year's figure (the right one is ₹6,417 Cr). The value is on the page, so it was
  marked relocated/trusted.
- **capex:** it copied ₹12,845 Cr from another cash-flow line (the right one is ₹3,670 Cr). This value is also on the
  page, so it was marked verified.
- **diluted EPS** and **total liabilities:** not found.

This shows the verifier's known limit: it proves a number is *printed on the page*, not that it is the *right row or
column*. A strong model rarely picks the wrong row; a 3B model often does. **Private mode on this hardware is a
privacy option, not an accuracy option.** For real analysis, use cloud mode or a bigger local model.
