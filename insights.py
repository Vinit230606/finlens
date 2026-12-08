"""Analyst summary and red flags, both checked after generation.

* Summary: every number in every sentence is checked against the source text,
  the verified figures and the computed ratios. Sentences with unbacked numbers are flagged.
* Red flags: every flag must quote the report. Flags whose quote can't be found
  on the cited page are removed and counted (they're likely hallucinated).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .analysis import Ratio
from .documents import Document
from .extraction import Metric
from .numbers import human
from .retrieval import Retriever
from .verification import NumberCheck, build_pool, check_text, verify_quote


# --------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------
class InsightOut(BaseModel):
    text: str = Field(description="one sentence")
    pages: list[int] = Field(default_factory=list, description="page numbers supporting it")


class SummaryOut(BaseModel):
    headline: str = Field(description="one-sentence overall takeaway")
    highlights: list[InsightOut] = Field(description="3-5 positive or neutral developments")
    concerns: list[InsightOut] = Field(description="2-4 weaknesses or risks")


SUMMARY_SYSTEM = """You are a sell-side equity analyst writing a crisp briefing on an annual report.
Rules:
- Use ONLY the verified figures, the computed ratios and the report excerpts provided.
- Quote numbers exactly as they appear there. Do NOT calculate new numbers yourself
  (no new percentages, sums or differences) - if a number isn't provided, describe the trend in words.
- Cite the page numbers that support each sentence.
- Neutral, factual tone. No investment advice, no price targets, no buy/sell language.
"""

SUMMARY_QUERIES = [
    "management discussion and analysis results of operations revenue increased decreased compared",
    "key drivers of performance segment results margin",
    "outlook guidance strategy priorities for the coming year",
    "liquidity and capital resources cash dividends share repurchases debt",
]


@dataclass
class Insight:
    text: str
    pages: list[int]
    checks: list[NumberCheck] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        return all(c.verified for c in self.checks)


@dataclass
class Summary:
    headline: Insight
    highlights: list[Insight]
    concerns: list[Insight]


def figures_table(metrics: list[Metric], ratios: list[Ratio], currency: str) -> str:
    lines = ["VERIFIED FIGURES (normalised):"]
    for m in metrics:
        if m.trusted and m.current is not None:
            prior = f"; prior year {human(m.prior, currency, m.per_share)}" if m.prior_status == "verified" else ""
            lines.append(f"- {m.label}: {human(m.current, currency, m.per_share)} "
                         f"(as printed: {m.current_raw}, page {m.page}){prior}")
    lines.append("COMPUTED RATIOS:")
    for r in ratios:
        if r.value is not None:
            lines.append(f"- {r.label}: {r.display(currency)}")
    return "\n".join(lines)


def evidence_pool_for(texts: list[str], metrics: list[Metric], ratios: list[Ratio]):
    figures = [m.current for m in metrics if m.trusted and m.current is not None]
    figures += [m.prior for m in metrics if m.prior_status == "verified" and m.prior is not None]
    ratio_vals = [(r.value, r.unit) for r in ratios if r.value is not None]
    return build_pool(texts, figures, ratio_vals)


def summarize(doc: Document, retriever: Retriever, llm, metrics: list[Metric], ratios: list[Ratio],
              currency: str) -> Summary:
    chunks = []
    seen = set()
    for q in SUMMARY_QUERIES:
        for c, _ in retriever.search(q, 3):
            if c.id not in seen:
                seen.add(c.id)
                chunks.append(c)
    excerpts = "\n\n".join(f"[page {c.page}] {c.text}" for c in chunks[:10])
    table = figures_table(metrics, ratios, currency)
    prompt = f"Company report: {doc.title}\n\n{table}\n\nREPORT EXCERPTS:\n{excerpts}"
    out: SummaryOut = llm.json(prompt, SummaryOut, system=SUMMARY_SYSTEM, temperature=0.2)

    pool = evidence_pool_for([c.text for c in chunks] + [table], metrics, ratios)

    def mk(i: InsightOut) -> Insight:
        return Insight(i.text, i.pages, check_text(i.text, pool))

    return Summary(headline=Insight(out.headline, [], check_text(out.headline, pool)),
                   highlights=[mk(i) for i in out.highlights],
                   concerns=[mk(i) for i in out.concerns])


# --------------------------------------------------------------------------
# Red flags
# --------------------------------------------------------------------------
FLAG_QUERIES = {
    "going_concern": "substantial doubt about ability to continue as a going concern",
    "audit": "auditor report qualified opinion emphasis of matter critical audit matters",
    "internal_controls": "material weakness in internal control over financial reporting",
    "litigation": "legal proceedings litigation contingent liabilities claims against the company",
    "debt": "debt covenants default borrowings refinancing risk liquidity",
    "related_party": "related party transactions with directors promoters key management",
    "impairment": "impairment of goodwill write-down restructuring charges",
    "concentration": "customer concentration significant portion of revenue single customer supplier",
    "pledge_governance": "pledged shares promoter holding auditor resignation change in auditors",
}

Category = Literal["going_concern", "audit", "internal_controls", "litigation", "debt", "related_party",
                   "impairment", "concentration", "pledge_governance", "other"]


class FlagOut(BaseModel):
    category: Category
    severity: Literal["low", "medium", "high"]
    title: str = Field(description="short title, max 8 words")
    explanation: str = Field(description="1-2 sentences on why it matters")
    quote: str = Field(description="exact supporting text copied verbatim from the excerpt (max 40 words)")
    page: int


class FlagsOut(BaseModel):
    flags: list[FlagOut]


FLAGS_SYSTEM = """You are a forensic accounting reviewer. From the report excerpts, list genuine red flags.
Rules:
- Only flag issues the excerpts actually state. Generic boilerplate risk language ("we face competition")
  is LOW severity at most; skip it unless it is specific.
