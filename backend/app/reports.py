"""The five client reports. Each is built once as plain tables, then shown on screen, or written as PDF or Excel."""
import io
from datetime import date, datetime
from decimal import Decimal
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .engine.determination import DISCLAIMER

REPORTS = {
    "nexus": "State-wise Nexus Analysis", "registration": "Sales Tax Registration Requirements", "calendar": "Sales Tax Return Compliance Calendar",
    "liability": "Sales Tax Liability Report", "management": "Management Summary",
}
OUTCOME = {"MET": "Threshold met", "NOT_MET": "Not met", "UNCERTAIN": "Needs more detail", "NOT_APPLICABLE": "No general sales tax", "ESTABLISHED": "Identified", "REVIEW": "Review", "NONE": "None"}
CONF = {"VERIFIED": "Confirmed", "SECONDARY": "Secondary source", "UNVERIFIED": "UNVERIFIED"}


def _threshold(e: dict) -> str:
    if not e["threshold"]:
        return "None"
    s = f"{'Over ' if e['threshold_op'] == 'gt' else ''}${e['threshold']:,.0f}"
    return s + (f" {e['join'].lower()} {e['txn_threshold']} transactions" if e["txn_threshold"] else "")


def _active(states: list[dict]) -> list[dict]:
    return [s for s in states if s["totals"]["all_gross"] > 0 or s["physical"]["items"] or s["registered"] or s["registration_required"] != "NO"]


def _span(r: dict) -> str:
    return f"{_text(r['period_start'])} to {_text(r['period_end'])}"


