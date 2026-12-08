"""Question answering over the report, with citation and number checks."""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from .documents import Document
from .retrieval import Retriever
from .verification import NumberCheck, build_pool, check_text

QA_SYSTEM = """You answer questions about a company's annual report using ONLY the excerpts provided.
Rules:
- Cite pages inline like [p. 12] using the [page n] tags of the excerpts you used.
- Copy numbers exactly as they appear in the excerpts or the verified figures. Don't compute new numbers;
  if a calculation is needed, say which figures would be used instead of doing it.
- If the excerpts don't contain the answer, say so plainly and set answerable=false.
- 2-5 sentences. Factual and neutral. Never give investment advice or buy/sell recommendations.
"""


class AnswerOut(BaseModel):
    answer: str
    cited_pages: list[int] = Field(default_factory=list)
    answerable: bool = True


@dataclass
class QAResult:
    question: str
    answer: str
    cited_pages: list[int]
    retrieved_pages: list[int]
    answerable: bool
    checks: list[NumberCheck] = field(default_factory=list)
    bad_citations: list[int] = field(default_factory=list)

    @property
    def numbers_verified(self) -> int:
        return sum(c.verified for c in self.checks)


def answer_question(question: str, doc: Document, retriever: Retriever, llm,
                    figures: list[float] | None = None, ratios: list[tuple[float, str]] | None = None,
                    figures_text: str = "", k: int = 6) -> QAResult:
    hits = retriever.search(question, k)
    excerpts = "\n\n".join(f"[page {c.page}] {c.text}" for c, _ in hits)
    prompt = (f"Report: {doc.title}\n\n{figures_text}\n\nEXCERPTS:\n{excerpts}\n\nQUESTION: {question}")
    out: AnswerOut = llm.json(prompt, AnswerOut, system=QA_SYSTEM, temperature=0.1)

    retrieved = sorted({c.page for c, _ in hits})
    pool = build_pool([c.text for c, _ in hits] + [figures_text], figures, ratios)
    checks = check_text(out.answer, pool)
    bad = [p for p in out.cited_pages if p not in retrieved]
    return QAResult(question, out.answer, out.cited_pages, retrieved, out.answerable, checks, bad)