- A clean audit opinion or a statement that controls are effective is NOT a red flag.
- Every flag needs a verbatim quote and the page number from the [page n] tag of that excerpt.
- If there are no real red flags, return an empty list.
"""


@dataclass
class RedFlag:
    category: str
    severity: str
    title: str
    explanation: str
    quote: str
    page: int
    page_label: str = ""


@dataclass
class FlagReport:
    flags: list[RedFlag]
    removed: list[dict]       # flags dropped because their quote wasn't found
    categories_checked: list[str]


def red_flags(doc: Document, retriever: Retriever, llm) -> FlagReport:
    chunks, seen = [], set()
    for q in FLAG_QUERIES.values():
        for c, _ in retriever.search(q, 2):
            if c.id not in seen:
                seen.add(c.id)
                chunks.append(c)
    excerpts = "\n\n".join(f"[page {c.page}] {c.text}" for c in chunks[:16])
    out: FlagsOut = llm.json(f"Report: {doc.title}\n\nEXCERPTS:\n{excerpts}", FlagsOut,
                             system=FLAGS_SYSTEM, temperature=0.1)
    kept, removed = [], []
    order = {"high": 0, "medium": 1, "low": 2}
    for f in out.flags:
        page = doc.page(f.page)
        ok = page is not None and verify_quote(f.quote, page.text)
        if not ok:  # maybe the model cited the wrong page; accept if quote is on another retrieved page
            for c in chunks:
                p = doc.page(c.page)
                if p and verify_quote(f.quote, p.text):
                    f.page, ok = c.page, True
                    break
        if ok:
            kept.append(RedFlag(f.category, f.severity, f.title, f.explanation, f.quote, f.page,
                                doc.page_label(f.page)))
        else:
            removed.append({"title": f.title, "page": f.page, "reason": "quote not found in the report"})
    kept.sort(key=lambda x: order.get(x.severity, 3))
    return FlagReport(kept, removed, list(FLAG_QUERIES))


def to_dict(obj) -> dict:
    return asdict(obj)
