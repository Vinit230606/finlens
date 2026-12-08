"""NSE (National Stock Exchange of India): find and download a listed company's annual report.

NSE publishes every listed company's annual report (PDF, sometimes zipped) and lists them through
the JSON endpoint behind its "Corporate filings → Annual Reports" page. The endpoint is unofficial:
NSE expects browser-like headers and cookies from a prior page visit, and may refuse automated or
non-Indian traffic. Every failure therefore ends in a friendly message telling the user to download
the PDF from nseindia.com and upload it instead.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

from .documents import Document, load_pdf

NSE_BASE = "https://www.nseindia.com"
ANNUAL_REPORTS_API = "/api/annual-reports"
WARMUP_PAGE = "/companies-listing/corporate-filings-annual-reports"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Referer": NSE_BASE + WARMUP_PAGE,
}


class NSEError(RuntimeError):
    pass


def manual_link(symbol: str) -> str:
    return f"{NSE_BASE}{WARMUP_PAGE}?symbol={symbol.upper()}"


class NSEClient:
    def __init__(self, cache_dir: Path | None = None, timeout: int = 30, session=None):
        import requests

        self.session = session or requests.Session()
        self.session.headers.update(HEADERS)
        self.timeout = timeout
        self.cache_dir = cache_dir
        self._warmed = False

    # ------------------------------------------------------------------
    def _warm(self, force: bool = False) -> None:
        """Visit a normal NSE page first so the session gets the cookies the API expects."""
        if self._warmed and not force:
            return
        try:
            self.session.get(NSE_BASE + WARMUP_PAGE, timeout=self.timeout)
        except Exception as e:
            raise NSEError(f"Couldn't reach nseindia.com ({e}).") from e
        self._warmed = True

    def get_json(self, path: str, params: dict) -> object:
        self._warm()
        for attempt in range(2):
            try:
                r = self.session.get(NSE_BASE + path, params=params, timeout=self.timeout)
            except Exception as e:
                raise NSEError(f"Couldn't reach nseindia.com ({e}).") from e
            if r.status_code in (401, 403) and attempt == 0:
                self._warm(force=True)
                continue
            if r.status_code != 200:
                raise NSEError(f"NSE refused the request (HTTP {r.status_code}). NSE often blocks automated or "
                               "non-Indian traffic.")
            try:
                return r.json()
            except ValueError as e:
                raise NSEError("NSE returned an unexpected (non-JSON) response.") from e
        raise NSEError("NSE refused the request.")

    # ------------------------------------------------------------------
    def annual_reports(self, symbol: str) -> list[dict]:
        cache = self.cache_dir / f"annual_reports_{symbol.upper()}.json" if self.cache_dir else None
        if cache and cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        data = self.get_json(ANNUAL_REPORTS_API, {"index": "equities", "symbol": symbol.upper()})
        reports = parse_annual_reports(data)
        if not reports:
            raise NSEError(f"No annual reports found on NSE for '{symbol.upper()}'. Check the NSE symbol "
                           "(e.g. TCS, INFY, RELIANCE, HDFCBANK).")
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(reports), encoding="utf-8")
        return reports

    def download(self, url: str) -> bytes:
        path = None
        if self.cache_dir:
            path = self.cache_dir / ("file_" + hashlib.sha1(url.encode()).hexdigest()[:16])
            if path.exists():
                return path.read_bytes()
        self._warm()
        try:
            r = self.session.get(url, timeout=max(self.timeout, 120))
        except Exception as e:
            raise NSEError(f"Couldn't download the report ({e}).") from e
        if r.status_code != 200:
            raise NSEError(f"NSE refused the download (HTTP {r.status_code}).")
        # A dropped connection can end a large download early (Nestle FY2026: 1.7 of 19.7 MB). Never cache or
        # parse a partial file: it would load as an empty PDF and look like a scanned report.
        expected = (getattr(r, "headers", None) or {}).get("Content-Length")
        if expected and expected.isdigit() and int(expected) != len(r.content):
            raise NSEError(f"The download was cut short ({len(r.content):,} of {int(expected):,} bytes). "
                           "Try again, or download the PDF from nseindia.com and upload it.")
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(r.content)
        return r.content


def _year(v) -> int | None:
    try:
        return int(str(v).strip()[:4])
    except (TypeError, ValueError):
        return None


def parse_annual_reports(data: object) -> list[dict]:
    """Normalise NSE's listing into [{company, from_year, to_year, url, submitted}], newest first.

    Field names are read defensively because the endpoint is undocumented.
    """
    rows = data.get("data", []) if isinstance(data, dict) else data if isinstance(data, list) else []
    out = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = next((str(v) for k, v in row.items() if isinstance(v, str) and v.startswith("http")
                    and any(t in k.lower() for t in ("file", "url", "link", "attach"))), None)
        if not url:
            continue
        out.append({
            "company": row.get("companyName") or row.get("company") or "",
            "from_year": _year(row.get("fromYr") or row.get("fromYear")),
            "to_year": _year(row.get("toYr") or row.get("toYear")),
            "url": url,
            "submitted": row.get("broadcast_dttm") or row.get("submissionDate") or row.get("date") or "",
        })
    out.sort(key=lambda r: (r["to_year"] or 0, r["submitted"]), reverse=True)
    return out


def pdf_from_download(data: bytes) -> bytes:
    """NSE serves annual reports as PDFs or as ZIPs containing PDFs; return the main PDF."""
    if data[:4] == b"%PDF":
        return data
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            pdfs = [i for i in zf.infolist() if i.filename.lower().endswith(".pdf")]
            if not pdfs:
                raise NSEError("The downloaded ZIP has no PDF inside.")
            main = max(pdfs, key=lambda i: i.file_size)  # the annual report is the biggest file
            return zf.read(main)
    raise NSEError("The downloaded file isn't a PDF or ZIP.")


def fy_label(r: dict) -> str:
    if r.get("from_year") and r.get("to_year"):
        return f"FY{r['from_year']}-{str(r['to_year'])[-2:]}"
    return str(r.get("to_year") or "?")


def load_nse_annual_report(symbol: str, to_year: int | None = None, client: NSEClient | None = None,
                           cache_dir: Path | None = None) -> Document:
    client = client or NSEClient(cache_dir=cache_dir)
    reports = client.annual_reports(symbol)
    chosen = next((r for r in reports if to_year and r["to_year"] == to_year), reports[0])
    pdf = pdf_from_download(client.download(chosen["url"]))
    name = chosen["company"] or symbol.upper()
    doc = load_pdf(pdf, f"{name} ({symbol.upper()}) Annual Report {fy_label(chosen)}")
    doc.source = "nse-annual-report"
    doc.meta.update({"symbol": symbol.upper(), "url": chosen["url"], "from_year": chosen["from_year"],
                     "to_year": chosen["to_year"], "exchange": "NSE"})
    return doc