def build(kind: str, analysis: dict, calendar: dict) -> dict:
    states, rows_cal = analysis["states"], calendar["rows"]
    active = _active(states)
    sections, notes = [], list(analysis["warnings"])

    def section(title, columns, rows, empty="Nothing to report."):
        sections.append({"title": title, "columns": columns, "rows": rows, "empty": empty})

    if kind == "nexus":
        section("All states", ["State", "Economic nexus", "Relevant sales", "Threshold", "% of threshold", "Transactions", "Period tested", "Threshold met by", "Physical nexus", "Status", "Threshold source"],
                [[s["name"], OUTCOME[s["economic"]["outcome"]], s["economic"]["relevant_sales"], _threshold(s["economic"]), f"{s['economic']['percent']}%" if s["economic"]["applicable"] else "",
                  s["economic"]["transactions"], s["economic"].get("window", ""), s["economic"]["established_on"], OUTCOME[s["physical"]["outcome"]], s["status"].capitalize(),
                  CONF[s["economic"]["rule"]["confidence"]] if s["economic"]["rule"] else ""] for s in states])
        section("How each result was reached", ["State", "Calculation"], [[s["name"], " ".join(s["economic"]["steps"])] for s in active if s["economic"]["applicable"]])
        section("Physical presence", ["State", "Presence", "Start", "End", "Result", "Implication", "Information needed"],
                [[s["name"], i["label"], i["start_date"], i["end_date"], OUTCOME.get(i["result"], "No general sales tax"), i["implication"], "; ".join(i["info_needed"])] for s in states for i in s["physical"]["items"]])
    elif kind == "registration":
        need = [s for s in states if s["registration_required"] != "NO" or s["registered"]]
        section("Registration position", ["State", "Required", "Reason", "Tax authority", "Register by", "Collect from", "Stage", "Permit number", "Certainty"],
                [[s["name"], s["registration_required"].capitalize(), " ".join(s["registration_reasons"] or s["review_points"][:1]) or "No nexus identified", s["authority"] or "UNVERIFIED", s["register_by"], s["collect_from"], s["stage"], s["permit_number"], s["certainty"]] for s in need],
                "No state requires registration on the data entered.")
        section("Recommended actions and review points", ["State", "Actions", "Review points"], [[s["name"], " ".join(s["actions"]), " ".join(s["review_points"])] for s in need if s["actions"] or s["review_points"]])
        section("Official links", ["State", "Registration", "Website"], [[s["name"], s["authority_links"]["register_url"] or "UNVERIFIED", s["authority_links"]["website"] or "UNVERIFIED"] for s in need])
    elif kind == "calendar":
        section("Returns", ["State", "Frequency", "Period", "Return due", "Payment due", "Status", "Filed on", "Confirmation", "Zero return", "Due date source"],
                [[r["name"], r["frequency"], _span(r), r["due"], r["payment_due"], r["status"], r["filed_on"], r["confirmation"], "Required" if r["zero_return"] == "YES" else "Confirm with state", CONF[r["rule"]["confidence"]] if r["rule"] else ""] for r in rows_cal],
                "No registrations with a filing frequency are recorded, so there is no calendar yet.")
        section("Registered states with missing details", ["State", "What is missing"], [[m["name"], m["reason"]] for m in calendar["missing"]])
        section("States where filing starts after registration", ["State", "Reason"], [[s["name"], " ".join(s["registration_reasons"])] for s in states if s["filing_required"] == "AFTER_REGISTRATION"])
        notes.append("Due dates move past weekends and federal holidays. State holidays are not included.")
    elif kind == "liability":
        section("Liability and payments by period", ["State", "Period", "Gross sales", "Direct taxable sales", "Exempt and other", "Marketplace sales", "Rate used", "Liability", "Tax collected", "Difference", "Credits", "Paid", "Net due", "Payment due", "Status", "Basis"],
                [[r["name"], _span(r), r["figures"]["gross"], r["figures"]["direct_taxable"], r["figures"]["exempt"], r["figures"]["marketplace"], f"{r['rate_used'] * 100:.3f}%" if r["rate_used"] is not None else "",
                  r["liability"], r["tax_collected"], r["difference"], r["credits"], r["paid"], r["net_due"], r["payment_due"], r["payment_status"], r["liability_basis"]] for r in rows_cal],
                "No registered states with a filing frequency, so no liability is calculated.")
        remarks = [[r["name"], _span(r), n] for r in rows_cal for n in r["figures"]["notes"]]
        if remarks:
            section("Data notes", ["State", "Period", "Note"], remarks)
        notes.append("Difference is tax collected less liability. Tax collected from customers is owed to the state even when it is more than the calculated liability.")
        if any("state rate only" in r["liability_basis"] for r in rows_cal):
            notes.append("Some figures use the state rate only. Record an average local rate on the registration, or upload the liability from the client's tax engine, for a complete figure.")
    elif kind == "management":
        m = analysis["summary"]
        overdue = [r for r in rows_cal if r["status"] == "Overdue"]
        pay = [r for r in rows_cal if r["payment_status"] in ("Payment Required", "Payment Overdue")]
        section("Position", ["Measure", "Result"], [
            ["States analysed", m["analyzed"]], ["Sales, last 12 months", m["total_sales"]], ["States with economic nexus", m["economic"]], ["States with physical nexus", m["physical"]],
            ["Registrations still needed", m["registration_required"]], ["Registrations completed", m["registered"]], ["States approaching nexus", m["approaching"]], ["States needing professional review", m["review"]],
            ["States with possible past liability", m["exposure"]], ["Overdue returns", len(overdue)], ["Payments outstanding", len(pay)], ["Amount outstanding", sum((r["net_due"] for r in pay), Decimal(0))]])
        section("Priority states", ["State", "Status", "Why", "Next step"],
                [[s["name"], s["status"].capitalize(), " ".join(s["registration_reasons"] or s["review_points"][:1]), " ".join(s["actions"][:2])] for s in
                 sorted((s for s in states if s["registration_required"] != "NO" and not s["registered"]), key=lambda s: (s["registration_required"] != "YES", -s["totals"]["gross"]))], "No state needs action on the data entered.")
        section("States approaching a threshold", ["State", "% of threshold", "Threshold"], [[s["name"], f"{s['alert_percent']}%", _threshold(s["economic"])] for s in sorted(states, key=lambda s: -s["alert_percent"]) if s["approaching"]])
        section("Overdue returns and payments", ["State", "Period", "Return due", "Return", "Net due", "Payment"],
                [[r["name"], _span(r), r["due"], r["status"], r["net_due"], r["payment_status"]] for r in rows_cal if r["status"] == "Overdue" or r["payment_status"] == "Payment Overdue"])
    else:
        raise KeyError(kind)
    return {"kind": kind, "title": REPORTS[kind], "company": analysis["company"]["legal_name"], "as_of": analysis["as_of"], "sections": sections, "notes": notes, "disclaimer": DISCLAIMER}


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"
    if isinstance(v, (date, datetime)):
        return f"{v:%b} {v.day}, {v.year}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


INK, TINT, RULE = colors.HexColor("#1B4B57"), colors.HexColor("#F1F5F6"), colors.HexColor("#D5DDE0")


