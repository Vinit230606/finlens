"""FinLens: Streamlit web app.

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import html
import json
import re

import pandas as pd
import streamlit as st

from finlens import config, edgar
from finlens.documents import Document, load_pdf
from finlens import money
from finlens.assistant import AssistantContext, FinanceAssistant
from finlens.llm import Budget, BudgetExceeded, GeminiLLM, LLMError, OllamaLLM
from finlens.numbers import human
from finlens.pipeline import analyze, build_retriever, list_bundles, load_bundle, save_bundle
from finlens.qa import answer_question
from finlens.excel_model import build_workbook
from finlens.retrieval import Retriever
from finlens.statements import statement_stats, transcribe_all
from finlens.verification import NumberCheck, highlight_html

st.set_page_config(page_title="FinLens · verified annual report analyst", page_icon="📊", layout="wide")

st.markdown("""
<style>
.num-ok  { background: rgba(29,158,117,.15); border-bottom: 2px solid #1D9E75; padding: 0 2px; border-radius: 3px; }
.num-bad { background: rgba(226,75,74,.15);  border-bottom: 2px solid #E24B4A; padding: 0 2px; border-radius: 3px; }
.badge { display:inline-block; padding:1px 8px; border-radius:10px; font-size:.78rem; font-weight:500; }
.b-ok { background:rgba(29,158,117,.15); color:#0F6E56; } .b-warn { background:rgba(239,159,39,.18); color:#854F0B; }
.b-bad { background:rgba(226,75,74,.15); color:#A32D2D; } .b-grey { background:rgba(136,135,128,.18); color:#5F5E5A; }
.flag { border-left: 4px solid #888; padding: .4rem .9rem; margin-bottom: .8rem; }
.flag.high { border-color:#E24B4A; } .flag.medium { border-color:#EF9F27; } .flag.low { border-color:#888780; }
mark { background: rgba(239,159,39,.35); }
</style>""", unsafe_allow_html=True)

STATUS_BADGE = {
    "verified": ('<span class="badge b-ok">✓ verified on page</span>', "✅"),
    "relocated": ('<span class="badge b-warn">↪ found on another page</span>', "↪️"),
    "unverified": ('<span class="badge b-bad">✗ not found in report</span>', "❌"),
    "missing": ('<span class="badge b-grey">not reported</span>', "—"),
}
DISCLAIMER = ("FinLens is a research and education tool. Figures are extracted automatically and may be wrong. "
              "Nothing here is investment advice.")


# ==========================================================================
# Session helpers
# ==========================================================================
@st.cache_data(ttl=20, show_spinner=False)
def private_status() -> tuple[bool, str]:
    return OllamaLLM.status()


def current_mode() -> str:
    return st.session_state.get("mode", "private" if config.DEFAULT_MODE == "private" else "cloud")


def get_llm():
    """The AI for the current mode: local Ollama model (private) or Gemini (cloud). None if unavailable."""
    if current_mode() == "private":
        ok, _ = private_status()
        if not ok:
            return None
        if "llm_private" not in st.session_state:
            st.session_state.llm_private = OllamaLLM(budget=Budget(10_000))
        return st.session_state.llm_private
    if not config.GEMINI_API_KEY:
        return None
    if "llm_cloud" not in st.session_state:
        try:
            st.session_state.llm_cloud = GeminiLLM(budget=Budget(config.MAX_CALLS_PER_SESSION))
        except LLMError:
            return None
    return st.session_state.llm_cloud


def set_report(doc: Document, analysis: dict, retriever: Retriever | None = None, vectors=None) -> None:
    st.session_state.doc = doc
    st.session_state.analysis = analysis
    st.session_state.retriever = retriever
    st.session_state.vectors = vectors
    st.session_state.qa = []


def get_retriever() -> Retriever:
    """Embeddings from one backend can't be queried with another's, so fall back to keywords if they differ."""
    r = st.session_state.get("retriever")
    if r is None or st.session_state.get("retriever_mode") != current_mode():
        llm = get_llm()
        vectors = st.session_state.get("vectors")
        made_by = (st.session_state.get("analysis") or {}).get("run", {}).get("embed_backend", "cloud")
        if vectors is not None and made_by != current_mode():
            vectors = None
        r = Retriever(st.session_state.doc.chunks, embedder=llm.embed if (llm and vectors is not None) else None,
                      vectors=vectors)
        st.session_state.retriever, st.session_state.retriever_mode = r, current_mode()
    return r


def run_analysis(doc: Document, persist_to=config.CACHE_DIR) -> None:
    cached = load_bundle(persist_to, doc.doc_id)
    if cached:
        set_report(*cached[:2], vectors=cached[2])
        st.toast("Loaded a cached analysis of this report (no AI calls used).")
        return
    llm = get_llm()
    if llm is None:
        st.error("No AI is available in this mode (no Gemini key, or the local model isn't running). "
                 "Try a sample report.")
        return
    try:
        with st.status("Analysing the report…", expanded=True) as status:
            retriever = build_retriever(doc, llm, max_embed_chunks=config.EMBED_REQUESTS_PER_MIN)
            result = analyze(doc, llm, retriever=retriever, progress=status.write)
            status.update(label=f"Done in {result['run']['seconds']} s · {result['run']['llm_calls']} AI calls",
                          state="complete", expanded=False)
        save_bundle(persist_to, doc, result, retriever)
        set_report(doc, result, retriever, retriever.vectors)
        st.session_state.retriever_mode = current_mode()
    except BudgetExceeded as e:
        st.warning(str(e))
    except LLMError as e:
        st.error(f"The AI service failed: {e}")


# ==========================================================================
# Small renderers
# ==========================================================================
def checks_from(d: list[dict]) -> list[NumberCheck]:
    return [NumberCheck(**c) for c in d]


def render_insight(item: dict, prefix: str = "") -> None:
    checks = checks_from(item.get("checks", []))
    ok = all(c.verified for c in checks)
    icon = "✅" if ok else "⚠️"
    pages = ", ".join(f"p. {p}" for p in item.get("pages", []))
    tail = f' <span style="opacity:.6">({pages})</span>' if pages else ""
    st.markdown(f"{prefix}{icon} {highlight_html(item['text'], checks)}{tail}", unsafe_allow_html=True)


def metric_map(a: dict) -> dict[str, dict]:
    return {m["key"]: m for m in a["metrics"]}


def ratio_map(a: dict) -> dict[str, dict]:
    return {r["key"]: r for r in a["ratios"]}


def fmt_ratio(r: dict, currency: str) -> str:
    v = r.get("value")
    if v is None:
        return "—"
    if r["unit"] == "%":
        return f"{v * 100:.1f}%"
    if r["unit"] == "x":
        return f"{v:.2f}x"
    return human(v, currency)


def figures_text(a: dict) -> str:
    cur = a.get("currency", "")
    lines = ["VERIFIED FIGURES:"]
    for m in a["metrics"]:
        if m["trusted"] and m["current"] is not None:
            lines.append(f"- {m['label']}: {human(m['current'], cur, m['per_share'])} (page {m['page']})")
    lines.append("COMPUTED RATIOS:")
    for r in a["ratios"]:
        if r["value"] is not None:
            lines.append(f"- {r['label']}: {fmt_ratio(r, cur)}")
    return "\n".join(lines)


def highlight_on_page(text: str, raw: str | None) -> str:
    safe = html.escape(text)
    if raw:
        token = html.escape(raw.strip("()"))
        safe = re.sub(re.escape(token), lambda m: f"<mark>{m.group(0)}</mark>", safe)
    return safe.replace("\n", "<br>")


# ==========================================================================
# Workspace 1: Report analyst
# ==========================================================================
def report_sidebar() -> None:
    with st.sidebar:
        llm = get_llm()
        source = st.radio("Report source", ["Sample reports", "Upload a PDF", "SEC 10-K by ticker"])

        if source == "Sample reports":
            samples = list_bundles(config.SAMPLES_DIR)
            if not samples:
                st.info("No sample reports yet. Generate them with `python scripts/precompute.py` (see README).")
            else:
                choice = st.selectbox("Pick a report", samples, format_func=lambda s: s["title"])
                if st.button("Open report", type="primary", width="stretch"):
                    loaded = load_bundle(config.SAMPLES_DIR, choice["doc_id"])
                    if loaded:
                        set_report(loaded[0], loaded[1], vectors=loaded[2])
                    else:
                        st.error("This sample was made with an older version. Regenerate it.")
                st.caption("Samples are pre-analysed, so they open instantly and use no AI quota.")

        elif source == "Upload a PDF":
            up = st.file_uploader("Annual report (text-based PDF)", type=["pdf"])
            title = st.text_input("Company / report name", value=(up.name.rsplit(".", 1)[0] if up else ""))
            if st.button("Analyse", type="primary", disabled=up is None or llm is None, width="stretch"):
                try:
                    doc = load_pdf(up.getvalue(), title or up.name)
                    run_analysis(doc)
                except ValueError as e:
                    st.error(str(e))
            if llm is None:
                st.caption("Analysing a new report needs an AI: a Gemini key (cloud) or a running local model (private).")

        else:
            ticker = st.text_input("US stock ticker", placeholder="e.g. AAPL, MSFT, KO").strip().upper()
            if st.button("Fetch latest 10-K & analyse", type="primary",
                         disabled=not ticker or llm is None, width="stretch"):
                try:
                    with st.spinner(f"Downloading {ticker}'s latest 10-K from SEC EDGAR…"):
                        doc = edgar.load_10k(ticker, cache_dir=config.CACHE_DIR / "edgar")
                    run_analysis(doc)
                except edgar.EdgarError as e:
                    st.error(str(e))
                except Exception as e:  # network errors etc.
                    st.error(f"Couldn't fetch the filing: {e}")




def page_reports() -> None:
    report_sidebar()
    # ==========================================================================
    analysis: dict | None = st.session_state.get("analysis")

    if analysis is None:
        st.header("Read an annual report in minutes, and trust the numbers")
        st.markdown(
            "LLMs are good at reading financial reports, but they also **make up numbers**. FinLens extracts the key "
            "figures, writes an analyst summary, finds red flags and answers questions, then **checks every single "
            "number against the source page** before showing it to you.")
        c1, c2, c3 = st.columns(3)
        c1.markdown("**1 · Extract**  \nThe AI copies figures exactly as printed, with page and quote.")
        c2.markdown("**2 · Verify**  \nCode checks each figure is really on that page. Ratios are computed in Python, never by the AI.")
        c3.markdown("**3 · Explain**  \nSummaries, red flags and answers, with every number highlighted "
                    "<span class='num-ok'>green</span> (backed by the report) or "
                    "<span class='num-bad'>red</span> (not found).", unsafe_allow_html=True)
        st.info("👈 Pick a sample report in the sidebar, upload a PDF, or enter a US ticker.")
        return

    doc: Document = st.session_state.doc
    cur = analysis.get("currency", "")
    v = analysis["verification"]
    run = analysis.get("run", {})
    mm, rm = metric_map(analysis), ratio_map(analysis)

    st.header(analysis["title"])
    retrieval = run.get("retrieval_mode", "?")
    if run.get("retrieval_note"):
        retrieval += f" ({run['retrieval_note']})"
    st.caption(f"{len(doc.pages)} pages · source: {analysis['source']} · retrieval: {retrieval} · "
               f"model: {run.get('model') or '—'} · {run.get('llm_calls', '?')} AI calls · {run.get('seconds', '?')} s")

    trusted = v["figures_verified"] + v["figures_relocated"]
    st.markdown(
        f'<span class="badge b-ok">{trusted}/{v["figures_found"]} figures verified</span> &nbsp;'
        f'<span class="badge {"b-ok" if v["narrative_numbers_verified"] == v["narrative_numbers_checked"] else "b-warn"}">'
        f'{v["narrative_numbers_verified"]}/{v["narrative_numbers_checked"]} summary numbers backed by evidence</span> &nbsp;'
        f'<span class="badge {"b-bad" if v["figures_unverified"] else "b-ok"}">{v["figures_unverified"]} figure{"" if v["figures_unverified"] == 1 else "s"} flagged</span> &nbsp;'
        f'<span class="badge {"b-warn" if v["flags_removed"] else "b-ok"}">{v["flags_removed"]} unsupported red flag{"" if v["flags_removed"] == 1 else "s"} removed</span>',
        unsafe_allow_html=True)
    st.write("")

    tab_over, tab_fin, tab_xls, tab_flags, tab_ask, tab_ver, tab_how = st.tabs(
        ["Overview", "Financials", "Excel model", "Red flags", "Ask the report", "Verification", "How it works"])

    # --------------------------------------------------------------------------
    with tab_over:
        s = analysis["summary"]
        st.subheader("Headline")
        render_insight(s["headline"])

        def kpi(col, key, label=None, growth_key=None, ratio=False):
            if ratio:
                r = rm.get(key, {})
                col.metric(label or r.get("label", key), fmt_ratio(r, cur) if r else "—",
                           help=r.get("formula") if r else None)
                return
            m = mm.get(key)
            if not m:
                return
            delta = None
            if growth_key and rm.get(growth_key, {}).get("value") is not None:
                delta = f"{rm[growth_key]['value'] * 100:+.1f}% YoY"
            icon = STATUS_BADGE.get(m["status"], ("", ""))[1]
            col.metric(f"{label or m['label']} {icon}",
                       human(m["current"], cur, m["per_share"]) if m["trusted"] else "unverified", delta,
                       help=f"As printed: {m['current_raw']} · {doc.page_label(m['page']) if m['page'] else ''}")

        k = st.columns(4)
        kpi(k[0], "revenue", growth_key="revenue_growth")
        kpi(k[1], "net_income", growth_key="net_income_growth")
        kpi(k[2], "operating_margin", ratio=True)
        kpi(k[3], "free_cash_flow", ratio=True)

        left, right = st.columns(2)
        with left:
            st.subheader("Highlights")
            for item in s["highlights"]:
                render_insight(item)
        with right:
            st.subheader("Concerns")
            for item in s["concerns"]:
                render_insight(item)
        st.caption("Numbers in green are backed by the report, a verified figure or a ratio computed in code. "
                   "Red numbers weren't found anywhere, so treat those sentences with caution.")

    # --------------------------------------------------------------------------
    with tab_fin:
        st.subheader("Key figures")
        rows = []
        for m in analysis["metrics"]:
            rows.append({
                "Figure": m["label"],
                "Current": human(m["current"], cur, m["per_share"]) if m["current"] is not None else "—",
                "Prior": human(m["prior"], cur, m["per_share"]) if m["prior"] is not None else "—",
                "As printed": m["current_raw"] or "—",
                "Line item": m["line_item"] or "—",
                "Page": doc.page_label(m["page"]) if m["page"] else "—",
                "Check": {"verified": "✅ on page", "relocated": "↪️ other page", "unverified": "❌ not found",
                          "missing": "— not reported"}[m["status"]],
                "Quote": "✅" if m["quote_ok"] else ("❌" if m["found"] else "—"),
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

        with st.expander("Statements used"):
            for sm in analysis["statements"]:
                st.markdown(f"**{sm['group'].title()}**: {sm['basis']} · unit: {sm['unit']} · {sm['currency']} · "
                            f"{sm['current_period']} vs {sm['prior_period'] or '—'} · pages searched: "
                            f"{', '.join(map(str, sm['pages_used']))}")

        st.subheader("Ratios (computed in Python from verified figures)")
        st.dataframe(pd.DataFrame([{
            "Ratio": r["label"], "Value": fmt_ratio(r, cur), "Formula": r["formula"],
            "Status": "computed" if r["status"] == "computed" else f"skipped: {r['note']}",
        } for r in analysis["ratios"]]), hide_index=True, width="stretch")

        idc = analysis["identity"]
        {"pass": st.success, "warn": st.warning}.get(idc["status"], st.info)(f"Balance-sheet check: {idc['message']}")

        st.subheader("Inspect the source")
        found = [m for m in analysis["metrics"] if m["found"] and m["page"]]
        if found:
            pick = st.selectbox("Show the page for", found, format_func=lambda m: f"{m['label']} ({m['current_raw']})")
            page = doc.page(pick["page"])
            if page:
                st.caption(f"{page.label} · highlighted: {pick['current_raw']}")
                st.markdown(f'<div style="max-height:380px;overflow:auto;font-size:.85rem;border:1px solid '
                            f'rgba(128,128,128,.3);border-radius:8px;padding:.8rem">'
                            f'{highlight_on_page(page.text, pick["current_raw"])}</div>', unsafe_allow_html=True)

    # --------------------------------------------------------------------------
    with tab_xls:
        st.subheader("Starter financial model")
        st.markdown(
            "A ready-to-use Excel workbook built from this report, so you don't start from a blank sheet:\n"
            "- **Key Figures**: only values verified on their page are filled in (blue); anything unverified is left "
            "blank with the AI's reading shown next to it for you to check\n"
            "- **Ratios**: live Excel formulas, not pasted numbers\n"
            "- **Projections**: 5-year driver model; yellow drivers start at last year's actuals for you to adjust\n"
            "- **DCF**: simple discounted cash flow with placeholder WACC / terminal growth for you to set\n"
            "- **Income Statement, Balance Sheet, Cash Flow**: line by line, every value checked (red = not found)\n"
            "- **AI Insights**: summary and red flags with page references")
        full = analysis.get("full_statements")
        if full is None:
            llm_x = get_llm()
            if llm_x is not None:
                if st.button("Add full statements to the model (3 AI calls)"):
                    try:
                        with st.status("Transcribing the statements…", expanded=True) as status:
                            full = transcribe_all(doc, analysis, llm_x, progress=status.write)
                            status.update(label="Statements transcribed and checked", state="complete", expanded=False)
                        analysis["full_statements"] = full
                        save_bundle(config.CACHE_DIR, doc, analysis)
                    except BudgetExceeded as e:
                        st.warning(str(e))
                    except LLMError as e:
                        st.error(str(e))
            else:
                st.caption("Full line-by-line statements need an API key on the server; the download below has the key "
                           "figures, ratios, projections, DCF and insights.")
        if full:
            fs = statement_stats(full)
            st.caption(f"Statements: {fs['verified'] + fs['relocated']}/{fs['values']} values verified on the report pages"
                       f" · {fs['unverified']} marked red for checking")
        xlsx = build_workbook(analysis, full)
        safe = re.sub(r"[^A-Za-z0-9 _.-]", "", analysis["title"])[:60].strip() or "report"
        st.download_button("⬇️ Download Excel model", xlsx, file_name=f"FinLens model - {safe}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
        st.caption("Formulas calculate when the file is opened in Excel or Google Sheets.")

    # --------------------------------------------------------------------------
    with tab_flags:
        fr = analysis["flags"]
        if not fr["flags"]:
            st.success("No specific red flags found in the sections checked.")
        for f in fr["flags"]:
            st.markdown(
                f'<div class="flag {f["severity"]}"><b>{html.escape(f["title"])}</b> '
                f'<span class="badge b-{"bad" if f["severity"] == "high" else "warn" if f["severity"] == "medium" else "grey"}">'
                f'{f["severity"]}</span> <span style="opacity:.6">· {f["category"].replace("_", " ")} · '
                f'{html.escape(f["page_label"] or "p. " + str(f["page"]))}</span><br>{html.escape(f["explanation"])}'
                f'<br><i style="opacity:.8">“{html.escape(f["quote"])}”</i></div>', unsafe_allow_html=True)
        if fr["removed"]:
            with st.expander(f"🧹 {len(fr['removed'])} AI-suggested flag(s) removed: quote not found in the report"):
                for r in fr["removed"]:
                    st.markdown(f"- **{r['title']}** (claimed p. {r['page']}): {r['reason']}")
        st.caption("Areas checked: " + ", ".join(c.replace("_", " ") for c in fr["categories_checked"]) +
                   ". No flag doesn't mean no risk; it means none was stated in the sections retrieved.")

    # --------------------------------------------------------------------------
    with tab_ask:
        llm = get_llm()
        if llm is None:
            st.info("Q&A needs a Gemini API key on the server. Browse the other tabs, or run FinLens locally.")
        else:
            suggestions = ["What drove the change in revenue?", "What are the main risks management highlights?",
                           "How much cash was returned to shareholders?", "Is there any significant litigation?"]
            cols = st.columns(len(suggestions))
            clicked = None
            for c, q in zip(cols, suggestions):
                if c.button(q, width="stretch"):
                    clicked = q
            question = st.chat_input("Ask anything about this report…") or clicked
            if question:
                try:
                    with st.spinner("Reading the relevant pages…"):
                        figs = [m["current"] for m in analysis["metrics"] if m["trusted"] and m["current"] is not None]
                        rats = [(r["value"], r["unit"]) for r in analysis["ratios"] if r["value"] is not None]
                        res = answer_question(question, doc, get_retriever(), llm, figs, rats, figures_text(analysis))
                    st.session_state.qa.append(res)
                except BudgetExceeded as e:
                    st.warning(str(e))
                except LLMError as e:
                    st.error(str(e))
            for res in reversed(st.session_state.get("qa", [])):
                with st.chat_message("user"):
                    st.write(res.question)
                with st.chat_message("assistant"):
                    st.markdown(highlight_html(res.answer, res.checks), unsafe_allow_html=True)
                    ok = res.numbers_verified
                    note = f"{ok}/{len(res.checks)} numbers backed by evidence · pages read: " + \
                           ", ".join(map(str, res.retrieved_pages))
                    if res.bad_citations:
                        note += f" · ⚠️ cited page(s) {res.bad_citations} weren't among the pages it read"
                    st.caption(note)

    # --------------------------------------------------------------------------
    with tab_ver:
        st.subheader("What was checked")
        c = st.columns(4)
        c[0].metric("Figures on cited page", f"{v['figures_verified']}/{v['figures_found']}")
        c[1].metric("Found on another page", v["figures_relocated"])
        c[2].metric("Not found (flagged)", v["figures_unverified"])
        c[3].metric("Quotes matched", f"{v['quotes_ok']}/{v['figures_found']}")
        c = st.columns(4)
        c[0].metric("Summary numbers backed", f"{v['narrative_numbers_verified']}/{v['narrative_numbers_checked']}")
        c[1].metric("Ratios computed", v["ratios_computed"])
        c[2].metric("Ratios skipped (unverified input)", v["ratios_skipped"])
        c[3].metric("Red flags removed", v["flags_removed"])
        bad = [m for m in analysis["metrics"] if m["status"] == "unverified"]
        if bad:
            st.warning("Figures the AI reported that do **not** appear in the report: " +
                       ", ".join(f"{m['label']} ({m['current_raw']})" for m in bad) +
                       ". They're excluded from all ratios.")
        st.download_button("Download full analysis (JSON)", json.dumps(analysis, indent=1),
                           file_name=f"finlens_{analysis['doc_id']}.json", mime="application/json")

    # --------------------------------------------------------------------------
    with tab_how:
        st.graphviz_chart("""
    digraph G { rankdir=LR; node [shape=box, style="rounded", fontname="Helvetica", fontsize=11];
      pdf [label="Report\\n(PDF / SEC 10-K)"]; idx [label="Pages → chunks\\nBM25 + embeddings"];
      ext [label="LLM: copy figures\\n+ page + quote"]; ver [label="Code: verify on page\\n+ quote match", color="#1D9E75"];
      rat [label="Code: ratios\\n+ A = L + E check", color="#1D9E75"]; gen [label="LLM: summary,\\nred flags, Q&A"];
      chk [label="Code: check every\\nnumber & quote", color="#1D9E75"]; ui [label="Highlighted\\nresults"];
      pdf -> idx -> ext -> ver -> rat -> gen -> chk -> ui; }""")
        st.markdown("""
    - **The LLM reads; Python counts.** The model only copies figures exactly as printed. Unit conversion, growth rates,
      margins and every other ratio are computed in code.
    - **Every figure is checked on its page.** If the cited page doesn't contain the number, FinLens searches the whole
      report; if it's nowhere, the figure is flagged and excluded from all ratios.
    - **Every number in generated text is checked** against the source excerpts, the verified figures and the computed
      ratios (allowing for normal rounding). Unbacked numbers are shown in red.
    - **Every red flag must quote the report.** Flags whose quote can't be found are removed.
    - **Hybrid retrieval** (keyword BM25 + Gemini embeddings, merged with reciprocal rank fusion) finds the right pages
      in 300-page reports.
    """)
        st.caption(DISCLAIMER)


# ==========================================================================
# Workspace 2: Finance assistant (chat)
# ==========================================================================
def page_assistant() -> None:
    st.header("💬 Finance assistant")
    st.caption("Ask about finance concepts, loans, SIPs, retirement, valuation, the report you've loaded, or your own "
               "spending. Calculations are done by built-in calculators, and every number in an answer is checked.")
    ctx = AssistantContext(
        doc=st.session_state.get("doc"),
        retriever=get_retriever() if st.session_state.get("doc") is not None else None,
        analysis=st.session_state.get("analysis"),
        money=st.session_state.get("money_df"),
    )
    chips = []
    if ctx.analysis:
        chips.append(f"📊 Report: {ctx.analysis['title'][:60]}")
    if ctx.money is not None:
        chips.append("💳 Your bank statement")
    st.caption("Context: " + (" · ".join(chips) if chips else "general finance knowledge (load a report or a "
                                                               "statement to ask about them)"))

    llm = get_llm()
    if llm is None:
        st.info("The assistant needs an AI: switch to Private mode with Ollama running, or configure a Gemini key.")
        return

    history: list = st.session_state.setdefault("chat", [])
    suggestions = ["What EMI will I pay on a ₹50 lakh home loan at 8.5% for 20 years?",
                   "How much should I invest monthly to reach ₹1 crore in 15 years at 12%?",
                   "Explain ROCE vs ROE with an example"]
    if ctx.analysis:
        suggestions.append("Summarise this company's profitability and cash flow")
    if ctx.money is not None:
        suggestions.append("Where am I overspending, and what's my savings rate?")
    cols = st.columns(len(suggestions))
    clicked = None
    for c, q in zip(cols, suggestions):
        if c.button(q, width="stretch", key=f"sugg_{q[:20]}"):
            clicked = q

    for res in history:
        _render_chat(res)
    question = st.chat_input("Ask a finance question…") or clicked
    if question:
        with st.chat_message("user"):
            st.write(question)
        try:
            with st.spinner("Thinking…"):
                res = FinanceAssistant(llm, ctx).ask(question, [(r.question, r.answer) for r in history])
            history.append(res)
            _render_chat(res, user=False)
        except BudgetExceeded as e:
            st.warning(str(e))
        except LLMError as e:
            st.error(str(e))
    if history and st.button("Clear chat"):
        st.session_state.chat = []
        st.rerun()


def _render_chat(res, user: bool = True) -> None:
    if user:
        with st.chat_message("user"):
            st.write(res.question)
    with st.chat_message("assistant"):
        st.markdown(highlight_html(res.answer, res.checks).replace("\n", "<br>"), unsafe_allow_html=True)
        bits = []
        if res.checks:
            ok = sum(c.verified for c in res.checks)
            bits.append(f"{ok}/{len(res.checks)} numbers backed by calculators or sources")
        if res.sources:
            bits.append("sources: " + ", ".join(res.sources[:5]))
        if bits:
            st.caption(" · ".join(bits))
        if res.calls:
            with st.expander(f"🧮 {len(res.calls)} tool call(s)"):
                for c in res.calls:
                    status = "✅" if c.ok else f"❌ {c.error}"
                    st.markdown(f"**{c.tool}** `{json.dumps(c.args)}` {status}")
                    if c.ok and not isinstance(c.result, list):
                        st.json(c.result, expanded=False)


# ==========================================================================
# Workspace 3: My money (bank statement)
# ==========================================================================
def page_money() -> None:
    st.header("💳 My money")
    private = current_mode() == "private"
    if private:
        st.success("🔒 Private mode: your statement is analysed on this computer by the local model. "
                   "Nothing is uploaded anywhere, and nothing is saved to disk.")
    else:
        st.warning("☁️ Cloud mode: transactions that keyword rules can't categorise are sent to Gemini, with account "
                   "numbers, UPI IDs, phone numbers and emails masked first. For full privacy, switch to Private mode "
                   "(local AI) or choose 'Rules only'.")

    up = st.file_uploader("Bank statement export (CSV or Excel)", type=["csv", "xlsx", "xls"])
    c1, c2 = st.columns([1, 1])
    use_demo = c1.button("Use the demo statement (fictional data)")
    ai_choice = c2.radio("Categorise with", ["Rules + AI", "Rules only"], horizontal=True,
                         help="Rules cover common Indian merchants; AI handles the rest.")

    data, name = None, None
    if up is not None:
        data, name = up.getvalue(), up.name
    elif use_demo:
        demo = config.ROOT / "samples" / "demo_bank_statement_fictional.csv"
        data, name = demo.read_bytes(), demo.name
    if data is not None and st.button("Analyse statement", type="primary") or (use_demo and data is not None):
        try:
            df = money.parse_statement(data, name)
            llm = get_llm() if ai_choice == "Rules + AI" else None
            with st.spinner("Categorising transactions…"):
                df, stats = money.categorize(df, llm=llm, private=private)
            st.session_state.money_df, st.session_state.money_stats = df, stats
        except money.StatementParseError as e:
            st.error(f"Couldn't read this statement: {e}")
        except (BudgetExceeded, LLMError) as e:
            st.error(str(e))

    df = st.session_state.get("money_df")
    if df is None:
        st.info("Upload a CSV/Excel export from your bank (most Indian banks offer one), or try the demo statement. "
                "PDF statements aren't supported yet.")
        return

    stats = st.session_state.get("money_stats", {})
    facts = money.summary_facts(df)
    st.caption(f"{facts['transactions']} transactions · {facts['period']} · categorised by rules: {stats.get('rules', 0)},"
               f" by AI: {stats.get('ai', 0)}, uncategorised: {stats.get('other', 0)}")
    k = st.columns(4)
    k[0].metric("Income", human(facts["total_income"], "INR"))
    k[1].metric("Spending", human(facts["total_spending"], "INR"),
                help="Excludes investments and transfers to people")
    k[2].metric("Savings rate", f"{facts['overall_savings_rate_pct']}%" if facts["overall_savings_rate_pct"] is not None
                else "—")
    k[3].metric("Recurring / month", human(facts["recurring_monthly_total"], "INR"),
                help=f"{facts['recurring_count']} recurring payments detected")

    st.subheader("Month by month")
    ms = money.monthly_summary(df)
    st.bar_chart(ms[["income", "spending", "invested"]], stack=False)

    left, right = st.columns(2)
    with left:
        st.subheader("Where the money went")
        cb = money.category_breakdown(df)
        st.bar_chart(cb["amount"], horizontal=True)
        st.dataframe(cb.rename(columns={"amount": "₹", "share_pct": "% of spending"}), width="stretch")
    with right:
        st.subheader("Recurring payments")
        rec = money.recurring_payments(df)
        st.dataframe(rec, hide_index=True, width="stretch")
        st.subheader("Largest expenses")
        st.dataframe(money.large_transactions(df).assign(date=lambda x: x["date"].dt.date), hide_index=True,
                     width="stretch")

    with st.expander("All transactions"):
        st.dataframe(df[["date", "description", "category", "amount"]].assign(
            description=lambda x: x["description"].map(money.mask), date=lambda x: x["date"].dt.date),
            hide_index=True, width="stretch")
    st.download_button("⬇️ Download categorised transactions (CSV)",
                       df.assign(description=df["description"].map(money.mask)).to_csv(index=False),
                       file_name="categorised_transactions.csv", mime="text/csv")
    st.caption("💬 Open the Finance assistant to ask questions about your spending.")


# ==========================================================================
# Router: mode + workspace
# ==========================================================================
with st.sidebar:
    st.title("📊 FinLens")
    st.caption("Verified AI for annual reports and personal finance.")
    ok_private, private_msg = private_status()
    modes = ["☁️ Cloud (Gemini)", "🔒 Private (local AI)"]
    default_idx = 1 if current_mode() == "private" else 0
    choice = st.radio("AI mode", modes, index=default_idx,
                      help="Private mode runs a local model with Ollama: your documents and questions never leave "
                           "this computer. Cloud mode uses Google's Gemini.")
    st.session_state.mode = "private" if choice.startswith("🔒") else "cloud"
    if st.session_state.mode == "private":
        if ok_private:
            st.success(f"🔒 {config.OLLAMA_MODEL} running locally. Nothing leaves this computer.")
        else:
            st.error(private_msg + " Private mode works when FinLens runs on your own computer (see README).")
    elif not config.GEMINI_API_KEY:
        st.caption("No Gemini key configured: sample reports only.")
    workspace = st.radio("Workspace", ["📊 Report analyst", "💬 Finance assistant", "💳 My money"])
    st.divider()

if workspace.startswith("📊"):
    page_reports()
elif workspace.startswith("💬"):
    page_assistant()
else:
    page_money()

with st.sidebar:
    st.divider()
    llm_now = get_llm()
    if llm_now is not None and getattr(llm_now, "budget", None) and not getattr(llm_now, "private", False):
        st.caption(f"AI calls this session: {llm_now.budget.used}/{llm_now.budget.max_calls}")
    st.caption(DISCLAIMER)
