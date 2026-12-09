"""Smoke-test the Streamlit app headlessly with a pre-analysed sample (no API key needed)."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from finlens import config
from finlens.documents import load_pdf
from finlens.pipeline import analyze, save_bundle

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_landing_without_key(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert "trust the numbers" in at.header[0].value


def test_app_opens_sample_and_renders_tabs(monkeypatch, tmp_path, report_pdf, fake_llm):
    doc = load_pdf(report_pdf, "Example Corp (fictional) 2024")
    save_bundle(tmp_path, doc, analyze(doc, fake_llm))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)

    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.button[0].click().run()
    assert not at.exception, at.exception
    assert at.header[0].value == "Example Corp (fictional) 2024"
    labels = [m.label for m in at.metric]
    assert any(l.startswith("Revenue") for l in labels)
    md = " ".join(m.value for m in at.markdown)
    assert "num-bad" in md and "31%" in md          # the invented number is shown in red
    assert "Patent lawsuit" in md
    assert len(at.dataframe) >= 2
    assert any("Excel model" in b.label for b in at.get("download_button"))


def test_only_two_workspaces(monkeypatch, tmp_path):
    # Scope cut (8 Dec): "My money" was removed; FinLens has the report analyst and the finance assistant.
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception, at.exception
    assert list(at.sidebar.radio[1].options) == ["📊 Report analyst", "💬 Finance assistant"]


def test_private_mode_never_falls_back_to_cloud(monkeypatch, tmp_path):
    # Private mode is a promise (U3.2/U3.3): with Ollama not running and a Gemini key configured, every
    # workspace must show the setup message and must not create or call the cloud model.
    from finlens import llm as llm_mod

    class NoCloud:
        def __init__(self, *a, **k):
            raise AssertionError("Gemini was used in private mode")

    monkeypatch.setattr(llm_mod, "GeminiLLM", NoCloud)
    # The app caches private_status() for 20 s; an earlier test may have cached the REAL status (e.g. Ollama
    # running on the developer's machine), which would hide the patched "not running" below.
    import streamlit as st

    st.cache_data.clear()
    monkeypatch.setattr(llm_mod.OllamaLLM, "status",
                        staticmethod(lambda *a, **k: (False, "Ollama isn't running. Run `ollama pull qwen2.5:7b`.")))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "configured-but-must-not-be-used")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)

    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("🔒 Private (local AI)").run()
    assert not at.exception, at.exception
    assert any("ollama pull" in e.value for e in at.sidebar.error)

    at.sidebar.radio[2].set_value("US 10-K (SEC)").run()
    at.sidebar.text_input[0].input("AAPL").run()
    assert next(b for b in at.sidebar.button if "10-K" in b.label).disabled   # can't start a cloud analysis

    at.sidebar.radio[1].set_value("💬 Finance assistant").run()
    assert not at.exception, at.exception
    assert any("needs an AI" in i.value for i in at.info)
    assert "llm_cloud" not in at.session_state


def test_sample_link_opens_that_sample(monkeypatch, tmp_path, report_pdf, fake_llm):
    # The website's "Open the sample" buttons link to the app with ?sample=<symbol or doc id>.
    doc = load_pdf(report_pdf, "Example Corp (EXMP) Annual Report FY2024")
    save_bundle(tmp_path, doc, analyze(doc, fake_llm))
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    at = AppTest.from_file(APP, default_timeout=30)
    at.query_params["sample"] = "exmp"
    at.run()
    assert not at.exception, at.exception
    assert at.header[0].value == "Example Corp (EXMP) Annual Report FY2024"
    at2 = AppTest.from_file(APP, default_timeout=30)
    at2.query_params["sample"] = "NOPE"
    at2.run()
    assert not at2.exception and "trust the numbers" in at2.header[0].value      # unknown sample: landing page


def test_secrets_saved_after_start_are_picked_up(monkeypatch):
    # Regression (live app, 9 Dec): secrets saved in Streamlit Cloud after the app started never reached
    # config.GEMINI_API_KEY (read once at import), so the app kept saying "No Gemini key configured".
    import streamlit as st

    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "MAX_CALLS_PER_DAY", 500)
    for k in ("GEMINI_API_KEY", "GEMINI_MODELS", "MAX_CALLS_PER_DAY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(st, "secrets", {"GEMINI_API_KEY": "from-secrets", "GEMINI_MODELS": "a, b",
                                        "MAX_CALLS_PER_DAY": "200"})
    config.refresh_from_secrets()
    assert config.GEMINI_API_KEY == "from-secrets" and config.GEMINI_MODELS == ["a", "b"]
    assert config.MAX_CALLS_PER_DAY == 200


def test_assistant_workspace_without_ai(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.sidebar.radio[1].set_value("💬 Finance assistant").run()
    assert not at.exception, at.exception
    assert any("needs an AI" in i.value for i in at.info)
