"""Build a starter financial model (.xlsx) from a FinLens analysis.

Sheets
  Cover               what's inside, legend, verification summary, disclaimer
  Key Figures         10 standard figures, two years; ONLY verified values are filled in
  Ratios              live Excel formulas on Key Figures
  Projections         5-year driver model; yellow assumption cells default to last year's actuals
  DCF                 simple discounted-cash-flow on projected free cash flow (placeholder inputs)
  Income Statement /
  Balance Sheet /
  Cash Flow           full statements as transcribed, each value marked verified / not found
  AI Insights         summary, red flags (and removed flags) with page references

Conventions: blue = value from the report, black = formula, green = link to another sheet,
yellow fill = assumption to review, red fill = value NOT found in the report.
"""
from __future__ import annotations

import io
import re
from datetime import date

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .extraction import METRICS
from .numbers import UNIT_MULTIPLIERS

FONT = "Arial"
BLUE, BLACK, GREEN, WHITE = "0000FF", "000000", "008000", "FFFFFF"
F_HEAD = PatternFill("solid", fgColor="1F3864")
F_SECTION = PatternFill("solid", fgColor="D9E1F2")
F_YELLOW = PatternFill("solid", fgColor="FFFF00")
F_OK = PatternFill("solid", fgColor="E2EFDA")
F_WARN = PatternFill("solid", fgColor="FFF2CC")
F_BAD = PatternFill("solid", fgColor="F8CBAD")
THIN_TOP = Border(top=Side(style="thin", color="808080"))

NUM = '#,##0.0;(#,##0.0);"-"'
PCT = '0.0%;(0.0%);"-"'
MULT = '0.00"x";(0.00"x");"-"'
EPS = '0.00;(0.00);"-"'

KF_ROW = {key: 5 + i for i, key in enumerate(METRICS)}          # Key Figures rows 5..14
UNIT_WORD = {"units": "", "thousands": "thousands", "millions": "millions", "billions": "billions",
             "lakhs": "lakh", "crores": "crore"}


def font(color: str = BLACK, bold: bool = False, size: int = 10, italic: bool = False) -> Font:
    return Font(name=FONT, color=color, bold=bold, size=size, italic=italic)


def _unit_label(currency: str, unit: str) -> str:
    word = UNIT_WORD.get(unit, unit)
    return f"{currency} {word}".strip() if word else (currency or "as reported")


def _year_labels(current_period: str, n: int = 5) -> list[str]:
    m = re.search(r"(19|20)\d{2}", current_period or "")
    if m:
        y = int(m.group(0))
        return [f"FY{y + i}E" for i in range(1, n + 1)]
    return [f"Year {i}" for i in range(1, n + 1)]


def _header(ws, row: int, values: list[str], widths: list[int] | None = None) -> None:
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        c.font, c.fill = font(WHITE, bold=True), F_HEAD
        c.alignment = Alignment(horizontal="center" if i > 1 else "left", vertical="center", wrap_text=True)
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def _title(ws, text: str, note: str = "") -> None:
    ws["A1"] = text
    ws["A1"].font = font(bold=True, size=14)
    if note:
        ws["A2"] = note
        ws["A2"].font = font("595959", italic=True, size=9)


def _check_cell(cell, status: str, page: int | None = None) -> None:
    label, fill = {
        "verified": ("✓ on page", F_OK),
        "relocated": (f"↪ found on p. {page}" if page else "↪ other page", F_WARN),
        "unverified": ("✗ not found in report", F_BAD),
        "missing": ("— not reported", None),
    }.get(status, (status, None))
    cell.value = label
    cell.font = font(size=9)
    if fill:
        cell.fill = fill


def _guard(refs: list[str], expr: str, blank: str = '"n/a"') -> str:
    cond = ",".join(f'{r}=""' for r in refs)
    return f"=IF(OR({cond}),{blank},IFERROR({expr},{blank}))"