def _fit(section: dict, width: float) -> tuple[list[float], float]:
    """Column widths that never split a word or a number, giving spare room to the longest text."""
    for size in (7, 6.5, 6, 5.5, 5):
        need, want = [], []
        for i, name in enumerate(section["columns"]):
            texts = [_text(r[i]) for r in section["rows"]]
            words = [w for t in texts for w in ([t] if len(t) <= 14 else t.split()) if not w.startswith("http")]
            pad = 9
            need.append(max([stringWidth(w, "Helvetica-Bold", size) for w in name.split()] + [stringWidth(w, "Helvetica", size) for w in words]) + pad)
            want.append(max([stringWidth(t, "Helvetica", size) for t in texts] + [0]) + pad)
        if sum(need) <= width:
            extra = [max(0.0, min(w, width) - n) for w, n in zip(want, need)]
            spare, total = width - sum(need), sum(extra)
            share = [spare * e / total for e in extra] if total else [spare / len(need)] * len(need)
            return [n + s for n, s in zip(need, share)], size
    return [width * n / sum(need) for n in need], 5


def to_pdf(rep: dict) -> bytes:
    base = getSampleStyleSheet()
    base_cell = ParagraphStyle("cell", parent=base["Normal"], fontSize=7, leading=8.6)
    base_head = ParagraphStyle("head", parent=base_cell, textColor=colors.white, fontName="Helvetica-Bold")
    base_right = ParagraphStyle("right", parent=base_cell, alignment=2)
    h1 = ParagraphStyle("h1", parent=base["Title"], fontSize=17, leading=21, alignment=0, spaceAfter=2, textColor=INK)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], fontSize=11, spaceBefore=12, spaceAfter=5, textColor=INK)
    small = ParagraphStyle("small", parent=base["Normal"], fontSize=8, leading=10.5, textColor=colors.HexColor("#4A5558"))
    width = landscape(letter)[0] - 1.1 * inch
    flow = [Paragraph(escape(rep["title"]), h1), Paragraph(f"{escape(rep['company'])}. As of {_text(rep['as_of'])}.", small)]
    for n in rep["notes"]:
        flow.append(Paragraph("Note: " + escape(n), small))
    for s in rep["sections"]:
        flow.append(Paragraph(escape(s["title"]), h2))
        if not s["rows"]:
            flow.append(Paragraph(escape(s["empty"]), small))
            continue
        widths, size = _fit(s, width)
        cell, head, right = (ParagraphStyle(f"{n}{size}", parent=p, fontSize=size, leading=size * 1.23) for n, p in (("cell", base_cell), ("head", base_head), ("right", base_right)))
        data = [[Paragraph(escape(c), head) for c in s["columns"]]]
        data += [[Paragraph(escape(_text(v)), right if isinstance(v, (Decimal, int)) else cell) for v in r] for r in s["rows"]]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), INK), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]), ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        flow.append(t)
    flow += [Spacer(1, 12), Paragraph(escape(rep["disclaimer"]), small)]

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B7679"))
        canvas.drawString(0.55 * inch, 0.35 * inch, f"{rep['title']}. Guidance only; professional review required.")
        canvas.drawRightString(landscape(letter)[0] - 0.55 * inch, 0.35 * inch, f"Page {doc.page}")

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=landscape(letter), leftMargin=0.55 * inch, rightMargin=0.55 * inch, topMargin=0.5 * inch, bottomMargin=0.6 * inch, title=rep["title"],
                      author="Sales tax compliance platform").build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def to_xlsx(rep: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "About"
    for line in [rep["title"], rep["company"], f"As of {_text(rep['as_of'])}", "", *rep["notes"], "", rep["disclaimer"]]:
        ws.append([line])
        ws.cell(ws.max_row, 1).data_type = "s"
        ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 110
    for s in rep["sections"]:
        sh = wb.create_sheet(s["title"][:31])
        sh.append(s["columns"])
        for c in sh[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B4B57"), Alignment(wrap_text=True, vertical="center")
        for r in s["rows"] or [[s["empty"]]]:
            sh.append([None] * len(r))
            for i, v in enumerate(r, 1):
                c = sh.cell(sh.max_row, i)
                if isinstance(v, str) and v.endswith("%"):
                    try:
                        c.value, c.number_format = float(v[:-1]) / 100, "0.0##%"
                        continue
                    except ValueError:
                        pass
                c.value = v
                if isinstance(v, str):
                    c.data_type = "s"  # text stays text, even when it starts with "="
                    c.alignment = Alignment(wrap_text=True, vertical="top")
                elif isinstance(v, Decimal):
                    c.number_format = "$#,##0.00;-$#,##0.00"
                elif isinstance(v, date):
                    c.number_format = "mmm d, yyyy"
        for i, name in enumerate(s["columns"], 1):
            longest = max([len(name)] + [len(_text(r[i - 1])) for r in s["rows"]])
            sh.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 11), 60)
        sh.freeze_panes = "B2"
        if s["rows"]:
            sh.auto_filter.ref = sh.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
