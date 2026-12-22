"""Excel and CSV import with row-level validation. Good rows are saved; bad rows go to the error report."""
import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.orm import Session

from .engine.periods import add_months, month_end
from .models import SalesRecord, SalesTransaction
from .seed.common import STATES
from .seed.taxability import CATEGORIES, NON_GOODS

MAX_ROWS = 200_000
NAME_TO_CODE = {v.lower(): k for k, v in STATES.items()} | {"washington dc": "DC", "washington d.c.": "DC"}

SUMMARY_COLUMNS = {  # header -> (field, required)
    "Reporting Period": ("period", True), "State": ("state", True), "Gross Sales": ("gross_sales", True), "Taxable Sales": ("taxable_sales", True),
    "Exempt Sales": ("exempt_sales", False), "Wholesale Sales": ("wholesale_sales", False), "Resale Sales": ("resale_sales", False),
    "Non-Taxable Sales": ("nontaxable_sales", False), "Number of Transactions": ("transactions", True), "Marketplace Sales": ("marketplace_sales", False),
    "Direct Website Sales": ("direct_sales", False), "Other Sales": ("other_sales", False), "Sales Returns and Refunds": ("returns", False),
    "Marketplace Taxable Sales": ("marketplace_taxable", False), "Marketplace Transactions": ("marketplace_transactions", False),
    "Service and Digital Sales": ("service_digital_sales", False), "Sales Tax Collected": ("tax_collected", False),
    "Marketplace Tax Collected": ("marketplace_tax_collected", False), "Sales Tax Liability": ("tax_liability", False), "Category": ("category", False),
}
TXN_COLUMNS = {
    "Transaction ID": ("transaction_id", True), "Date": ("txn_date", True), "State": ("state", True), "ZIP Code": ("zip", False), "Channel": ("channel", True),
    "Sale Type": ("sale_type", True), "Category": ("category", True), "Amount": ("amount", True), "Refund": ("refund", False), "Tax Collected": ("tax_collected", False),
}
CHANNELS = {"direct", "marketplace", "other"}
SALE_TYPES = {"taxable", "exempt", "wholesale", "resale", "nontaxable"}
OPTIONAL_NULL = {"marketplace_taxable", "marketplace_transactions", "service_digital_sales", "tax_collected", "marketplace_tax_collected", "tax_liability"}
COUNTS = {"transactions", "marketplace_transactions"}


class Bad(ValueError):
    pass


