import csv
import io
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import admin_user, audit, current_user
from ..db import get_db
from ..engine.determination import REG_STATUSES
from ..engine.periods import PERIOD_LABELS
from ..engine.physical import KINDS
from ..engine.rates import calculate
from ..engine.rules import CATEGORIES as RULE_CATEGORIES
from ..engine.rules import RuleBook, add_version, sign_off
from ..models import AuditLog, LocalRate, RateFile, StateRule, User
from ..rule_values import clean
from ..schemas import ENTITY_TYPES, FREQUENCIES, RateIn, RuleIn
from ..seed.common import NO_TAX, STATES
from ..seed.taxability import CATEGORIES
from .companies import columns, read_upload

router = APIRouter(prefix="/api", tags=["library"], dependencies=[Depends(current_user)])


@router.get("/reference")
def reference():
    return {"states": STATES, "no_tax": sorted(NO_TAX), "categories": CATEGORIES, "presence_kinds": KINDS, "entity_types": ENTITY_TYPES, "frequencies": FREQUENCIES,
            "registration_statuses": REG_STATUSES, "rule_categories": RULE_CATEGORIES, "periods": PERIOD_LABELS}


@router.get("/rules")
def list_rules(category: str, state: str | None = None, history: bool = False, on: date | None = None, db: Session = Depends(get_db)):
    """Rules in force on a date, or every version ever saved when `history` is set."""
    if history:
        q = select(StateRule).where(StateRule.category == category)
        if state:
            q = q.where(StateRule.state == state)
        return [columns(r) for r in db.scalars(q.order_by(StateRule.state, StateRule.key, StateRule.version.desc()))]
    on = on or date.today()
    book = RuleBook(db, [category])
    upcoming: dict[tuple, StateRule] = {}
    for r in book.all():
        k = (r.state, r.key)
        if r.effective_from > on and (k not in upcoming or r.effective_from < upcoming[k].effective_from):
            upcoming[k] = r
    out = []
    for st, key in sorted({(r.state, r.key) for r in book.all() if state in (None, r.state)}, key=lambda k: (STATES[k[0]], k[1])):
        r, nxt = book.get(category, st, on, key), upcoming.get((st, key))
        if r:
            out.append(columns(r) | {"next": {"effective_from": nxt.effective_from, "value": nxt.value, "notes": nxt.notes} if nxt else None})
    return out


@router.get("/rules/coverage")
def coverage(db: Session = Depends(get_db)):
    """How much of the library is confirmed, by category."""
    live = (StateRule.superseded_by.is_(None), StateRule.effective_from <= date.today(), (StateRule.effective_to.is_(None)) | (StateRule.effective_to >= date.today()))
    out: dict[str, dict] = {c: {"VERIFIED": 0, "SECONDARY": 0, "UNVERIFIED": 0, "signed_off": 0} for c in RULE_CATEGORIES}
    for cat, conf, n, signed in db.execute(select(StateRule.category, StateRule.confidence, func.count(), func.count(StateRule.signed_off_by)).where(*live).group_by(StateRule.category, StateRule.confidence)):
        out[cat][conf] = n
        out[cat]["signed_off"] += signed
    return {"categories": out, "local_rates": db.scalar(select(func.count()).select_from(LocalRate)),
            "rate_files": [columns(f) for f in db.scalars(select(RateFile).distinct(RateFile.state).order_by(RateFile.state, RateFile.id.desc()))], "last_verified": db.scalar(select(func.max(StateRule.verified_on)))}


