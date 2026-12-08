"""India data sources: NSE annual reports and XBRL/iXBRL results filings (offline, fictional data)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from finlens import india
from finlens.india_xbrl import CONCEPTS, fiscal_year_end, ground_truth, inspect, parse_filing

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_results_ixbrl.html"


# --------------------------------------------------------------------------
# NSE annual reports
# --------------------------------------------------------------------------
NSE_LISTING = {"data": [
    {"companyName": "Example Textiles Limited", "fromYr": "2023", "toYr": "2024",
     "fileName": "https://nsearchives.nseindia.com/annual_reports/AR_EXAMPLE_2024.pdf", "broadcast_dttm": "01-08-2024"},
    {"companyName": "Example Textiles Limited", "fromYr": "2024", "toYr": "2025",
     "fileName": "https://nsearchives.nseindia.com/annual_reports/AR_EXAMPLE_2025.zip", "broadcast_dttm": "05-08-2025"},
    {"companyName": "Example Textiles Limited", "fromYr": "2022", "toYr": "2023", "fileName": "not-a-url"},
]}


def test_parse_annual_reports_newest_first():
    reports = india.parse_annual_reports(NSE_LISTING)
    assert [r["to_year"] for r in reports] == [2025, 2024]          # row without a URL dropped
    assert reports[0]["url"].endswith(".zip") and india.fy_label(reports[0]) == "FY2024-25"
    assert india.parse_annual_reports([]) == [] and india.parse_annual_reports("junk") == []


def test_pdf_from_zip_picks_largest_pdf(report_pdf):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("notice_of_agm.pdf", b"%PDF-1.4 tiny")
        zf.writestr("annual_report.pdf", report_pdf)
        zf.writestr("readme.txt", "x")
    assert india.pdf_from_download(buf.getvalue()) == report_pdf
    assert india.pdf_from_download(report_pdf) == report_pdf
    with pytest.raises(india.NSEError):
        india.pdf_from_download(b"<html>blocked</html>")


class FakeResp:
    def __init__(self, status=200, payload=None, content=b""):
        self.status_code, self._payload, self.content = status, payload, content

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    def __init__(self, api_responses, file_bytes=b""):
        self.headers, self.calls = {}, []
        self.api_responses = list(api_responses)
        self.file_bytes = file_bytes

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        if url.endswith(india.WARMUP_PAGE):
            return FakeResp(200)
        if india.ANNUAL_REPORTS_API in url:
            return self.api_responses.pop(0)
        return FakeResp(200, content=self.file_bytes)


def test_load_nse_annual_report_end_to_end(report_pdf, tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("AR.pdf", report_pdf)
    session = FakeSession([FakeResp(200, NSE_LISTING)], buf.getvalue())
    client = india.NSEClient(cache_dir=tmp_path, session=session)
    doc = india.load_nse_annual_report("example", 2025, client=client)
    assert doc.source == "nse-annual-report" and doc.meta["symbol"] == "EXAMPLE" and doc.meta["to_year"] == 2025
    assert "FY2024-25" in doc.title and len(doc.pages) == 6
    assert session.calls[0].endswith(india.WARMUP_PAGE)              # cookies first
    assert india.load_nse_annual_report("example", 2025, client=client).doc_id == doc.doc_id  # cached
    assert sum(india.ANNUAL_REPORTS_API in c for c in session.calls) == 1


def test_nse_blocking_gives_friendly_error(tmp_path):
    session = FakeSession([FakeResp(403), FakeResp(403)])
    client = india.NSEClient(session=session)
    with pytest.raises(india.NSEError, match="blocks automated"):
        client.annual_reports("TCS")
    assert "symbol=TCS" in india.manual_link("tcs")


def test_truncated_download_is_rejected_and_not_cached(tmp_path):
    # Regression (Nestle India FY2026): the connection dropped after 1.7 of 19.7 MB; the partial file was cached
    # and later loaded as a 0-page PDF, reported as "Scanned PDFs aren't supported".
    from types import SimpleNamespace

    class Session:
        headers: dict = {}

        def get(self, url, timeout=None, params=None):
            return SimpleNamespace(status_code=200, content=b"%PDF-1.7 partial",
                                   headers={"Content-Length": "19722134"})

    c = india.NSEClient(cache_dir=tmp_path, session=Session())
    c._warmed = True
    with pytest.raises(india.NSEError, match="cut short"):
        c.download("https://nsearchives.nseindia.in/annual_reports/x.pdf")
    assert not list(tmp_path.glob("file_*"))


def test_unknown_symbol(tmp_path):
    client = india.NSEClient(session=FakeSession([FakeResp(200, {"data": []})]))
    with pytest.raises(india.NSEError, match="No annual reports"):
        client.annual_reports("NOSUCH")


# --------------------------------------------------------------------------
# XBRL / iXBRL results filings
# --------------------------------------------------------------------------
def test_ixbrl_ground_truth_picks_full_year_non_segment_values():
    f = parse_filing(FIXTURE.read_bytes())
    assert f.inline and f.info["basis"] == "Consolidated" and str(fiscal_year_end(f)) == "2025-03-31"
    gt = ground_truth(f)
    assert gt["revenue"] == pytest.approx(4_81_260 * 1e5)            # FY, not Q4 / prior year / segment
    assert gt["net_income"] == pytest.approx(38_640 * 1e5)
    assert gt["eps_diluted"] == pytest.approx(24.15)                 # per share, no scaling
    assert gt["total_assets"] == pytest.approx(5_94_020 * 1e5)       # instant at year end
    assert gt["capex"] == pytest.approx(29_840 * 1e5)                # sign="-" handled, stored positive
    assert "cash" not in gt                                          # not in the filing -> no guess
    assert any(r["dimensional"] for r in inspect(f, "revenue"))
    zero = [x for x in f.facts if x.concept == "ExceptionalItemsBeforeTax"]
    assert zero and zero[0].value == 0.0                             # '-' means zero


def test_classic_xbrl_instance():
    xml = b"""<?xml version="1.0"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-capmkt="http://example/in-capmkt">
  <xbrli:context id="D2025"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate><xbrli:endDate>2025-03-31</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="I2025"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:instant>2025-03-31</xbrli:instant></xbrli:period></xbrli:context>
  <in-capmkt:RevenueFromOperations contextRef="D2025" unitRef="INR" decimals="-5">48126000000</in-capmkt:RevenueFromOperations>
  <in-capmkt:Assets contextRef="I2025" unitRef="INR" decimals="-5">59402000000</in-capmkt:Assets>
  <in-capmkt:NatureOfReportStandaloneConsolidated contextRef="D2025">Standalone</in-capmkt:NatureOfReportStandaloneConsolidated>
