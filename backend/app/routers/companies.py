import re
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, undefer

from ..auth import audit, company_for_read, company_for_write, current_user, firm_user
from ..config import settings
from ..db import get_db
from ..engine.determination import DONE, analyze_company
from ..engine.filings import company_calendar
from ..engine.periods import filing_periods
from ..engine.rules import RuleBook
from ..importer import (Bad, detect_kind, error_report, import_summary, import_transactions, overlap, read_table, rebuild_month, template)
from ..models import Company, CompanyAccess, Document, ImportBatch, Location, Presence, Registration, SalesRecord, SalesTransaction, TaxReturn, User
from ..schemas import CompanyIn, CompanyPut, LocationIn, PresenceIn, RegistrationIn, ReturnIn, SalesIn
from ..seed.common import NO_TAX, STATES

router = APIRouter(prefix="/api", tags=["companies"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOC_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx", ".csv", ".txt"}


def columns(obj, *skip) -> dict:
    return {c.key: getattr(obj, c.key) for c in obj.__table__.columns if c.key not in skip}


def download(data: bytes, filename: str, media: str) -> Response:
    ascii_name = re.sub(r"[^A-Za-z0-9._ -]", "_", filename)
    return Response(data, media_type=media, headers={"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}",
                                                     "X-Content-Type-Options": "nosniff"})


def read_upload(file: UploadFile) -> bytes:
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    if not data:
        raise HTTPException(422, "The file is empty.")
    return data


def show_company(c: Company) -> dict:
    return columns(c) | {"presences": [columns(p, "company_id") for p in c.presences], "locations": [columns(x, "company_id") for x in c.locations]}


# --- Companies ------------------------------------------------------------------------------------

@router.get("/companies")
def list_companies(archived: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Company).where(Company.archived == archived).order_by(func.lower(Company.legal_name))
    if user.role != "admin":
        q = q.join(CompanyAccess, CompanyAccess.company_id == Company.id).where(CompanyAccess.user_id == user.id)
    book, today, out = RuleBook(db), date.today(), []
    for c in db.scalars(q):
        a = analyze_company(db, c, today, book=book)
        cal = company_calendar(db, c, today, book)["rows"]
        out.append({"id": c.id, "legal_name": c.legal_name, "dba": c.dba, "entity_type": c.entity_type, "state": c.state, "summary": a["summary"],
                    "overdue": sum(r["status"] == "Overdue" for r in cal), "next_due": min((r["due"] for r in cal if r["status"] in ("Due", "Upcoming") and r["due"]), default=None)})
    return out


@router.post("/companies", status_code=201)
def add_company(body: CompanyIn, user: User = Depends(firm_user), db: Session = Depends(get_db)):
    c = Company(**body.model_dump(exclude={"presences"}))
    c.presences = [Presence(**p.model_dump()) for p in body.presences]
    c.locations = [Location(label="Primary address", kind="office", address=c.address, city=c.city, state=c.state, zip=c.zip)]
    db.add(c)
    db.flush()
    if user.role == "staff":
        db.add(CompanyAccess(user_id=user.id, company_id=c.id))
    audit(db, user, "company.created", c.id, name=c.legal_name)
    db.commit()
    return show_company(c)


@router.get("/companies/{company_id}")
def get_company(c: Company = Depends(company_for_read)):
    return show_company(c)


@router.put("/companies/{company_id}")
def edit_company(body: CompanyPut, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    changed = [k for k, v in data.items() if getattr(c, k) != v]
    for k in changed:
        setattr(c, k, data[k])
    if changed:
        audit(db, user, "company.updated", c.id, fields=changed)
    db.commit()
    return show_company(c)


def _child(db: Session, model, item_id: int, c: Company):
    row = db.get(model, item_id)
    if not row or row.company_id != c.id:
        raise HTTPException(404, "Not found.")
    return row


@router.post("/companies/{company_id}/presences", status_code=201)
def add_presence(body: PresenceIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    p = Presence(company_id=c.id, **body.model_dump())
    db.add(p)
    audit(db, user, "presence.added", c.id, state=body.state, kind=body.kind)
    db.commit()
    return columns(p, "company_id")


@router.put("/companies/{company_id}/presences/{item_id}")
def edit_presence(item_id: int, body: PresenceIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    p = _child(db, Presence, item_id, c)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    audit(db, user, "presence.updated", c.id, state=p.state, kind=p.kind)
    db.commit()
    return columns(p, "company_id")


@router.delete("/companies/{company_id}/presences/{item_id}", status_code=204)
def drop_presence(item_id: int, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    p = _child(db, Presence, item_id, c)
    audit(db, user, "presence.removed", c.id, state=p.state, kind=p.kind, start_date=str(p.start_date))
    db.delete(p)
    db.commit()


@router.post("/companies/{company_id}/locations", status_code=201)
def add_location(body: LocationIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    x = Location(company_id=c.id, **body.model_dump())
    db.add(x)
    audit(db, user, "location.added", c.id, label=x.label, state=x.state)
    db.commit()
    return columns(x, "company_id")


@router.delete("/companies/{company_id}/locations/{item_id}", status_code=204)
def drop_location(item_id: int, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    x = _child(db, Location, item_id, c)
    audit(db, user, "location.removed", c.id, label=x.label, state=x.state)
    db.delete(x)
    db.commit()


# --- Sales ----------------------------------------------------------------------------------------

@router.get("/companies/{company_id}/sales")
def list_sales(state: str | None = None, c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    q = select(SalesRecord).where(SalesRecord.company_id == c.id).order_by(SalesRecord.period_start.desc(), SalesRecord.state)
    if state:
        q = q.where(SalesRecord.state == state)
    return [columns(r, "company_id") for r in db.scalars(q)]


def _save_sales(db: Session, c: Company, body: SalesIn, row: SalesRecord | None) -> SalesRecord:
    db.scalar(select(Company.id).where(Company.id == c.id).with_for_update())
    clash = overlap(db, c.id, body.state, body.period_start, body.period_end, row.id if row else None)
    if clash:
        raise HTTPException(409, f"Sales for {STATES[body.state]} from {clash.period_start} to {clash.period_end} already exist. Edit that row instead.")
    row = row or SalesRecord(company_id=c.id, source="manual")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    row.period_end = body.period_end
    db.add(row)
    db.flush()
    return row


@router.post("/companies/{company_id}/sales", status_code=201)
def add_sales(body: SalesIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    r = _save_sales(db, c, body, None)
    audit(db, user, "sales.added", c.id, state=r.state, period=f"{r.period_start} to {r.period_end}", gross=str(r.gross_sales))
    db.commit()
    return columns(r, "company_id")


def _manual_only(r: SalesRecord) -> None:
    if r.source == "transactions":
        raise HTTPException(409, "This month is built from imported transactions. Remove the import instead.")


@router.put("/companies/{company_id}/sales/{item_id}")
def edit_sales(item_id: int, body: SalesIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    r = _child(db, SalesRecord, item_id, c)
    _manual_only(r)
    before = str(r.gross_sales)
    r = _save_sales(db, c, body, r)
    audit(db, user, "sales.updated", c.id, state=r.state, period=f"{r.period_start} to {r.period_end}", gross_before=before, gross=str(r.gross_sales))
    db.commit()
    return columns(r, "company_id")


@router.delete("/companies/{company_id}/sales/{item_id}", status_code=204)
def drop_sales(item_id: int, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    r = _child(db, SalesRecord, item_id, c)
    _manual_only(r)
    audit(db, user, "sales.removed", c.id, state=r.state, period=f"{r.period_start} to {r.period_end}", gross=str(r.gross_sales))
    db.delete(r)
    db.commit()


@router.get("/import-template/{kind}")
def get_template(kind: str, _: User = Depends(current_user)):
    if kind not in ("summary", "transactions"):
        raise HTTPException(404, "Not found.")
    return download(template(kind), f"sales-{kind}-template.xlsx", XLSX)


def _batch(b: ImportBatch) -> dict:
    return columns(b, "company_id", "errors") | {"errors": b.errors[:200], "issues": len(b.errors)}


@router.get("/companies/{company_id}/imports")
def list_imports(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return [_batch(b) for b in db.scalars(select(ImportBatch).where(ImportBatch.company_id == c.id).order_by(ImportBatch.id.desc()).limit(100))]


@router.post("/companies/{company_id}/imports", status_code=201)
def upload_sales(file: UploadFile, replace: bool = Form(False), c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    data = read_upload(file)
    name = (file.filename or "upload")[:300]
    db.scalar(select(Company.id).where(Company.id == c.id).with_for_update())  # one import at a time per company
    try:
        headers, rows = read_table(name, data)
        kind = detect_kind(headers)
        batch = ImportBatch(company_id=c.id, filename=name, kind=kind, created_by=user.id)
        db.add(batch)
        db.flush()
        if kind == "transactions":
            ok, errors = import_transactions(db, c.id, batch.id, headers, rows)
        else:
            ok, errors = import_summary(db, c.id, batch.id, headers, rows, replace)
    except Bad as e:
        db.rollback()
        raise HTTPException(422, str(e)) from None
    batch.rows_ok, batch.rows_error, batch.errors = ok, sum(e["level"] == "error" for e in errors), errors
    audit(db, user, "sales.imported", c.id, file=name, kind=kind, saved=ok, rejected=batch.rows_error)
    db.commit()
    return _batch(batch)


@router.get("/companies/{company_id}/imports/{item_id}/errors")
def import_errors(item_id: int, c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    b = _child(db, ImportBatch, item_id, c)
    return download(error_report(b.errors), f"import-{b.id}-issues.xlsx", XLSX)


@router.delete("/companies/{company_id}/imports/{item_id}", status_code=204)
def undo_import(item_id: int, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    b = _child(db, ImportBatch, item_id, c)
    months = {(s, d.replace(day=1)) for s, d in db.execute(select(SalesTransaction.state, SalesTransaction.txn_date).where(SalesTransaction.batch_id == b.id).distinct())}
    db.execute(delete(SalesTransaction).where(SalesTransaction.batch_id == b.id))
    for st, m in months:
        rebuild_month(db, c.id, st, m)
    db.execute(delete(SalesRecord).where(SalesRecord.batch_id == b.id))
    audit(db, user, "sales.import_removed", c.id, file=b.filename, rows=b.rows_ok)
    db.delete(b)
    db.commit()


# --- Registrations and documents ------------------------------------------------------------------

@router.get("/companies/{company_id}/registrations")
def list_registrations(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return [columns(r, "company_id") for r in db.scalars(select(Registration).where(Registration.company_id == c.id).order_by(Registration.state))]


@router.put("/companies/{company_id}/registrations/{state}")
def save_registration(state: str, body: RegistrationIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    if state not in STATES:
        raise HTTPException(404, "Not found.")
    if state in NO_TAX and body.status not in ("Not Started", "Cancelled"):
        raise HTTPException(422, f"{STATES[state]} has no general sales tax, so there is no sales tax registration.")
    if body.status in DONE and not body.effective_date:
        raise HTTPException(422, "Enter the effective registration date.")
    if body.status == "Active" and not body.permit_number:
        raise HTTPException(422, "Enter the permit number before marking the registration active.")
    if body.collection_started and not body.permit_number:
        raise HTTPException(422, "Collection cannot start before a permit number is recorded.")
    if body.collection_started and body.effective_date and body.collection_started < body.effective_date:
        raise HTTPException(422, "Collection cannot start before the effective registration date.")
    if body.status == "Cancelled" and not body.cancelled_date:
        raise HTTPException(422, "Enter the cancellation date.")
    r = db.scalar(select(Registration).where(Registration.company_id == c.id, Registration.state == state)) or Registration(company_id=c.id, state=state)
    before = {"status": r.status, "frequency": r.filing_frequency}
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.add(r)
    audit(db, user, "registration.saved", c.id, state=state, status_before=before["status"], status=r.status)
    if before["frequency"] and r.filing_frequency and before["frequency"] != r.filing_frequency:
        audit(db, user, "registration.frequency_changed", c.id, state=state, before=before["frequency"], after=r.filing_frequency)
    db.commit()
    return columns(r, "company_id")


@router.get("/companies/{company_id}/documents")
def list_documents(c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    return [columns(d, "company_id", "content") for d in db.scalars(select(Document).where(Document.company_id == c.id).order_by(Document.id.desc()))]


@router.post("/companies/{company_id}/documents", status_code=201)
def add_document(file: UploadFile, state: str = Form(""), c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    if state and state not in STATES:
        raise HTTPException(422, "State is not on the list.")
    name = re.sub(r"[\x00-\x1f/\\]", "_", file.filename or "document")[:300]
    if not any(name.lower().endswith(t) for t in DOC_TYPES):
        raise HTTPException(422, "Upload a PDF, image, Word, Excel, CSV or text file.")
    data = read_upload(file)
    d = Document(company_id=c.id, state=state or None, filename=name, size=len(data), content=data, uploaded_by=user.email)
    db.add(d)
    audit(db, user, "document.uploaded", c.id, file=name, state=state or None)
    db.commit()
    return columns(d, "company_id", "content")


@router.get("/companies/{company_id}/documents/{item_id}")
def get_document(item_id: int, c: Company = Depends(company_for_read), db: Session = Depends(get_db)):
    d = db.scalar(select(Document).options(undefer(Document.content)).where(Document.id == item_id, Document.company_id == c.id))
    if not d:
        raise HTTPException(404, "Not found.")
    return download(d.content, d.filename, "application/octet-stream")


@router.delete("/companies/{company_id}/documents/{item_id}", status_code=204)
def drop_document(item_id: int, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    d = _child(db, Document, item_id, c)
    audit(db, user, "document.removed", c.id, file=d.filename)
    db.delete(d)
    db.commit()


# --- Returns and payments -------------------------------------------------------------------------

@router.put("/companies/{company_id}/returns")
def save_return(body: ReturnIn, c: Company = Depends(company_for_write), user: User = Depends(firm_user), db: Session = Depends(get_db)):
    reg = db.scalar(select(Registration).where(Registration.company_id == c.id, Registration.state == body.state))
    if not reg or not reg.filing_frequency:
        raise HTTPException(422, "Record the registration and its filing frequency first.")
    rule = RuleBook(db, ["FILING"]).get("FILING", body.state, date.today())
    quarters = rule.value["quarters"] if rule else "CALENDAR"
    if (body.period_start, body.period_end) not in filing_periods(reg.filing_frequency, quarters, body.period_start, body.period_end):
        raise HTTPException(422, "These dates are not a filing period for the recorded frequency.")
    today = date.today()
    if body.filed_on and (body.filed_on > today or body.filed_on < body.period_start):
        raise HTTPException(422, "The filing date cannot be before the period starts or in the future.")
    if body.paid and not body.paid_on:
        raise HTTPException(422, "Enter the payment date.")
    r = db.scalar(select(TaxReturn).where(TaxReturn.company_id == c.id, TaxReturn.state == body.state, TaxReturn.period_start == body.period_start, TaxReturn.period_end == body.period_end))
    r = r or TaxReturn(company_id=c.id)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.add(r)
    audit(db, user, "return.saved", c.id, state=r.state, period=f"{r.period_start} to {r.period_end}", filed_on=str(r.filed_on) if r.filed_on else None, paid=str(r.paid))
    db.commit()
    return columns(r, "company_id")
