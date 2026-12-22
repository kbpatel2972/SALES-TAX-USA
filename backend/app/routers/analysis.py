from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..assistant import answer, ask_claude
from ..auth import audit, company_for_read, company_for_write, current_user, firm_user
from ..config import settings
from ..db import get_db
from ..engine.alerts import build_alerts
from ..engine.determination import analyze_company
from ..engine.filings import company_calendar
from ..engine.rules import RuleBook, rule_ref
from ..models import AlertAck, AnalysisSnapshot, AuditLog, Company, SalesRecord, User
from ..reports import REPORTS, build, to_pdf, to_xlsx
from ..schemas import AckIn, QuestionIn
from ..seed.common import STATES
from .companies import XLSX, columns, download

router = APIRouter(prefix="/api/companies/{company_id}", tags=["analysis"])


def _date(as_of: date | None = Query(None)) -> date:
    today = date.today()
    if as_of and not date(2018, 7, 1) <= as_of <= today:
        raise HTTPException(422, "Choose a date from July 2018 up to today.")
    return as_of or today


@router.get("/analysis")
def analysis(on: date = Depends(_date), c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    book = RuleBook(db)
    a = analyze_company(db, c, on, book=book)
    cal = company_calendar(db, c, on, book)["rows"]
    pay = [r for r in cal if r["payment_status"] in ("Payment Required", "Payment Overdue")]
    for s in a["states"]:
        mine = [r for r in cal if r["state"] == s["state"]]
        open_ = [r for r in mine if r["status"] in ("Due", "Upcoming", "Overdue")]
        s["returns_status"] = "Overdue" if any(r["status"] == "Overdue" for r in mine) else "Due" if any(r["status"] == "Due" for r in mine) else "Up to date" if mine else None
        s["next_due"] = min((r["due"] for r in open_ if r["due"]), default=None)
        owed = [r for r in pay if r["state"] == s["state"]]
        s["payment_status"] = "Payment Overdue" if any(r["payment_status"] == "Payment Overdue" for r in owed) else "Payment Required" if owed else "No Payment Due" if mine else None
        s["amount_due"] = sum(r["net_due"] for r in owed) if owed else 0
    a["summary"] |= {"returns_due": sum(r["status"] in ("Due", "Overdue") for r in cal), "overdue": sum(r["status"] == "Overdue" for r in cal), "payments_due": len(pay), "amount_due": sum(r["net_due"] for r in pay),
                     "next_deadlines": [{k: r[k] for k in ("state", "name", "period_start", "period_end", "due", "status")} for r in cal if r["status"] in ("Overdue", "Due", "Upcoming") and r["due"]][:6]}
    return a


@router.get("/analysis/{state}")
def state_detail(state: str, on: date = Depends(_date), c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    if state not in STATES:
        raise HTTPException(404, "Not found.")
    book = RuleBook(db)
    a = analyze_company(db, c, on, only=state, book=book)
    cal = company_calendar(db, c, on, book)
    sales = db.scalars(select(SalesRecord).where(SalesRecord.company_id == c.id, SalesRecord.state == state).order_by(SalesRecord.period_start))
    library = {cat: ({"value": r.value} | rule_ref(r) if (r := book.get(cat, state, on)) else None) for cat in ("ECONOMIC_NEXUS", "STATE_RATE", "SOURCING", "FILING", "PENALTY", "AUTHORITY")}
    return {"as_of": on, "state": a["states"][0], "returns": [r for r in cal["rows"] if r["state"] == state], "missing": [m["reason"] for m in cal["missing"] if m["state"] == state],
            "sales": [columns(r, "company_id") for r in sales], "rules": library, "disclaimer": a["disclaimer"]}


@router.get("/calendar")
def calendar(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return company_calendar(db, c, date.today())


@router.get("/alerts")
def alerts(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    book, today = RuleBook(db), date.today()
    return build_alerts(db, c, analyze_company(db, c, today, book=book), company_calendar(db, c, today, book), book)


@router.post("/alerts/ack", status_code=204)
def acknowledge(body: AckIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    row = db.get(AlertAck, (c.id, body.key))
    if body.acknowledged and not row:
        db.add(AlertAck(company_id=c.id, alert_key=body.key, acknowledged_by=user.email))
        audit(db, user, "alert.acknowledged", c.id, alert=body.key)
    elif not body.acknowledged and row:
        db.delete(row)
        audit(db, user, "alert.reopened", c.id, alert=body.key)
    db.commit()


# --- Compliance history ---------------------------------------------------------------------------

@router.get("/snapshots")
def snapshots(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return [columns(s, "company_id", "states") for s in db.scalars(select(AnalysisSnapshot).where(AnalysisSnapshot.company_id == c.id).order_by(AnalysisSnapshot.id.desc()))]


@router.post("/snapshots", status_code=201)
def save_snapshot(c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    a = analyze_company(db, c)
    s = AnalysisSnapshot(company_id=c.id, as_of=a["as_of"], summary=jsonable_encoder(a["summary"]), states=jsonable_encoder(a["states"]), created_by=user.email)
    db.add(s)
    audit(db, user, "analysis.saved", c.id, as_of=str(a["as_of"]))
    db.commit()
    return columns(s, "company_id", "states")


@router.get("/snapshots/{item_id}")
def get_snapshot(item_id: int, c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    s = db.get(AnalysisSnapshot, item_id)
    if not s or s.company_id != c.id:
        raise HTTPException(404, "Not found.")
    return columns(s, "company_id")


@router.get("/activity")
def activity(c: Company = Depends(company_for_read), _: User = Depends(firm_user), db: Session = Depends(get_db)):
    return [columns(x) for x in db.scalars(select(AuditLog).where(AuditLog.company_id == c.id).order_by(AuditLog.id.desc()).limit(300))]


# --- Reports and assistant ------------------------------------------------------------------------

@router.get("/reports/{kind}")
def report(kind: str, format: str = "json", c: Company = Depends(company_for_read), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if kind not in REPORTS or format not in ("json", "pdf", "xlsx"):
        raise HTTPException(404, "Not found.")
    book, today = RuleBook(db), date.today()
    rep = build(kind, analyze_company(db, c, today, book=book), company_calendar(db, c, today, book))
    if format == "json":
        return rep
    audit(db, user, "report.downloaded", c.id, report=kind, format=format)
    db.commit()
    name = f"{c.legal_name} - {rep['title']} - {today}.{format}"
    return download(to_pdf(rep), name, "application/pdf") if format == "pdf" else download(to_xlsx(rep), name, XLSX)


@router.post("/assistant")
def assistant(body: QuestionIn, c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return ask_claude(db, c, body.question) or answer(db, c, body.question) | {"claude_enabled": bool(settings.anthropic_api_key)}