# ==========================================================================
def build_workbook(analysis: dict, statements: list[dict] | None = None) -> bytes:
    wb = Workbook()
    stmts = {s["group"]: s for s in (statements or [])}
    metas = {s["group"]: s for s in analysis.get("statements", [])}
    inc = metas.get("income", {})
    unit = inc.get("unit") or "units"
    mult = UNIT_MULTIPLIERS.get(unit, 1.0)
    cur = analysis.get("currency") or inc.get("currency") or ""
    unit_label = _unit_label(cur, unit)
    cur_p = inc.get("current_period") or "Current year"
    pri_p = inc.get("prior_period") or "Prior year"

    _cover(wb.active, analysis, statements, unit_label, cur_p, pri_p)
    _key_figures(wb.create_sheet("Key Figures"), analysis, mult, unit_label, cur, cur_p, pri_p)
    _ratios(wb.create_sheet("Ratios"), cur_p)
    _projections(wb.create_sheet("Projections"), unit_label, cur_p, pri_p)
    _dcf(wb.create_sheet("DCF"), unit_label, cur_p)
    for group in ("income", "balance", "cashflow"):
        if group in stmts and stmts[group].get("lines"):
            _statement(wb.create_sheet(stmts[group]["title"]), stmts[group])
    _insights(wb.create_sheet("AI Insights"), analysis)

    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------
def _cover(ws, a: dict, statements, unit_label: str, cur_p: str, pri_p: str) -> None:
    ws.title = "Cover"
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 90
    _title(ws, f"FinLens starter model: {a['title']}")
    v = a.get("verification", {})
    rows = [
        ("Generated", date.today().isoformat()),
        ("Source", f"{a.get('source', '')} · {a.get('meta', {}).get('url', '') or 'uploaded document'}"),
        ("Periods", f"{cur_p} (current) vs {pri_p} (prior)"),
        ("Units", f"All amounts in {unit_label} as reported, except per-share figures"),
        ("Key figures verified", f"{v.get('figures_verified', 0) + v.get('figures_relocated', 0)} of "
                                 f"{v.get('figures_found', 0)} found ({v.get('figures_unverified', 0)} not found in "
                                 "the report and left blank in Key Figures)"),
    ]
    if statements:
        from .statements import statement_stats

        s = statement_stats(statements)
        rows.append(("Statement values verified", f"{s['verified'] + s['relocated']} of {s['values']} "
                                                  f"({s['unverified']} not found, marked red)"))
    r = 3
    for k, val in rows:
        ws.cell(row=r, column=1, value=k).font = font(bold=True)
        ws.cell(row=r, column=2, value=val).font = font()
        r += 1

    r += 1
    ws.cell(row=r, column=1, value="How to read this file").font = font(bold=True, size=12)
    r += 1
    legend = [
        ("Blue text", "Value copied from the report and verified on its page", font(BLUE), None),
        ("Black text", "Formula", font(), None),
        ("Green text", "Link to another sheet", font(GREEN), None),
        ("Yellow fill", "Assumption: review and overwrite with your own view", font(), F_YELLOW),
        ("Red fill", "Value NOT found in the report: check before use", font(), F_BAD),
    ]
    for name, desc, f, fill in legend:
        c = ws.cell(row=r, column=1, value=name)
        c.font = f
        if fill:
            c.fill = fill
        ws.cell(row=r, column=2, value=desc).font = font()
        r += 1

    r += 1
    ws.cell(row=r, column=1, value="Sheets").font = font(bold=True, size=12)
    r += 1
    guide = [
        ("Key Figures", "10 standard figures for two years. Blank = couldn't be verified; the AI's reading is "
                        "in column F so you can check and type it in."),
        ("Ratios", "Growth, margins, returns, leverage, cash conversion: live formulas on Key Figures."),
        ("Projections", "5-year driver model. Each yellow driver starts at last year's actual and carries forward."),
        ("DCF", "Discounted free cash flow. WACC, terminal growth and net debt are PLACEHOLDERS: set your own."),
        ("Statements", "Income statement, balance sheet and cash flow line by line, as transcribed, with checks."),
        ("AI Insights", "Analyst summary, red flags and removed (unsupported) flags with page references."),
    ]
    for name, desc in guide:
        ws.cell(row=r, column=1, value=name).font = font(bold=True)
        c = ws.cell(row=r, column=2, value=desc)
        c.font, c.alignment = font(), Alignment(wrap_text=True)
        r += 1
    r += 1
    c = ws.cell(row=r, column=1, value="Generated automatically by FinLens. Figures may contain errors; verify against "
                                         "the report. For research and education only, not investment advice.")
    c.font = font("C00000", italic=True, size=9)