</xbrli:xbrl>"""
    f = parse_filing(xml)
    assert not f.inline and f.info["basis"] == "Standalone"
    assert ground_truth(f) == {"revenue": 48126000000.0, "total_assets": 59402000000.0}


def test_total_equity_prefers_equity_including_nci():
    # India-first F2.2: total equity INCLUDING non-controlling interests ('Equity') comes before the parent-only
    # concept, so the answer key matches the extraction definition. Fictional values.
    xml = b"""<?xml version="1.0"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-capmkt="http://example/in-capmkt">
  <xbrli:context id="D2025"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate><xbrli:endDate>2025-03-31</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="I2025"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:instant>2025-03-31</xbrli:instant></xbrli:period></xbrli:context>
  <in-capmkt:RevenueFromOperations contextRef="D2025" unitRef="INR" decimals="-5">48126000000</in-capmkt:RevenueFromOperations>
  <in-capmkt:EquityAttributableToOwnersOfParent contextRef="I2025" unitRef="INR" decimals="-5">25000000000</in-capmkt:EquityAttributableToOwnersOfParent>
  <in-capmkt:Equity contextRef="I2025" unitRef="INR" decimals="-5">26158000000</in-capmkt:Equity>
</xbrli:xbrl>"""
    assert ground_truth(parse_filing(xml))["total_equity"] == 26158000000.0
    parent_only = xml.replace(b"<in-capmkt:Equity contextRef", b"<in-capmkt:Ignored contextRef").replace(
        b"</in-capmkt:Equity>", b"</in-capmkt:Ignored>")
    assert ground_truth(parse_filing(parent_only))["total_equity"] == 25000000000.0


def test_answer_key_override_reading(tmp_path):
    # India-first F6.1 / design §7: '#' comment lines are skipped, and hand-checked rows override the XBRL
    # truth for that symbol (the merge is the same expression run_eval_india.main uses). Fictional values.
    from eval.run_eval_india import read_rows

    root = Path(__file__).resolve().parent.parent
    assert read_rows(root / "eval" / "india_answer_key.csv") == []      # template: comments only
    assert all(not r["symbol"].startswith("#") for r in read_rows(root / "eval" / "india_cases.csv"))
    key = tmp_path / "key.csv"
    key.write_text("symbol,metric,value_rupees\n# a comment\nexmp,revenue,48126000000\nEXMP,cash,1200000000\n"
                   "OTHER,revenue,1\n", encoding="utf-8")
    overrides = {(r["symbol"].upper(), r["metric"]): float(r["value_rupees"]) for r in read_rows(key)}
    truth = {"revenue": 48000000000.0, "total_assets": 59402000000.0}         # from XBRL
    truth.update({m: v for (s, m), v in overrides.items() if s == "EXMP"})
    assert truth == {"revenue": 48126000000.0, "total_assets": 59402000000.0, "cash": 1200000000.0}


def test_concept_map_covers_all_metrics():
    from finlens.extraction import METRICS
    assert set(CONCEPTS) == set(METRICS)


def test_app_has_nse_source(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    from finlens import config
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "SAMPLES_DIR", tmp_path)
    app = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app, default_timeout=30).run()
    at.sidebar.radio[2].set_value("NSE company (India)").run()
    assert not at.exception, at.exception
    assert any("NSE symbol" in t.label for t in at.sidebar.text_input)