@router.post("/rules", status_code=201)
def add_rule(body: RuleIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    try:
        value = clean(body.category, body.key, body.value)
        row = add_version(db, **(body.model_dump() | {"value": value}), created_by=admin.email)
    except ValueError as e:
        db.rollback()
        raise HTTPException(422, str(e)) from None
    audit(db, admin, "rule.added", None, state=row.state, category=row.category, key=row.key, version=row.version, effective_from=str(row.effective_from))
    db.commit()
    return columns(row)


@router.post("/rules/{rule_id}/sign-off")
def sign(rule_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = db.get(StateRule, rule_id)
    if not row:
        raise HTTPException(404, "Not found.")
    sign_off(row, admin.email)
    audit(db, admin, "rule.signed_off", None, state=row.state, category=row.category, key=row.key, version=row.version)
    db.commit()
    return columns(row)


@router.post("/rates/calculate")
def rate(body: RateIn, db: Session = Depends(get_db)):
    return calculate(db, RuleBook(db, ["STATE_RATE", "SOURCING", "TAXABILITY"]), on=body.date, category=body.category, amount=body.amount, ship_from=body.ship_from.model_dump(), ship_to=body.ship_to.model_dump())


@router.get("/local-rates")
def local_rates(state: str | None = None, db: Session = Depends(get_db)):
    q = select(LocalRate).order_by(LocalRate.state, LocalRate.city, LocalRate.zip, LocalRate.kind).limit(500)
    if state:
        q = q.where(LocalRate.state == state)
    return {"count": db.scalar(select(func.count()).select_from(LocalRate).where(LocalRate.state == state if state else True)), "rows": [columns(r) for r in db.scalars(q)]}


LOCAL_COLUMNS = ["state", "zip", "city", "kind", "jurisdiction", "code", "rate_percent", "effective_from", "effective_to", "source_url", "confidence"]


@router.post("/local-rates/import", status_code=201)
def import_local_rates(file: UploadFile, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    """Load local rates from CSV. A newer rate for the same jurisdiction closes the older row; nothing is overwritten."""
    try:
        text = read_upload(file).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "Save the file as CSV UTF-8 and try again.") from None
    reader = csv.DictReader(io.StringIO(text))
    missing = set(LOCAL_COLUMNS) - set(reader.fieldnames or [])
    if missing:
        raise HTTPException(422, "Missing columns: " + ", ".join(sorted(missing)))
    index: dict[tuple, list[LocalRate]] = {}
    for r in db.scalars(select(LocalRate).where(LocalRate.file_id.is_(None))):
        index.setdefault((r.state, r.zip, (r.city or "").lower(), r.kind, r.jurisdiction), []).append(r)
    ok, errors = 0, []
    for n, row in enumerate(reader, 2):
        row = {k: (row.get(k) or "").strip() for k in LOCAL_COLUMNS}
        try:
            if row["state"] not in STATES or row["state"] in NO_TAX:
                raise ValueError("state is missing or has no sales tax")
            if row["zip"] and not (row["zip"].isdigit() and len(row["zip"]) == 5):
                raise ValueError("ZIP must be 5 digits")
            if not row["zip"] and not row["city"]:
                raise ValueError("give a ZIP or a city")
            if row["kind"] not in ("county", "city", "district", "other"):
                raise ValueError("kind must be county, city, district or other")
            if not row["jurisdiction"] or not row["source_url"].startswith(("https://", "http://")):
                raise ValueError("jurisdiction and source_url are required")
            if row["confidence"] not in ("VERIFIED", "SECONDARY", "UNVERIFIED"):
                raise ValueError("confidence must be VERIFIED, SECONDARY or UNVERIFIED")
            pct = Decimal(row["rate_percent"])
            if not 0 <= pct <= 15:
                raise ValueError("rate_percent must be between 0 and 15")
            start = date.fromisoformat(row["effective_from"])
            end = date.fromisoformat(row["effective_to"]) if row["effective_to"] else None
            if end and end < start:
                raise ValueError("effective_to is before effective_from")
            key = (row["state"], row["zip"] or None, row["city"].lower(), row["kind"], row["jurisdiction"])
            for old in index.get(key, []):
                if old.effective_from == start or (old.effective_from > start and (end is None or end >= old.effective_from)):
                    raise ValueError(f"a rate starting {old.effective_from} is already stored for this jurisdiction")
                if old.effective_from < start and (old.effective_to is None or old.effective_to >= start):
                    old.effective_to = start - timedelta(days=1)
            new = LocalRate(state=row["state"], zip=row["zip"] or None, city=row["city"] or None, kind=row["kind"], jurisdiction=row["jurisdiction"], code=row["code"] or None, rate=pct / 100, effective_from=start,
                            effective_to=end, source_url=row["source_url"], confidence=row["confidence"], verified_on=date.today() if row["confidence"] == "VERIFIED" else None)
            db.add(new)
            index.setdefault(key, []).append(new)
            ok += 1
        except (ValueError, InvalidOperation) as e:
            errors.append({"row": n, "message": str(e) if isinstance(e, ValueError) else "rate_percent is not a number"})
    audit(db, admin, "local_rates.imported", None, file=file.filename, saved=ok, rejected=len(errors))
    db.commit()
    return {"saved": ok, "rejected": len(errors), "errors": errors[:200]}


@router.get("/audit")
def audit_log(_: User = Depends(admin_user), before: int | None = None, db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(200)
    if before:
        q = q.where(AuditLog.id < before)
    return [columns(x) for x in db.scalars(q)]