# --------------------------------------------------------------------------
def _key_figures(ws, a: dict, mult: float, unit_label: str, cur: str, cur_p: str, pri_p: str) -> None:
    _title(ws, f"Key figures ({unit_label}, as reported)",
           "Only values verified on their page are filled in. Column F shows the AI's reading of any value that "
           "couldn't be verified; check it in the report before typing it into column B/C.")
    _header(ws, 4, ["Figure", pri_p, cur_p, "Source page", "Check", "AI reading (unverified)", "Line item in report"],
            [30, 16, 16, 13, 22, 22, 42])
    metrics = {m["key"]: m for m in a["metrics"]}
    for key, row in KF_ROW.items():
        label, _, per_share = METRICS[key]
        m = metrics.get(key, {})
        ws.cell(row=row, column=1, value=f"{label} ({cur} per share)" if per_share else label).font = font()
        div = 1.0 if per_share else mult
        fmt = EPS if per_share else NUM
        if m.get("trusted") and m.get("current") is not None:
            c = ws.cell(row=row, column=3, value=m["current"] / div)
            c.font, c.number_format = font(BLUE), fmt
            c.comment = Comment(f"Report p. {m.get('page')}: \"{(m.get('quote') or '')[:180]}\"", "FinLens")
        if m.get("trusted") and m.get("prior_status") == "verified" and m.get("prior") is not None:
            c = ws.cell(row=row, column=2, value=m["prior"] / div)
            c.font, c.number_format = font(BLUE), fmt
        ws.cell(row=row, column=4, value=m.get("page")).font = font()
        _check_cell(ws.cell(row=row, column=5), m.get("status", "missing"), m.get("page"))
        if m.get("status") == "unverified":
            c = ws.cell(row=row, column=6, value=m.get("current_raw"))
            c.font, c.fill = font(), F_BAD
            ws.cell(row=row, column=3).fill = F_BAD
        ws.cell(row=row, column=7, value=m.get("line_item") or "").font = font(size=9)
    ws.freeze_panes = "B5"


# --------------------------------------------------------------------------
def _kf(key: str, col: str = "C") -> str:
    return f"'Key Figures'!{col}{KF_ROW[key]}"


RATIO_ROWS = [
    # label, formula builder, format, description
    ("Revenue growth (YoY)", lambda: _guard([_kf("revenue", "B"), _kf("revenue")],
                                            f"({_kf('revenue')}-{_kf('revenue', 'B')})/ABS({_kf('revenue', 'B')})"),
     PCT, "(Revenue − prior) / |prior|"),
    ("Net income growth (YoY)", lambda: _guard([_kf("net_income", "B"), _kf("net_income")],
                                               f"({_kf('net_income')}-{_kf('net_income', 'B')})/ABS({_kf('net_income', 'B')})"),
     PCT, "(Net income − prior) / |prior|"),
    ("Operating margin", lambda: _guard([_kf("operating_income"), _kf("revenue")],
                                        f"{_kf('operating_income')}/{_kf('revenue')}"), PCT, "Operating income / Revenue"),
    ("Net margin", lambda: _guard([_kf("net_income"), _kf("revenue")], f"{_kf('net_income')}/{_kf('revenue')}"),
     PCT, "Net income / Revenue"),
    ("Return on equity", lambda: _guard([_kf("net_income"), _kf("total_equity")],
                                        f"{_kf('net_income')}/{_kf('total_equity')}"), PCT, "Net income / Total equity"),
    ("Return on assets", lambda: _guard([_kf("net_income"), _kf("total_assets")],
                                        f"{_kf('net_income')}/{_kf('total_assets')}"), PCT, "Net income / Total assets"),
    ("Liabilities to equity", lambda: _guard([_kf("total_liabilities"), _kf("total_equity")],
                                             f"{_kf('total_liabilities')}/{_kf('total_equity')}"), MULT,
     "Total liabilities / Total equity"),
    ("Equity ratio", lambda: _guard([_kf("total_equity"), _kf("total_assets")],
                                    f"{_kf('total_equity')}/{_kf('total_assets')}"), PCT, "Total equity / Total assets"),
    ("Cash conversion", lambda: _guard([_kf("operating_cash_flow"), _kf("net_income")],
                                       f"{_kf('operating_cash_flow')}/{_kf('net_income')}"), MULT,
     "Operating cash flow / Net income"),
    ("Free cash flow", lambda: _guard([_kf("operating_cash_flow"), _kf("capex")],
                                      f"{_kf('operating_cash_flow')}-ABS({_kf('capex')})"), NUM,
     "Operating cash flow − |Capex|"),
    ("Balance check: Assets − (Liabilities + Equity)",
     lambda: _guard([_kf("total_assets"), _kf("total_liabilities"), _kf("total_equity")],
                    f"{_kf('total_assets')}-({_kf('total_liabilities')}+{_kf('total_equity')})"), NUM,
     "Should be ~0 (non-controlling interests can explain small gaps)"),
]
RATIO_ROW = {label: 5 + i for i, (label, *_rest) in enumerate(RATIO_ROWS)}


