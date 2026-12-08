"""Calculators, knowledge base, assistant loop and the Ollama backend (offline)."""
from __future__ import annotations

from pathlib import Path

import pytest

from finlens import knowledge
from finlens.assistant import AssistantContext, FinanceAssistant, Step
from finlens.finance_tools import (cagr, emi, irr, npv, required_monthly_sip, retirement_corpus, run_calculator,
                                   sip_future_value)
from finlens.llm import LLMError, OllamaLLM, make_llm

ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------
# calculators (reference values from standard EMI/SIP calculators)
# --------------------------------------------------------------------------
def test_emi_matches_reference():
    r = emi(5_000_000, 8.5, 20)
    assert r["monthly_emi"] == pytest.approx(43391.16, abs=0.01)
    assert r["total_interest"] == pytest.approx(r["monthly_emi"] * 240 - 5_000_000, abs=0.5)
    assert emi(120_000, 0, 1)["monthly_emi"] == 10_000


def test_sip_and_inverse():
    fv = sip_future_value(10_000, 12, 10)["future_value"]
    assert fv == pytest.approx(2_323_391, abs=1)
    assert required_monthly_sip(fv, 12, 10)["monthly_sip_needed"] == pytest.approx(10_000, abs=0.01)
    assert sip_future_value(10_000, 12, 10, annual_step_up_pct=10)["future_value"] > fv


def test_growth_and_dcf_maths():
    assert cagr(100, 200, 5)["cagr_pct"] == pytest.approx(14.87, abs=0.01)
    flows = [-1000, 300, 400, 500]
    rate = irr(flows)["irr_pct"]
    assert npv(rate, flows)["npv"] == pytest.approx(0, abs=1)
    assert retirement_corpus(50_000, 25, 25, 6, 8)["corpus_needed"] > 0


def test_run_calculator_parses_and_validates():
    assert run_calculator("irr", {"cashflows": "-1000, 300, 400, 500"})["irr_pct"] == pytest.approx(8.9, abs=0.05)
    assert run_calculator("emi", {"principal": "50,00,000", "annual_rate_pct": "8.5%", "years": 20})["months"] == 240
    with pytest.raises(ValueError, match="Missing"):
        run_calculator("emi", {"principal": 100})
    with pytest.raises(ValueError, match="Unknown"):
        run_calculator("rm_rf", {})


# --------------------------------------------------------------------------
# knowledge base
# --------------------------------------------------------------------------
@pytest.mark.parametrize("q,term", [("what is ROCE", "ROCE"), ("CIBIL", "Credit score"),
                                    ("promoter pledging", "Promoter pledge"), ("EV/EBITDA", "EV/EBITDA")])
def test_kb_lookup(q, term):
    assert knowledge.lookup(q)[0]["term"] == term


def test_kb_has_no_volatile_tax_rates():
    text = " ".join(e["definition"] for e in knowledge.load_kb()).lower()
    assert "check current" in text or "check the current" in text


# --------------------------------------------------------------------------
# assistant loop
# --------------------------------------------------------------------------
class ScriptLLM:
    def __init__(self, steps):
        self.steps = list(steps)
        self.prompts = []
        self.calls = 0

    def json(self, prompt, schema, system=None, temperature=0.2):
        assert schema is Step
        self.prompts.append(prompt)
        self.calls += 1
        return self.steps.pop(0)


def test_assistant_uses_calculator_and_checks_numbers():
    llm = ScriptLLM([
        Step(thought="need EMI", action="use_tool", tool="emi",
             args_json='{"principal": 5000000, "annual_rate_pct": 8.5, "years": 20}'),
        Step(thought="answer", action="answer",
             answer="Your EMI would be about ₹43,391 a month for 20 years at 8.5%, and total interest about "
                    "₹54.1 lakh, which is 52% of what you pay. Prepaying could save you 18%."),
    ])
    res = FinanceAssistant(llm).ask("EMI on a 50 lakh home loan at 8.5% for 20 years?")
    assert [c.tool for c in res.calls] == ["emi"] and res.calls[0].ok
    checks = {c.raw: c.verified for c in res.checks}
    assert checks["₹43,391"] and checks["₹54.1 lakh"] and checks["52%"] and checks["8.5%"]
    assert res.unbacked == ["18%"]                       # the model's own guess is flagged
    assert "TOOL RESULTS SO FAR" in llm.prompts[1]


