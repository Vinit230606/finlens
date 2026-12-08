"""Statement transcription + Excel model (offline)."""
from __future__ import annotations

import io
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

from finlens.documents import load_pdf
from finlens.excel_model import KF_ROW, build_workbook
from finlens.pipeline import analyze
from finlens.statements import statement_stats, transcribe_all


@pytest.fixture
def analysed(report_pdf, fake_llm):
    doc = load_pdf(report_pdf, "Example Corp (fictional)")
    return doc, analyze(doc, fake_llm)


def test_transcription_verifies_every_value(analysed, fake_llm):
    doc, a = analysed
    st = {s["group"]: s for s in transcribe_all(doc, a, fake_llm)}
    bal = {ln["label"]: ln for ln in st["balance"]["lines"]}
    assert bal["Total assets"]["current_status"] == "verified"
    assert bal["Total liabilities"]["current_status"] == "unverified"     # planted transcription error
    assert bal["Total liabilities"]["prior_status"] == "verified"
    assert bal["Assets"]["current"] is None and bal["Assets"]["kind"] == "header"
    cf = st["cashflow"]["lines"][0]
    assert cf["current_status"] == "relocated" and cf["page"] == 5
    assert st["income"]["lines"][1]["current"] == -500.0
    stats = statement_stats(list(st.values()))
    assert stats["unverified"] == 1 and stats["values"] == 22


def test_dash_values_checked_against_their_row():
    # Regression (AAPL 10-K p. 41): "Proceeds from issuance of term debt, net | — | 4,481" was transcribed
    # correctly as "—", but parse_number("—") = 0 isn't written on the page, so the cell was marked red.
    from finlens.documents import Document, Page
    from finlens.statements import LineOut, StatementOut, transcribe_statement

    page = Page(1, "CONSOLIDATED STATEMENTS OF CASH FLOWS\n(In millions)\n"
                   "Proceeds from issuance of term debt, net | — | 4,481\n"
                   "Repayments of term debt | ( 12,396 ) | ( 10,932 )")
    doc = Document(doc_id="t", title="t", source="pdf", pages=[page])

    class OneShot:
        def json(self, prompt, schema, system=None, temperature=0.1):
            return StatementOut(found=True, unit="millions", currency="USD", current_period="2026",
                                prior_period="2025", lines=[
                LineOut(label="Proceeds from issuance of term debt, net", current_value="—",
                        prior_value="4,481", page=1, kind="item"),
                # wrong: the page prints (12,396) here, not a dash
                LineOut(label="Repayments of term debt", current_value="—", prior_value="(10,932)",
                        page=1, kind="item")])

    lines = transcribe_statement("cashflow", doc, [1], OneShot())["lines"]
    assert (lines[0]["current_status"], lines[0]["prior_status"]) == ("verified", "verified")
    assert (lines[1]["current_status"], lines[1]["prior_status"]) == ("unverified", "verified")


def test_workbook_structure_and_formulas(analysed, fake_llm):
    doc, a = analysed
    data = build_workbook(a, transcribe_all(doc, a, fake_llm))
    wb = load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Cover", "Key Figures", "Ratios", "Projections", "DCF",
                             "Income Statement", "Balance Sheet", "Cash Flow", "AI Insights"]
    kf = wb["Key Figures"]
    assert kf[f"C{KF_ROW['revenue']}"].value == pytest.approx(1250.0)       # in reported millions
    assert kf[f"C{KF_ROW['cash']}"].value is None                           # unverified -> left blank
    assert kf[f"F{KF_ROW['cash']}"].value == "450.0"                        # AI reading shown for checking
    assert kf[f"C{KF_ROW['revenue']}"].font.color.rgb.endswith("0000FF")    # blue = from report
    assert wb["Ratios"]["B7"].value.startswith("=IF(OR(")                   # live formula, not a number
    assert wb["Projections"]["D13"].value == "=N(C13)*(1+D6)"
    assert wb["Projections"]["D6"].fill.fgColor.rgb.endswith("FFFF00")      # yellow assumption
    assert wb["Balance Sheet"]["E8"].value.startswith("✗")                  # flagged line


@pytest.mark.skipif(shutil.which("soffice") is None and shutil.which("libreoffice") is None,
                    reason="LibreOffice not installed")
def test_workbook_recalculates_without_errors(analysed, fake_llm, tmp_path):
    """Optional: recalc with LibreOffice and read the computed values."""
    doc, a = analysed
    path = tmp_path / "model.xlsx"
    path.write_bytes(build_workbook(a, transcribe_all(doc, a, fake_llm)))
    conv = subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp_path / "out"),
                           str(path)], capture_output=True, timeout=120)
    out = tmp_path / "out" / "model.xlsx"
    if conv.returncode != 0 or not out.exists():
        pytest.skip("LibreOffice conversion unavailable")
    wb = load_workbook(out, data_only=True)
    assert wb["Ratios"]["B5"].value == pytest.approx(150 / 1100)
    assert wb["Projections"]["D13"].value == pytest.approx(1250 * (1 + 150 / 1100))
    assert wb["Projections"]["C18"].value == pytest.approx(230)
    errors = [c.coordinate for ws in wb for row in ws.iter_rows() for c in row
              if isinstance(c.value, str) and c.value.startswith("#")]
    assert errors == []