def _ratios(ws, cur_p: str) -> None:
    _title(ws, f"Ratios ({cur_p})", "Live formulas on the Key Figures sheet. 'n/a' = an input is blank (not verified).")
    _header(ws, 4, ["Ratio", "Value", "Formula"], [44, 14, 58])
    for i, (label, build, fmt, desc) in enumerate(RATIO_ROWS):
        r = 5 + i
        ws.cell(row=r, column=1, value=label).font = font()
        c = ws.cell(row=r, column=2, value=build())
        c.font, c.number_format = font(GREEN), fmt
        c.alignment = Alignment(horizontal="right")
        ws.cell(row=r, column=3, value=desc).font = font("595959", size=9)


# --------------------------------------------------------------------------
# Projections: fixed layout so the DCF can reference it
P_ASSUMPTIONS = [  # row, label, historical formula (column C), format
    (6, "Revenue growth", f"=IF(ISNUMBER(Ratios!B{5}),Ratios!B{5},\"n/a\")", PCT),
    (7, "Operating margin", f"=IF(ISNUMBER(Ratios!B{7}),Ratios!B{7},\"n/a\")", PCT),
    (8, "Net margin", f"=IF(ISNUMBER(Ratios!B{8}),Ratios!B{8},\"n/a\")", PCT),
    (9, "Operating cash flow margin", None, PCT),
    (10, "Capex as % of revenue", None, PCT),
]
P_LINES = {"revenue": 13, "operating_income": 14, "net_income": 15, "operating_cash_flow": 16, "capex": 17, "fcf": 18}
PROJ_COLS = ["D", "E", "F", "G", "H"]


def _projections(ws, unit_label: str, cur_p: str, pri_p: str) -> None:
    years = _year_labels(cur_p)
    _title(ws, f"5-year projections ({unit_label})",
           "Yellow cells are drivers. Each starts at last year's actual and carries forward; overwrite any year with "
           "your own view. If an actual is blank, the figure wasn't verified: fill it in on Key Figures.")
    _header(ws, 4, ["", f"{pri_p} A", f"{cur_p} A", *years], [34, 14, 14, 13, 13, 13, 13, 13])

    ws.cell(row=5, column=1, value="Drivers").font = font(bold=True)
    ws.cell(row=5, column=1).fill = F_SECTION
    rev_c, rev_b = _kf("revenue"), _kf("revenue", "B")
    hist = {
        9: f'=IF(OR({_kf("operating_cash_flow")}="",{rev_c}=""),"n/a",IFERROR({_kf("operating_cash_flow")}/{rev_c},"n/a"))',
        10: f'=IF(OR({_kf("capex")}="",{rev_c}=""),"n/a",IFERROR(ABS({_kf("capex")})/{rev_c},"n/a"))',
    }
    for row, label, formula, fmt in P_ASSUMPTIONS:
        ws.cell(row=row, column=1, value=label).font = font()
        c = ws.cell(row=row, column=3, value=formula or hist[row])
        c.font, c.number_format = font(GREEN), fmt
        for j, col in enumerate(PROJ_COLS):
            prev = "C" if j == 0 else PROJ_COLS[j - 1]
            f = f"=IF(ISNUMBER({prev}{row}),{prev}{row},0)"
            cell = ws[f"{col}{row}"]
            cell.value, cell.font, cell.number_format, cell.fill = f, font(), fmt, F_YELLOW
    ws["D6"].comment = Comment("Defaults to last year's actual growth (0% if unavailable). Overwrite with your view.",
                               "FinLens")

    ws.cell(row=12, column=1, value="Projections").font = font(bold=True)
    ws.cell(row=12, column=1).fill = F_SECTION
    labels = {"revenue": "Revenue", "operating_income": "Operating income", "net_income": "Net income",
              "operating_cash_flow": "Operating cash flow", "capex": "Capital expenditure", "fcf": "Free cash flow"}
    driver = {"operating_income": 7, "net_income": 8, "operating_cash_flow": 9, "capex": 10}
    for key, row in P_LINES.items():
        ws.cell(row=row, column=1, value=labels[key]).font = font(bold=key in ("revenue", "fcf"))
        for col, src in (("B", "B"), ("C", "C")):
            if key == "fcf":
                f = f'=IF(AND(ISNUMBER({col}16),ISNUMBER({col}17)),{col}16-{col}17,"n/a")'
                fc = BLACK
            elif key == "capex":
                f = f'=IF({_kf("capex", src)}="","",ABS({_kf("capex", src)}))'
                fc = GREEN
            else:
                f = f'=IF({_kf(key, src)}="","",{_kf(key, src)})'
                fc = GREEN
            c = ws[f"{col}{row}"]
            c.value, c.font, c.number_format = f, font(fc), NUM
        for j, col in enumerate(PROJ_COLS):
            prev = "C" if j == 0 else PROJ_COLS[j - 1]
            if key == "revenue":
                f = f"=N({prev}13)*(1+{col}6)"
            elif key == "fcf":
                f = f"={col}16-{col}17"
            else:
                f = f"={col}13*{col}{driver[key]}"
            c = ws[f"{col}{row}"]
            c.value, c.font, c.number_format = f, font(bold=key in ("revenue", "fcf")), NUM
    for col in ["A", "B", "C", *PROJ_COLS]:
        ws[f"{col}18"].border = THIN_TOP
    ws.freeze_panes = "B5"


