"""SEC EDGAR: fetch the latest 10-K for a ticker, plus XBRL ground truth for evaluation.

EDGAR is free and public. The SEC requires a User-Agent with a name and email
(set SEC_USER_AGENT) and asks clients to stay under 10 requests per second.
"""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path

from . import config
from .documents import Document, load_html

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"

# FinLens metric -> XBRL us-gaap concepts to try, in order
XBRL_CONCEPTS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    # Total equity INCLUDING non-controlling interests, matching the extraction definition (and A = L + E);
    # companies without NCI only tag StockholdersEquity.
    "total_equity": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                     "StockholdersEquity"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "operating_cash_flow": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
}
DURATION_METRICS = {"revenue", "operating_income", "net_income", "eps_diluted", "operating_cash_flow", "capex"}

_last_request = 0.0


class EdgarError(RuntimeError):
    pass


def _get(url: str, as_json: bool = True):
    import requests

    global _last_request
    if not config.SEC_USER_AGENT:
        raise EdgarError("Set SEC_USER_AGENT (e.g. 'Your Name you@example.com') to use SEC EDGAR.")
    wait = 0.15 - (time.time() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.time()
    r = requests.get(url, headers={"User-Agent": config.SEC_USER_AGENT,
                                   "Accept-Encoding": "gzip, deflate"}, timeout=30)
    if r.status_code == 404:
        raise EdgarError("Not found on SEC EDGAR.")
    r.raise_for_status()
    return r.json() if as_json else r.text


def _cached(path: Path | None, fetch):
    if path and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch()
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    return data


def ticker_to_cik(ticker: str, cache_dir: Path | None = None) -> tuple[int, str]:
    data = _cached(cache_dir / "company_tickers.json" if cache_dir else None, lambda: _get(TICKERS_URL))
    t = ticker.strip().upper()
    for row in data.values():
        if row["ticker"].upper() == t:
            return int(row["cik_str"]), row["title"]
    raise EdgarError(f"Ticker '{ticker}' not found on SEC EDGAR (US-listed companies only).")


def latest_10k(submissions: dict) -> dict:
    recent = submissions["filings"]["recent"]
    for form, acc, doc, rep, filed in zip(recent["form"], recent["accessionNumber"], recent["primaryDocument"],
                                          recent["reportDate"], recent["filingDate"]):
        if form == "10-K":
            return {"accession": acc, "primary_document": doc, "report_date": rep, "filing_date": filed}
    raise EdgarError("No 10-K found in this company's recent filings.")


def filing_url(cik: int, accession: str, primary_document: str) -> str:
    return ARCHIVE_URL.format(cik=cik, acc=accession.replace("-", ""), doc=primary_document)


def load_10k(ticker: str, cache_dir: Path | None = None) -> Document:
    cik, name = ticker_to_cik(ticker, cache_dir)
    subs = _cached(cache_dir / f"sub_{cik}.json" if cache_dir else None,
                   lambda: _get(SUBMISSIONS_URL.format(cik=cik)))
    f = latest_10k(subs)
    url = filing_url(cik, f["accession"], f["primary_document"])
    html_path = cache_dir / f"10k_{cik}_{f['accession']}.html" if cache_dir else None
    if html_path and html_path.exists():
        html = html_path.read_text(encoding="utf-8")
    else:
        html = _get(url, as_json=False)
        if html_path:
            html_path.write_text(html, encoding="utf-8")
    title = f"{name} ({ticker.upper()}) 10-K, fiscal year ended {f['report_date']}"
    return load_html(html, title, meta={"ticker": ticker.upper(), "cik": cik, "url": url, **f})


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def ground_truth(facts: dict, accession: str, report_date: str) -> dict[str, float]:
    """Pick each metric's value reported in this 10-K for the fiscal year ending report_date."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out: dict[str, float] = {}
    for metric, concepts in XBRL_CONCEPTS.items():
        for concept in concepts:
            units = gaap.get(concept, {}).get("units", {})
            entries = units.get("USD/shares" if metric == "eps_diluted" else "USD", [])
            for e in entries:
                if e.get("accn") != accession or e.get("end") != report_date:
                    continue
                if not str(e.get("form", "")).startswith("10-K"):
                    continue
                if metric in DURATION_METRICS:
                    if "start" not in e or not 330 <= _days(e["start"], e["end"]) <= 380:
                        continue
                out[metric] = float(e["val"])
                break
            if metric in out:
                break
    return out


def fetch_ground_truth(cik: int, accession: str, report_date: str, cache_dir: Path | None = None) -> dict:
    facts = _cached(cache_dir / f"facts_{cik}.json" if cache_dir else None,
                    lambda: _get(FACTS_URL.format(cik=cik)))
    return ground_truth(facts, accession, report_date)
