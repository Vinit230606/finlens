# Building FinLens with Kiro: start here

The code is already written and tested (26 offline tests). Kiro's job today: **run it on real reports, fix what
breaks, evaluate, deploy, and polish.** Everything Kiro needs is in `.kiro/`:

```
.kiro/steering/   product.md · tech.md · structure.md · accuracy-rules.md · testing.md   (auto-loaded)
.kiro/specs/finlens/   requirements.md (14 reqs, EARS) · design.md · tasks.md (8 tasks, 5 phases)
```

## Step 0: Open the project
1. Unzip, then in Kiro use **File → Open Folder** → `finlens`.
2. Check that the Kiro panel shows 5 steering files and the `finlens` spec.
3. Create `.env` from `.env.example` and paste your `GEMINI_API_KEY` and `SEC_USER_AGENT`
   (format: `Your Name your@email.com`). Don't paste keys into chat.

## Step 1: First message to Kiro (paste this)
> Read all steering files and the spec in `.kiro/specs/finlens/`. The baseline is already implemented and
> tested; don't rewrite working modules. Summarise the architecture in 5 bullets, then start **task 1.1**.
> I'm on Windows with PowerShell. After each task run `python -m pytest -q`, show the result, and wait for my OK.

## Step 2: Work through tasks.md
Click **Start task** next to each item (or say "Do task 2.1"). You'll need to be at the PC for: entering keys,
downloading an Indian annual report PDF (task 3.1), checking numbers against the real report, and deploying (task 6.2).

Useful prompts:
- *"Task 1.2 result: Total liabilities was 'unverified' for AAPL; the 10-K shows it on the balance sheet page. Debug
  and fix with a regression test."*
- *"Here's the eval output: [paste]. Do task 5.2."*
- *"Short on time: skip task 7."*

## Step 3: Reject these if Kiro suggests them
- Loosening the ±0.5% tolerance, editing ground truth or dropping companies to raise scores (`accuracy-rules.md`).
- Letting the LLM calculate ratios or growth rates.
- Adding LangChain, a vector database, PyTorch or any paid API (`tech.md`).
- Hiding red (unverified) numbers in the UI.

## Today's timeline
| Time | Phase |
|---|---|
| 6:00 – 6:30 | Phase 1: run locally, first real 10-K |
| 6:30 – 7:45 | Phase 2: real-world fixes (US + Indian report) |
| 7:45 – 8:15 | Break |
| 8:15 – 9:15 | Phase 3: evaluation |
| 9:15 – 10:00 | Phase 4: samples and deploy |
| 10:00 – 10:45 | Phase 5: README, final checks, demo video |