# --------------------------------------------------------------------------
def _dcf(ws, unit_label: str, cur_p: str) -> None:
    years = _year_labels(cur_p)
    _title(ws, f"Discounted cash flow ({unit_label})",
           "Simple DCF on projected free cash flow (operating cash flow − capex). Yellow inputs are PLACEHOLDERS: "
           "set your own. Not investment advice.")
    ws.column_dimensions["A"].width = 38
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 14
    inputs = [(4, "Discount rate (WACC)", 0.12, PCT, "Placeholder: set your own cost of capital."),
              (5, "Terminal growth rate", 0.04, PCT, "Placeholder: long-run nominal growth, must be below WACC."),
              (6, f"Net debt ({unit_label})", 0, NUM, "Enter borrowings minus cash from the balance sheet/notes "
                                                     "(negative if net cash). Placeholder 0.")]
    for row, label, val, fmt, note in inputs:
        ws.cell(row=row, column=1, value=label).font = font()
        c = ws.cell(row=row, column=2, value=val)
        c.font, c.fill, c.number_format = font(BLUE), F_YELLOW, fmt
        c.comment = Comment(note, "FinLens")

    _header(ws, 8, ["", "", "", *years])
    ws.cell(row=9, column=1, value="Period").font = font()
    ws.cell(row=10, column=1, value="Free cash flow").font = font()
    ws.cell(row=11, column=1, value="Discount factor").font = font()
    ws.cell(row=12, column=1, value="Present value").font = font(bold=True)
    for j, col in enumerate(PROJ_COLS):
        ws[f"{col}9"] = j + 1
        ws[f"{col}9"].font = font(BLUE)
        ws[f"{col}10"] = f"=Projections!{col}18"
        ws[f"{col}10"].font, ws[f"{col}10"].number_format = font(GREEN), NUM
        ws[f"{col}11"] = f"=1/(1+$B$4)^{col}9"
        ws[f"{col}11"].font, ws[f"{col}11"].number_format = font(), "0.000"
        ws[f"{col}12"] = f"={col}10*{col}11"
        ws[f"{col}12"].font, ws[f"{col}12"].number_format = font(bold=True), NUM

    out = [(14, "Sum of PV of free cash flows", "=SUM(D12:H12)"),
           (15, "Terminal value (Gordon growth)", '=IF($B$4>$B$5,H10*(1+$B$5)/($B$4-$B$5),"WACC must exceed g")'),
           (16, "PV of terminal value", '=IFERROR(B15*H11,"n/a")'),
           (17, "Enterprise value", '=IFERROR(B14+B16,"n/a")'),
           (18, "Equity value (EV − net debt)", '=IFERROR(B17-B6,"n/a")'),
           (19, "Terminal value share of EV", '=IFERROR(B16/B17,"n/a")')]
    for row, label, f in out:
        ws.cell(row=row, column=1, value=label).font = font(bold=row in (17, 18))
        c = ws.cell(row=row, column=2, value=f)
        c.font = font(bold=row in (17, 18))
        c.number_format = PCT if row == 19 else NUM
    ws["B17"].border = THIN_TOP


