"""Filing calendar, liability estimate and reconciliation for registered states."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Company, Registration, SalesRecord, TaxReturn
from ..seed.common import STATES
from .determination import DONE
from .periods import due_dates, filing_periods, nice
from .rules import RuleBook, rule_ref

ZERO = Decimal(0)
CENT = Decimal("0.01")


def period_figures(records: list[SalesRecord], start: date, end: date, rate: Decimal | None) -> dict:
    f = {k: ZERO for k in ("gross", "taxable", "direct_taxable", "exempt", "marketplace", "returns", "collected", "marketplace_tax")}
    notes, own, own_complete, any_rows, has_collected = [], ZERO, True, False, False
    for r in records:
        if r.period_end < start or r.period_start > end:
            continue
        if r.period_start < start or r.period_end > end:
            notes.append(f"Sales for {nice(r.period_start)} to {nice(r.period_end)} span more than this filing period and were left out.")
            continue
        any_rows = True
        f["gross"] += r.gross_sales
        f["taxable"] += r.taxable_sales
        f["exempt"] += r.exempt_sales + r.nontaxable_sales + r.wholesale_sales + r.resale_sales
        f["marketplace"] += r.marketplace_sales
        f["returns"] += r.returns
        if r.tax_collected is not None:
            f["collected"] += r.tax_collected
            has_collected = True
        f["marketplace_tax"] += r.marketplace_tax_collected or ZERO
        mkt = r.marketplace_taxable
        if mkt is None:
            mkt = max(ZERO, r.marketplace_sales - max(ZERO, r.gross_sales - r.taxable_sales))
            if r.marketplace_sales > 0 and r.taxable_sales < r.gross_sales:
                notes.append("The taxable part of marketplace sales was not given, so direct taxable sales may be overstated.")
        f["direct_taxable"] += max(ZERO, r.taxable_sales - mkt)
        if r.tax_liability is None:
            own_complete = False
        else:
            own += r.tax_liability
    estimate = (f["direct_taxable"] * rate).quantize(CENT) if rate is not None else None
    return {**f, "has_sales": any_rows, "has_collected": has_collected, "own_liability": own if any_rows and own_complete else None, "estimate": estimate, "notes": sorted(set(notes))}


def reconcile(liability: Decimal | None, collected: Decimal | None, credits: Decimal, paid: Decimal, due: date | None, as_of: date, cancelled: bool, filed: bool) -> dict:
    """Tax collected from customers belongs to the state, so the amount due starts from the larger of the two."""
    if liability is None and collected is None:
        return {"net_due": None, "difference": None, "status": "Not calculated"}
    base = max(liability or ZERO, collected or ZERO)
    net = base - credits - paid
    diff = (collected - liability) if collected is not None and liability is not None else None
    if net > 0:
        status = "Payment Overdue" if due and due < as_of else "Payment Required"
    elif net < 0:
        status = "Refund Potential" if cancelled or filed else "Credit Available"
    else:
        status = "No Payment Due"
    return {"net_due": net, "difference": diff, "status": status}


def state_calendar(company: Company, reg: Registration, records: list[SalesRecord], returns: dict, book: RuleBook, as_of: date, since: date | None = None) -> tuple[list[dict], str | None]:
    if not reg.filing_frequency:
        return [], "Record the filing frequency the state assigned to build this calendar."
    start = reg.effective_date or reg.approval_date
    if not start:
        return [], "Record the effective registration date to build this calendar."
    if since:
        start = max(start, since)
    end = reg.cancelled_date or as_of
    out = []
    for p_start, p_end in filing_periods(reg.filing_frequency, _quarters(book, reg.state, as_of), start, end):
        rule = book.get("FILING", reg.state, p_end) or book.get("FILING", reg.state, as_of)
        due = due_dates(rule.value, reg.filing_frequency, p_end) if rule else {"return": None, "payment": None, "statutory": None}
        rate_rule = book.get("STATE_RATE", reg.state, p_end)
        rate = Decimal(rate_rule.value["rate"]) if rate_rule else None
        full = rate_rule is not None and rate_rule.value["uniform"]
        if rate is not None and reg.average_local_rate is not None:
            rate, full = rate + reg.average_local_rate, True
        figures = period_figures(records, p_start, p_end, rate)
        rec: TaxReturn | None = returns.get((reg.state, p_start, p_end))
        if rec and rec.liability_override is not None:
            liability, basis = rec.liability_override, "Entered from the return"
        elif figures["own_liability"] is not None:
            liability, basis = figures["own_liability"], "From uploaded sales data"
        elif figures["has_sales"] and figures["estimate"] is not None:
            liability, basis = figures["estimate"], "Estimate" + ("" if full else ", state rate only (no local tax)")
        else:
            liability, basis = None, "No sales entered for this period"
        collected = rec.tax_collected if rec and rec.tax_collected is not None else (figures["collected"] if figures["has_collected"] else None)
        credits, paid = (rec.credits, rec.paid) if rec else (ZERO, ZERO)
        filed = bool(rec and rec.filed_on)
        money = reconcile(liability, collected, credits, paid, due["payment"], as_of, reg.status == "Cancelled", filed)
        open_period = p_end >= as_of
        if filed:
            status = "Filed" if not due["return"] or rec.filed_on <= due["return"] else "Filed late"
        elif due["return"] is None:
            status = "Due date to confirm"
        elif due["return"] < as_of:
            status = "Overdue"
        elif open_period:
            status = "Upcoming"
        else:
            status = "Due"
        if open_period and money["status"] == "Payment Required":
            money["status"] = "Accruing"
        out.append({"state": reg.state, "name": STATES[reg.state], "period_start": p_start, "period_end": p_end, "frequency": reg.filing_frequency, "due": due["return"], "payment_due": due["payment"],
                    "statutory_due": due["statutory"], "status": status, "filed_on": rec.filed_on if rec else None, "confirmation": rec.confirmation if rec else None,
                    "liability": liability, "liability_basis": basis, "rate_used": rate, "tax_collected": collected, "credits": credits, "paid": paid, "paid_on": rec.paid_on if rec else None,
                    "entered_collected": rec.tax_collected if rec else None, "notes": rec.notes if rec else None,
                    "net_due": money["net_due"], "difference": money["difference"], "payment_status": money["status"], "figures": figures, "zero_return": rule.value["zero_return"] if rule else "CONFIRM",
                    "rule": rule_ref(rule), "rate_confidence": rate_rule.confidence if rate_rule else None})
    return out, None


def _quarters(book: RuleBook, st: str, on: date) -> str:
    r = book.get("FILING", st, on)
    return r.value["quarters"] if r else "CALENDAR"


def company_calendar(db: Session, company: Company, as_of: date, book: RuleBook | None = None, since: date | None = None) -> dict:
    book = book or RuleBook(db, ["FILING", "STATE_RATE"])
    regs = [r for r in db.scalars(select(Registration).where(Registration.company_id == company.id).order_by(Registration.state)) if r.status in DONE or r.status == "Cancelled"]
    returns = {(r.state, r.period_start, r.period_end): r for r in db.scalars(select(TaxReturn).where(TaxReturn.company_id == company.id))}
    sales: dict[str, list[SalesRecord]] = {}
    for r in db.scalars(select(SalesRecord).where(SalesRecord.company_id == company.id)):
        sales.setdefault(r.state, []).append(r)
    rows, missing = [], []
    for reg in regs:
        got, why = state_calendar(company, reg, sales.get(reg.state, []), returns, book, as_of, since)
        rows += got
        if why:
            missing.append({"state": reg.state, "name": STATES[reg.state], "reason": why})
    rows.sort(key=lambda r: (r["due"] or r["period_end"] + timedelta(days=30), r["state"]))
    return {"as_of": as_of, "rows": rows, "missing": missing}