def norm(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


def read_table(filename: str, data: bytes) -> tuple[list[str], list[tuple[int, list]]]:
    if filename.lower().endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
        rows = [(i, r) for i, r in enumerate(csv.reader(io.StringIO(text)), 1)]
    elif filename.lower().endswith((".xlsx", ".xlsm")):
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as e:
            raise Bad("The file could not be opened as an Excel workbook.") from e
        ws = wb["Data"] if "Data" in wb.sheetnames else wb.worksheets[0]
        rows = []
        for i, r in enumerate(ws.iter_rows(values_only=True), 1):
            rows.append((i, list(r)))
            if len(rows) > MAX_ROWS + 1:
                break
    else:
        raise Bad("Upload an .xlsx or .csv file.")
    rows = [(i, r) for i, r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        raise Bad("The file is empty.")
    if len(rows) > MAX_ROWS + 1:
        raise Bad(f"The file has more than {MAX_ROWS:,} rows. Split it and upload each part.")
    return [str(c or "").strip() for c in rows[0][1]], rows[1:]


def detect_kind(headers: list[str]) -> str:
    return "transactions" if norm("Transaction ID") in {norm(h) for h in headers} else "summary"


def parse_state(v) -> str:
    s = str(v or "").strip()
    if not s:
        raise Bad("State is missing")
    code = s.upper() if s.upper() in STATES else NAME_TO_CODE.get(s.lower())
    if not code:
        raise Bad(f"'{s}' is not a US state")
    return code


def parse_money(v, label: str) -> Decimal | None:
    if v in (None, ""):
        return None
    s = str(v).replace("$", "").replace(",", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise Bad(f"{label} '{v}' is not a number") from None
    if not d.is_finite() or abs(d) >= Decimal(10) ** 13:
        raise Bad(f"{label} '{v}' is not a valid amount")
    if d < 0:
        raise Bad(f"{label} is negative. Enter refunds as a positive amount in the refunds column")
    return d.quantize(Decimal("0.01"))


def parse_count(v, label: str) -> int | None:
    d = parse_money(v, label)
    if d is None:
        return None
    if d != d.to_integral_value() or d > 2_000_000_000:
        raise Bad(f"{label} '{v}' is not a valid whole number")
    return int(d)


def parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    for f in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%b %d, %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise Bad(f"Date '{s}' is not valid" if s else "Date is missing")


def parse_period(v) -> tuple[str, date, date]:
    """Accepts 2026-03, March 2026, 03/2026, 2026-Q1, Q1 2026, 2026, or an Excel date in the month."""
    if isinstance(v, (datetime, date)):
        return "month", date(v.year, v.month, 1), month_end(date(v.year, v.month, 1))
    s = str(v or "").strip()
    if not s:
        raise Bad("Reporting period is missing")
    if m := re.fullmatch(r"(20\d\d)(?:\.0)?", s):
        y = int(m[1])
        return "year", date(y, 1, 1), date(y, 12, 31)
    m = re.fullmatch(r"(20\d\d)[\s-]*Q([1-4])", s, re.I)
    q = re.fullmatch(r"Q([1-4])[\s-]*(20\d\d)", s, re.I)
    if m or q:
        y, n = (int(m[1]), int(m[2])) if m else (int(q[2]), int(q[1]))
        st = date(y, 3 * n - 2, 1)
        return "quarter", st, month_end(add_months(st, 2))
    for f in ("%Y-%m", "%m/%Y", "%b %Y", "%B %Y", "%b-%Y", "%Y-%m-%d", "%b-%y"):
        try:
            d = datetime.strptime(s, f).date().replace(day=1)
            return "month", d, month_end(d)
        except ValueError:
            pass
    raise Bad(f"Reporting period '{s}' is not recognised. Use 2026-03, 2026-Q1 or 2026")


def parse_category(v, required: bool) -> str | None:
    s = str(v or "").strip()
    if not s:
        if required:
            raise Bad("Sales category is missing")
        return None
    for code, label in CATEGORIES.items():
        if norm(s) in (norm(code), norm(label)):
            return code
    raise Bad(f"Category '{s}' is not on the list")


def check_record(f: dict) -> list[str]:
    """Consistency checks shared by manual entry and upload. Raises Bad for errors and returns warnings."""
    g = f["gross_sales"]
    if f["taxable_sales"] > g:
        raise Bad("Taxable sales are higher than gross sales")
    if f["marketplace_sales"] > g:
        raise Bad("Marketplace sales are higher than gross sales")
    if f["wholesale_sales"] + f["resale_sales"] > g:
        raise Bad("Wholesale plus resale sales are higher than gross sales")
    if f.get("marketplace_taxable") is not None and f["marketplace_taxable"] > min(f["marketplace_sales"], f["taxable_sales"]):
        raise Bad("Marketplace taxable sales are higher than marketplace or taxable sales")
    if f.get("service_digital_sales") is not None and f["service_digital_sales"] > g:
        raise Bad("Service and digital sales are higher than gross sales")
    if f.get("marketplace_transactions") is not None and f["marketplace_transactions"] > f["transactions"]:
        raise Bad("Marketplace transactions are higher than total transactions")
    if f["transactions"] == 0 and g > 0:
        raise Bad("Number of transactions is zero but there are sales")
    if f["transactions"] > 0 and g == 0:
        raise Bad("There are transactions but no gross sales")
    warn = []
    parts = f["taxable_sales"] + f["exempt_sales"] + f["wholesale_sales"] + f["resale_sales"] + f["nontaxable_sales"]
    if abs(parts - g) > 1:
        warn.append(f"Taxable, exempt, wholesale, resale and non-taxable sales add up to {parts:,.2f}, not gross sales of {g:,.2f}")
    channels = f["marketplace_sales"] + f["direct_sales"] + f["other_sales"]
    if channels > g + 1 or (f["direct_sales"] + f["other_sales"] and channels < g - 1):
        warn.append(f"Marketplace, direct and other sales add up to {channels:,.2f}, not gross sales of {g:,.2f}")
    return warn


def overlap(db: Session, company_id: int, state: str, start: date, end: date, ignore: int | None = None) -> SalesRecord | None:
    q = select(SalesRecord).where(SalesRecord.company_id == company_id, SalesRecord.state == state, SalesRecord.period_start <= end, SalesRecord.period_end >= start)
    if ignore:
        q = q.where(SalesRecord.id != ignore)
    return db.scalar(q.limit(1))


def _map(headers: list[str], columns: dict) -> dict[int, tuple[str, str]]:
    known = {norm(k): (v[0], k) for k, v in columns.items()}
    found = {i: known[norm(h)] for i, h in enumerate(headers) if norm(h) in known}
    have = {f for f, _ in found.values()}
    missing = [k for k, (f, req) in columns.items() if req and f not in have]
    if missing:
        raise Bad("Missing columns: " + ", ".join(missing) + ". Download the template for the expected layout.")
    if len(have) != len(found):
        raise Bad("A column appears twice in the file.")
    return found


def import_summary(db: Session, company_id: int, batch_id: int, headers, rows, replace: bool) -> tuple[int, list[dict]]:
    cols, ok, errors, seen = _map(headers, SUMMARY_COLUMNS), 0, [], {}
    for n, raw in rows:
        cell = {cols[i][0]: v for i, v in enumerate(raw) if i in cols}
        try:
            state = parse_state(cell.get("state"))
            kind, start, end = parse_period(cell.get("period"))
            if start > date.today():
                raise Bad("Reporting period is in the future")
            f = {}
            for label, (field, _) in SUMMARY_COLUMNS.items():
                if field in ("period", "state", "category"):
                    continue
                val = (parse_count if field in COUNTS else parse_money)(cell.get(field), label)
                if val is None and field in ("gross_sales", "taxable_sales", "transactions"):
                    raise Bad(f"{label} is missing")
                f[field] = val if val is not None or field in OPTIONAL_NULL else (0 if field in COUNTS else Decimal(0))
            f["category"] = parse_category(cell.get("category"), False)
            warnings = check_record(f)
            for (s2, a, b), line in seen.items():
                if s2 == state and a <= end and b >= start:
                    raise Bad(f"Duplicate: overlaps row {line} for the same state")
            old = overlap(db, company_id, state, start, end)
            if old:
                if not replace or (old.period_start, old.period_end) != (start, end):
                    raise Bad(f"Sales for {state} from {old.period_start} to {old.period_end} already exist")
                db.delete(old)
                db.flush()
            db.add(SalesRecord(company_id=company_id, batch_id=batch_id, state=state, period_type=kind, period_start=start, period_end=end, source="upload", **f))
            db.flush()
            seen[(state, start, end)] = n
            ok += 1
            errors += [{"row": n, "level": "warning", "message": w, "data": _show(raw)} for w in warnings]
        except Bad as e:
            errors.append({"row": n, "level": "error", "message": str(e), "data": _show(raw)})
    return ok, errors


def _show(raw) -> str:
    return " | ".join("" if c is None else str(c)[:40] for c in raw[:12])


def import_transactions(db: Session, company_id: int, batch_id: int, headers, rows) -> tuple[int, list[dict]]:
    cols, errors, good, seen = _map(headers, TXN_COLUMNS), [], [], {}
    existing = set(db.scalars(select(SalesTransaction.transaction_id).where(SalesTransaction.company_id == company_id)))
    blocked: dict[tuple[str, date], SalesRecord | None] = {}
    for n, raw in rows:
        cell = {cols[i][0]: v for i, v in enumerate(raw) if i in cols}
        try:
            tid = str(cell.get("transaction_id") or "").strip()
            if not tid:
                raise Bad("Transaction ID is missing")
            if len(tid) > 120:
                raise Bad("Transaction ID is longer than 120 characters")
            if tid in seen:
                raise Bad(f"Duplicate transaction: same ID as row {seen[tid]}")
            if tid in existing:
                raise Bad("Duplicate transaction: this ID was imported before")
            when = parse_date(cell.get("txn_date"))
            if when > date.today() or when.year < 2015:
                raise Bad(f"Date {when} is outside the expected range")
            state = parse_state(cell.get("state"))
            z = re.sub(r"\.0$", "", str(cell.get("zip") or "").strip())
            if z:
                z = z.zfill(5) if z.isdigit() and len(z) in (3, 4) else z
                if not re.fullmatch(r"\d{5}(-\d{4})?", z):
                    raise Bad(f"ZIP code '{z}' is not valid")
            channel, sale_type = (str(cell.get(k) or "").strip().lower().replace("-", "") for k in ("channel", "sale_type"))
            if channel not in CHANNELS:
                raise Bad(f"Channel '{channel}' must be direct, marketplace or other")
            if sale_type not in SALE_TYPES:
                raise Bad(f"Sale type '{sale_type}' must be taxable, exempt, wholesale, resale or non-taxable")
            category = parse_category(cell.get("category"), True)
            amount = parse_money(cell.get("amount"), "Amount")
            if not amount:
                raise Bad("Amount is missing or zero")
            m = when.replace(day=1)
            if (state, m) not in blocked:
                old = overlap(db, company_id, state, m, month_end(m))
                blocked[(state, m)] = old if old and old.source != "transactions" else None
            if blocked[(state, m)]:
                raise Bad(f"{state} already has summary sales covering {m:%B %Y}. Delete them first so sales are not counted twice")
            good.append(SalesTransaction(company_id=company_id, batch_id=batch_id, transaction_id=tid, txn_date=when, state=state, zip=z or None, channel=channel, sale_type=sale_type,
                                         category=category, amount=amount, refund=parse_money(cell.get("refund"), "Refund") or Decimal(0),
                                         tax_collected=parse_money(cell.get("tax_collected"), "Tax collected") or Decimal(0)))
            seen[tid] = n
        except Bad as e:
            errors.append({"row": n, "level": "error", "message": str(e), "data": _show(raw)})
    db.add_all(good)
    db.flush()
    for state, m in {(t.state, t.txn_date.replace(day=1)) for t in good}:
        rebuild_month(db, company_id, state, m)
    return len(good), errors


def rebuild_month(db: Session, company_id: int, state: str, m: date) -> None:
    """Monthly totals derived from imported transactions."""
    end = month_end(m)
    txns = list(db.scalars(select(SalesTransaction).where(SalesTransaction.company_id == company_id, SalesTransaction.state == state,
                                                         SalesTransaction.txn_date.between(m, end))))
    old = db.scalar(select(SalesRecord).where(SalesRecord.company_id == company_id, SalesRecord.state == state, SalesRecord.period_start == m, SalesRecord.period_end == end))
    if old:
        db.delete(old)
        db.flush()
    if not txns:
        return
    total = lambda f: sum((t.amount for t in txns if f(t)), Decimal(0))
    cats = {t.category for t in txns}
    db.add(SalesRecord(
        company_id=company_id, state=state, period_type="month", period_start=m, period_end=end, source="transactions", gross_sales=total(lambda t: True),
        taxable_sales=total(lambda t: t.sale_type == "taxable"), exempt_sales=total(lambda t: t.sale_type == "exempt"), wholesale_sales=total(lambda t: t.sale_type == "wholesale"),
        resale_sales=total(lambda t: t.sale_type == "resale"), nontaxable_sales=total(lambda t: t.sale_type == "nontaxable"), transactions=len(txns),
        marketplace_sales=total(lambda t: t.channel == "marketplace"), direct_sales=total(lambda t: t.channel == "direct"), other_sales=total(lambda t: t.channel == "other"),
        marketplace_taxable=total(lambda t: t.channel == "marketplace" and t.sale_type == "taxable"), marketplace_transactions=sum(t.channel == "marketplace" for t in txns),
        service_digital_sales=total(lambda t: t.category in NON_GOODS), returns=sum((t.refund for t in txns), Decimal(0)),
        tax_collected=sum((t.tax_collected for t in txns if t.channel != "marketplace"), Decimal(0)),
        marketplace_tax_collected=sum((t.tax_collected for t in txns if t.channel == "marketplace"), Decimal(0)), category=cats.pop() if len(cats) == 1 else None))
    db.flush()


def template(kind: str) -> bytes:
    cols = SUMMARY_COLUMNS if kind == "summary" else TXN_COLUMNS
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    for i, (label, (field, req)) in enumerate(cols.items(), 1):
        c = ws.cell(1, i, label)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E5F" if req else "6B7F88")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = max(14, len(label) + 2)
        if field in ("period", "zip", "transaction_id"):
            for r in range(2, 501):
                ws.cell(r, i).number_format = "@"
    ws.freeze_panes = "A2"
    lists = wb.create_sheet("Lists")
    for i, vals in enumerate((list(STATES), list(CATEGORIES.values()), ["direct", "marketplace", "other"], ["taxable", "exempt", "wholesale", "resale", "non-taxable"]), 1):
        for r, v in enumerate(vals, 1):
            lists.cell(r, i, v)
    labels = list(cols)
    for label, col, n in (("State", "A", len(STATES)), ("Category", "B", len(CATEGORIES)), ("Channel", "C", 3), ("Sale Type", "D", 5)):
        if label in labels:
            dv = DataValidation(type="list", formula1=f"Lists!${col}$1:${col}${n}", allow_blank=True)
            ws.add_data_validation(dv)
            L = get_column_letter(labels.index(label) + 1)
            dv.add(f"{L}2:{L}5000")
    h = wb.create_sheet("Instructions")
    notes = ["Enter one row per line on the Data sheet. Dark headers are required; grey headers are optional.", "Do not rename the headers."]
    if kind == "summary":
        notes += ["Reporting Period: 2026-03 for a month, 2026-Q1 for a quarter, 2026 for a year. Monthly figures give the most exact nexus dates.",
                  "Gross Sales is everything sold into the state, marketplace sales included, before returns.",
                  "Taxable + Exempt + Wholesale + Resale + Non-Taxable should equal Gross Sales.", "Marketplace + Direct Website + Other should equal Gross Sales.",
                  "Leave optional columns empty when you do not know the figure. An empty cell means unknown; 0 means none.",
                  "Service and Digital Sales is the part of Gross Sales that is not physical goods. Several states count goods only."]
    else:
        notes += ["Each Transaction ID can be used once per company.", "Amount is before tax and must be positive. Put refunds in the Refund column.", "Monthly totals by state are built from these rows."]
    for r, t in enumerate(notes, 1):
        h.cell(r, 1, t)
    h.column_dimensions["A"].width = 130
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def error_report(errors: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Import issues"
    ws.append(["Row", "Level", "Problem", "Row contents"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for e in errors:
        ws.append([e["row"], e["level"], e["message"], ""])
        ws.cell(ws.max_row, 3).data_type = "s"
        c = ws.cell(ws.max_row, 4, e["data"])
        c.data_type = "s"  # never evaluate uploaded text as a formula
    for col, w in zip("ABCD", (8, 10, 80, 100)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