# --------------------------------------------------------------------------
def _statement(ws, s: dict) -> None:
    unit_label = _unit_label(s.get("currency", ""), s.get("unit", "units"))
    _title(ws, f"Consolidated {s['title'].lower()} ({unit_label}, as transcribed)",
           "Every value was checked against the report page. Red = not found on the statement pages: check before use.")
    _header(ws, 4, ["Line item", s.get("prior_period") or "Prior", s.get("current_period") or "Current",
                    "Page", "Check"], [52, 16, 16, 9, 24])
    r = 5
    for ln in s["lines"]:
        kind = ln.get("kind", "item")
        a = ws.cell(row=r, column=1, value=ln["label"])
        a.font = font(bold=kind != "item")
        if kind == "header":
            a.fill = F_SECTION
            r += 1
            continue
        worst = "verified"
        for col, key in ((2, "prior"), (3, "current")):
            val, status = ln.get(key), ln.get(f"{key}_status", "missing")
            if val is None:
                continue
            c = ws.cell(row=r, column=col, value=val)
            c.font, c.number_format = font(BLUE, bold=kind == "total"), NUM
            if status == "unverified":
                c.fill, worst = F_BAD, "unverified"
            elif status == "relocated" and worst == "verified":
                worst = "relocated"
        if ln.get("current") is None and ln.get("prior") is None:
            worst = "missing"
        ws.cell(row=r, column=4, value=ln.get("page")).font = font(size=9)
        _check_cell(ws.cell(row=r, column=5), worst, ln.get("page"))
        if kind == "total":
            for col in (1, 2, 3):
                ws.cell(row=r, column=col).border = THIN_TOP
        r += 1
    ws.freeze_panes = "B5"


# --------------------------------------------------------------------------
def _insights(ws, a: dict) -> None:
    _title(ws, "AI insights", "Generated from the report. Numbers marked ⚠ could not be matched to the report or to "
                              "computed ratios.")
    _header(ws, 4, ["Type", "Insight", "Pages", "Number check"], [14, 90, 12, 34])
    s = a.get("summary", {})
    items = [("Headline", s.get("headline"))] + [("Highlight", i) for i in s.get("highlights", [])] + \
            [("Concern", i) for i in s.get("concerns", [])]
    r = 5
    for kind, it in items:
        if not it:
            continue
        bad = [c["raw"] for c in it.get("checks", []) if not c["verified"]]
        ws.cell(row=r, column=1, value=kind).font = font(bold=True)
        c = ws.cell(row=r, column=2, value=it["text"])
        c.font, c.alignment = font(), Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=3, value=", ".join(map(str, it.get("pages", [])))).font = font()
        chk = ws.cell(row=r, column=4, value="✓ all numbers backed" if not bad else "⚠ not backed: " + ", ".join(bad))
        chk.font, chk.fill = font(size=9), (F_OK if not bad else F_BAD)
        r += 1

    r += 1
    ws.cell(row=r, column=1, value="Red flags").font = font(bold=True, size=12)
    r += 1
    _header(ws, r, ["Severity", "Flag (quote from the report)", "Page", "Category"])
    r += 1
    fr = a.get("flags", {})
    for f in fr.get("flags", []):
        sev = ws.cell(row=r, column=1, value=f["severity"])
        sev.font = font(bold=True)
        sev.fill = {"high": F_BAD, "medium": F_WARN}.get(f["severity"], F_SECTION)
        c = ws.cell(row=r, column=2, value=f"{f['title']}: {f['explanation']}\n“{f['quote']}”")
        c.font, c.alignment = font(), Alignment(wrap_text=True, vertical="top")
        ws.cell(row=r, column=3, value=f.get("page")).font = font()
        ws.cell(row=r, column=4, value=f["category"].replace("_", " ")).font = font(size=9)
        r += 1
    if not fr.get("flags"):
        ws.cell(row=r, column=2, value="No specific red flags found in the sections checked.").font = font()
        r += 1
    for rem in fr.get("removed", []):
        c = ws.cell(row=r, column=2, value=f"Removed by verification: {rem['title']} (claimed p. {rem['page']}): "
                                           f"{rem['reason']}")
        c.font = font("808080", italic=True, size=9)
        r += 1
