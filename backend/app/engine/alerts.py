from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AlertAck, AuditLog, Company
from .periods import nice
from .rules import RuleBook

LABELS = {"ECONOMIC_NEXUS": "Nexus rule", "STATE_RATE": "State tax rate", "FILING": "Filing rule", "SOURCING": "Sourcing rule", "TAXABILITY": "Taxability rule"}


def build_alerts(db: Session, company: Company, analysis: dict, calendar: dict, book: RuleBook) -> list[dict]:
    today: date = analysis["as_of"]
    out: list[dict] = []

    def add(key, level, kind, state, title, detail, when=None):
        out.append({"key": key, "level": level, "kind": kind, "state": state, "title": title, "detail": detail, "date": when})

    levels = sorted(company.alert_levels or [50, 75, 90, 100])
    for s in analysis["states"]:
        st, name, econ = s["state"], s["name"], s["economic"]
        if s["registration_required"] == "YES" and not s["registered"]:
            add(f"reg:{st}", "critical", "Registration required", st, f"Register in {name}", " ".join(s["registration_reasons"]), s["register_by"])
            if s["register_by"] and today <= s["register_by"] <= today + timedelta(days=45):
                add(f"regdue:{st}:{s['register_by']}", "serious", "Registration deadline approaching", st, f"{name} registration date is {nice(s['register_by'])}", "Apply early enough to have the permit in hand.", s["register_by"])
            if s["collect_from"] and s["collect_from"] >= today - timedelta(days=30):
                add(f"collect:{st}:{s['collect_from']}", "warning", "Collection start", st, f"{name} collection starts {nice(s['collect_from'])}", s["collection_text"], s["collect_from"])
        if econ["established_on"] and econ["established_on"] >= today - timedelta(days=90):
            add(f"new:{st}:{econ['established_on']}", "serious", "New nexus", st, f"New economic nexus in {name}", f"Threshold met by {nice(econ['established_on'])}.", econ["established_on"])
        if econ["applicable"] and econ["outcome"] != "MET":
            passed = [x for x in levels if s["alert_percent"] >= x]
            if passed:
                src = econ["upcoming"] if econ.get("upcoming") and econ["upcoming"]["percent"] >= econ["percent"] else econ
                over = s["alert_percent"] >= 100
                add(f"near:{st}:{passed[-1]}:{src['window']}", "serious" if s["alert_percent"] >= 90 else "warning", "Threshold exceeded" if over else "Approaching nexus", st,
                    f"{name} is at {s['alert_percent']}% of its threshold", f"Passed the {passed[-1]}% alert level ({src['window']}).")
    soon = today + timedelta(days=30)
    for r in calendar["rows"]:
        tag = f"{r['state']}:{r['period_end']}"
        span = f"{nice(r['period_start'])} to {nice(r['period_end'])}"
        if r["status"] == "Overdue":
            add(f"late:{tag}", "critical", "Late return", r["state"], f"{r['name']} return is overdue", f"Period {span} was due {nice(r['due'])}.", r["due"])
        elif r["status"] == "Due" and r["due"] <= soon:
            add(f"due:{tag}", "warning", "Return due", r["state"], f"{r['name']} return due {nice(r['due'])}", f"Period {span}.", r["due"])
        if r["payment_status"] == "Payment Overdue":
            add(f"paylate:{tag}", "critical", "Late payment", r["state"], f"{r['name']} payment is overdue", f"${r['net_due']:,.2f} for {span}.", r["payment_due"])
        elif r["payment_status"] == "Payment Required" and r["payment_due"] and r["payment_due"] <= soon:
            add(f"pay:{tag}", "warning", "Payment due", r["state"], f"{r['name']} payment due {nice(r['payment_due'])}", f"${r['net_due']:,.2f} for {span}.", r["payment_due"])
    relevant = {s["state"] for s in analysis["states"] if s["totals"]["all_gross"] > 0 or s["physical"]["items"] or s["registered"]}
    seen_tax: dict[tuple, list[str]] = {}
    for r in book.all():
        if r.state not in relevant or r.category not in LABELS or r.version == 1 and r.created_by == "seed":
            continue
        if not today - timedelta(days=90) <= r.effective_from <= today + timedelta(days=120):
            continue
        if r.category == "TAXABILITY":
            if not company.categories or r.key in company.categories:
                seen_tax.setdefault((r.state, r.effective_from, r.notes or ""), []).append(r.key)
            continue
        add(f"rule:{r.id}", "info", "State law change", r.state, f"{LABELS[r.category]} change in {r.state} from {nice(r.effective_from)}", r.notes or "See the rule library for details.", r.effective_from)
    for (st, when, notes), keys in seen_tax.items():
        add(f"tax:{st}:{when}:{','.join(sorted(keys))}", "info", "State law change", st, f"Taxability change in {st} from {nice(when)}: {', '.join(k.replace('_', ' ') for k in sorted(keys))}", notes, when)

    since = datetime.now(timezone.utc) - timedelta(days=60)
    for e in db.scalars(select(AuditLog).where(AuditLog.company_id == company.id, AuditLog.action == "registration.frequency_changed", AuditLog.at >= since)):
        d = e.detail
        add(f"freq:{e.id}", "info", "Filing frequency change", d["state"], f"{d['state']} filing frequency changed from {d['before']} to {d['after']}", "The return calendar uses the new frequency.", e.at.date())

    acks = {a.alert_key: a for a in db.scalars(select(AlertAck).where(AlertAck.company_id == company.id))}
    order = {"critical": 0, "serious": 1, "warning": 2, "info": 3}
    for a in out:
        ack = acks.get(a["key"])
        a["acknowledged_by"] = ack.acknowledged_by if ack else None
    out.sort(key=lambda a: (bool(a["acknowledged_by"]), order[a["level"]], a["date"] or date.max, a["state"]))
    return out