def test_assistant_recovers_from_tool_error_and_uses_kb():
    llm = ScriptLLM([
        Step(thought="x", action="use_tool", tool="emi", args_json='{"principal": 100}'),
        Step(thought="define", action="use_tool", tool="lookup_concept", args_json='{"query": "EMI"}'),
        Step(thought="ask", action="answer", answer="What interest rate and tenure is the loan for?"),
    ])
    res = FinanceAssistant(llm).ask("what's my EMI on 100?")
    assert not res.calls[0].ok and "Missing" in res.calls[0].error
    assert res.calls[1].ok and res.calls[1].result[0]["term"] == "EMI"
    assert "ERROR: Missing" in llm.prompts[1]


def test_assistant_has_no_spending_tools():
    # Scope cut (8 Dec): the bank-statement feature was removed, so spending tools must not be offered or run.
    a = FinanceAssistant(ScriptLLM([Step(thought="s", action="use_tool", tool="spending_summary"),
                                    Step(thought="a", action="answer", answer="I can't see your spending.")]))
    out = a.ask("how much did I spend?")
    assert not out.calls[0].ok and "isn't available" in out.calls[0].error
    assert "spending" not in a.tool_catalog()
    assert not hasattr(AssistantContext(), "money")


def test_assistant_step_limit():
    loop = [Step(thought="again", action="use_tool", tool="lookup_concept", args_json='{"query": "SIP"}')] * 4
    res = FinanceAssistant(ScriptLLM(loop + [Step(thought="done", action="answer", answer="A SIP is…")])).ask("SIP?")
    assert len(res.calls) == 4 and res.answer.startswith("A SIP")


# --------------------------------------------------------------------------
# Ollama backend (HTTP mocked: no server needed)
# --------------------------------------------------------------------------
class FakeResp:
    def __init__(self, payload, status=200):
        self.payload, self.status_code, self.text = payload, status, str(payload)

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_ollama_json_and_embed(monkeypatch):
    import requests

    sent = []

    def fake_post(url, json=None, timeout=None):
        sent.append((url, json))
        if url.endswith("/api/chat"):
            return FakeResp({"message": {"content": '{"thought": "t", "action": "answer", "answer": "hi"}'}})
        return FakeResp({"embeddings": [[3.0, 4.0] for _ in json["input"]]})

    monkeypatch.setattr(requests, "post", fake_post)
    llm = OllamaLLM(host="http://localhost:11434", model="qwen2.5:7b", embed_model="nomic-embed-text")
    step = llm.json("q", Step, system="s")
    assert step.answer == "hi" and llm.private
    url, payload = sent[0]
    assert url.startswith("http://localhost") and payload["format"]["title"] == "Step" and payload["stream"] is False
    vec = llm.embed(["a", "b"], "RETRIEVAL_QUERY")
    assert vec.shape == (2, 2) and abs(vec[0][0] - 0.6) < 1e-6
    assert sent[1][1]["input"][0].startswith("search_query: ")


def test_ollama_status_and_errors(monkeypatch):
    import requests

    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("down")))
    ok, msg = OllamaLLM.status()
    assert not ok and "ollama pull" in msg
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResp({"models": [{"name": "qwen2.5:7b"}]}))
    assert OllamaLLM.status(model="qwen2.5:7b")[0]
    assert not OllamaLLM.status(model="llama3.1:8b")[0]
    monkeypatch.setattr(requests, "post", lambda *a, **k: FakeResp({"error": "boom"}, 500))
    with pytest.raises(LLMError):
        OllamaLLM().json("q", Step)
    assert isinstance(make_llm("private"), OllamaLLM)
