"""FinLens Assistant: an interactive finance copilot.

A small agent loop that works with any backend (Gemini or a local Ollama model) because it
only needs structured JSON output: at each step the model either picks a tool (with JSON
arguments) or answers. Tools: finance calculators, a curated knowledge base and the loaded
annual report. Every number in the final answer is checked
against the question, the tool results and the sources.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from . import knowledge
from .finance_tools import CALCULATORS, catalog, run_calculator
from .numbers import human
from .verification import NumberCheck, build_pool, check_text

MAX_STEPS = 5


class Step(BaseModel):
    thought: str = Field(description="one short sentence: what you will do next and why")
    action: Literal["use_tool", "answer"]
    tool: Optional[str] = None
    args_json: Optional[str] = Field(None, description='tool arguments as a JSON object string, e.g. {"years": 10}')
    answer: Optional[str] = Field(None, description="final answer for the user (when action is 'answer')")


SYSTEM = """You are FinLens Assistant, a finance expert who helps both professional analysts and individuals.
Default to India and rupees (₹, lakh, crore) unless the user indicates otherwise.

How to work:
- For ANY arithmetic (EMI, SIP, returns, growth, ratios, totals) call a calculator or data tool. Never do math
  yourself and never invent numbers: quote numbers exactly from tool results or from the user's message.
- To explain a concept, call lookup_concept first, then explain simply with a short example.
- Questions about the loaded annual report: use report_figures and search_report; cite pages like [p. 12].
- If essential inputs are missing (e.g. loan amount, rate or tenure), ask one short clarifying question.
- Do not recommend buying or selling specific securities. You may explain options, trade-offs and general principles;
  for personalised investment advice, briefly suggest a SEBI-registered adviser.
- Be concise: 3-8 sentences or a few bullets. State the assumptions behind any calculation.
- Never repeat account numbers, UPI IDs or other identifiers.

Reply with ONE step as JSON: either {"action": "use_tool", "tool": ..., "args_json": ...} or
{"action": "answer", "answer": ...}. Use at most 4 tools before answering.
"""


@dataclass
class ToolCall:
    tool: str
    args: dict
    ok: bool
    result: Any = None
    error: str = ""


@dataclass
class AssistantResult:
    question: str
    answer: str
    calls: list[ToolCall] = field(default_factory=list)
    checks: list[NumberCheck] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    @property
    def unbacked(self) -> list[str]:
        return [c.raw for c in self.checks if not c.verified]


@dataclass
class AssistantContext:
    """Whatever the user has loaded in this session."""
    doc: Any = None
    retriever: Any = None
    analysis: dict | None = None


class FinanceAssistant:
    def __init__(self, llm, ctx: AssistantContext | None = None):
        self.llm = llm
        self.ctx = ctx or AssistantContext()

    # ------------------------------------------------------------------
    def tool_catalog(self) -> str:
        lines = ["Knowledge:", "- lookup_concept(query: string): definitions, formulas and India notes for finance terms",
                 "Calculators:", catalog()]
        if self.ctx.analysis is not None:
            lines += ["Loaded annual report: " + self.ctx.analysis.get("title", ""),
                      "- report_figures(): verified key figures and computed ratios",
                      "- search_report(query: string): relevant excerpts with page numbers"]
        return "\n".join(lines)

    def _run_tool(self, name: str, args: dict) -> tuple[Any, list[str]]:
        """Return (result, source labels)."""
        if name == "lookup_concept":
            entries = knowledge.lookup(str(args.get("query", "")), 3)
            return [{k: e[k] for k in ("term", "definition", "formula") if e.get(k)} for e in entries], \
                [f"Glossary: {e['term']}" for e in entries[:1]]
        if name in CALCULATORS:
            return run_calculator(name, args), [f"Calculator: {name}"]
        if name == "report_figures" and self.ctx.analysis is not None:
            a = self.ctx.analysis
            cur = a.get("currency", "")
            figs = [{"figure": m["label"], "value": m["current"], "display": human(m["current"], cur, m["per_share"]),
                     "prior_value": m["prior"] if m.get("prior_status") == "verified" else None, "page": m["page"]}
                    for m in a["metrics"] if m.get("trusted")]
            ratios = [{"ratio": r["label"],
                       "display": (f"{r['value'] * 100:.1f}%" if r["unit"] == "%" else
                                   f"{r['value']:.2f}x" if r["unit"] == "x" else human(r["value"], cur))}
                      for r in a["ratios"] if r.get("value") is not None]
            return {"report": a["title"], "currency": cur, "figures": figs, "ratios": ratios}, \
                [f"Report: {a['title']} (verified figures)"]
        if name == "search_report" and self.ctx.retriever is not None:
            hits = self.ctx.retriever.search(str(args.get("query", "")), 4)
            return [{"page": c.page, "text": c.text[:1200]} for c, _ in hits], \
                [f"Report p. {p}" for p in sorted({c.page for c, _ in hits})]
        raise ValueError(f"Tool '{name}' isn't available right now.")

    # ------------------------------------------------------------------
    def ask(self, question: str, history: list[tuple[str, str]] | None = None) -> AssistantResult:
        calls: list[ToolCall] = []
        sources: list[str] = []
        convo = "\n".join(f"User: {q}\nAssistant: {a}" for q, a in (history or [])[-4:])
        answer = ""
        for step_no in range(MAX_STEPS + 1):
            scratch = "\n".join(
                f"[{i + 1}] {c.tool}({json.dumps(c.args)}) -> "
                + (json.dumps(c.result, default=str)[:2500] if c.ok else f"ERROR: {c.error}")
                for i, c in enumerate(calls))
            force = step_no >= MAX_STEPS - 1
            prompt = (f"TOOLS AVAILABLE:\n{self.tool_catalog()}\n\n"
                      + (f"CONVERSATION SO FAR:\n{convo}\n\n" if convo else "")
                      + f"USER QUESTION: {question}\n\n"
                      + (f"TOOL RESULTS SO FAR:\n{scratch}\n\n" if scratch else "")
                      + ("You must answer now using the results above." if force else "Next step:"))
            step: Step = self.llm.json(prompt, Step, system=SYSTEM, temperature=0.2)
            if step.action == "answer" or force or not step.tool:
                answer = (step.answer or "").strip() or "Sorry, I couldn't put together an answer to that."
                break
            try:
                args = json.loads(step.args_json) if step.args_json else {}
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
                result, src = self._run_tool(step.tool, args)
                calls.append(ToolCall(step.tool, args, True, result))
                sources += [s for s in src if s not in sources]
            except Exception as e:  # the model sees the error and can recover
                calls.append(ToolCall(step.tool, {} if not step.args_json else {"raw": step.args_json}, False,
                                      error=str(e)))

        # Every number in the answer must come from the question, history, tool results or sources.
        texts = [question] + [q for q, _ in (history or [])]
        numbers: list[float] = []
        for c in calls:
            if c.ok:
                texts.append(json.dumps(c.result, default=str))
                _collect_numbers(c.result, numbers)
            texts.append(json.dumps(c.args, default=str))
        pool = build_pool(texts, figures=numbers, multipliers=(1.0,))
        pool.percents += [(n, "tool result") for n in numbers]
        return AssistantResult(question, answer, calls, check_text(answer, pool), sources)


def _collect_numbers(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers(v, out)
