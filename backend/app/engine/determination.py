"""Combines the separate economic and physical results into registration, collection and filing conclusions."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Company, Registration, SalesRecord
from ..seed.common import NO_TAX, STATES
from ..seed.taxability import NON_GOODS
from .economic import ZERO, analyze_economic
from .periods import nice
from .physical import analyze_physical
from .rules import RuleBook, rule_ref

DONE = {"Active", "Approved"}
IN_PROGRESS = {"Application In Progress", "Submitted"}
REG_STATUSES = ["Not Started", "Required", "Application In Progress", "Submitted", "Approved", "Rejected", "Active", "Cancelled"]
DISCLAIMER = ("Automated results are compliance guidance, not legal advice. A qualified state and local tax professional should review them before the client acts.")


def _totals(records: list[SalesRecord], as_of: date) -> dict:
    """Trailing 12 months, plus all-time figures used for obligation checks."""
    cutoff = as_of.replace(year=as_of.year - 1) if (as_of.month, as_of.day) != (2, 29) else as_of.replace(year=as_of.year - 1, day=28)
    t = {k: ZERO for k in ("gross", "taxable", "marketplace", "direct", "resale", "all_gross", "all_marketplace", "all_taxable", "all_resale")}
    for r in records:
        if r.period_start > as_of:
            continue
        resale = r.wholesale_sales + r.resale_sales
        t["all_gross"] += r.gross_sales
        t["all_marketplace"] += r.marketplace_sales
        t["all_taxable"] += r.taxable_sales
        t["all_resale"] += resale
        if r.period_end > cutoff:
            t["gross"] += r.gross_sales
            t["taxable"] += r.taxable_sales
            t["marketplace"] += r.marketplace_sales
            t["direct"] += r.gross_sales - r.marketplace_sales
            t["resale"] += resale
    return t


def _lower(label: str) -> str:
    return label if label.startswith("Amazon") else label[0].lower() + label[1:]


def _stage(reg: Registration | None, required: str) -> str:
    if reg:
        if reg.status == "Cancelled":
            return "Registration cancelled"
        if reg.collection_started and reg.status in DONE:
            return "Collection commenced"
        if reg.permit_number and reg.status in DONE:
            return "Sales tax permit issued"
        if reg.status in DONE:
            return "Registration completed"
        if reg.status in IN_PROGRESS:
            return "Registration application pending"
        if reg.status == "Rejected":
            return "Application rejected"
    return {"YES": "Registration legally required", "REVIEW": "Obligation under review", "NO": "No obligation identified"}[required]


def analyze_state(st: str, company: Company, records: list[SalesRecord], reg: Registration | None, book: RuleBook, as_of: date) -> dict:
    services = not company.categories or any(c in NON_GOODS for c in company.categories)
    econ = analyze_economic(st, records, book, as_of, services)
    has_tax = st not in NO_TAX
    phys = analyze_physical(st, [p for p in company.presences if p.state == st], book, as_of, has_tax)
    t = _totals(records, as_of)
    authority = book.get("AUTHORITY", st, as_of)
    auth = authority.value if authority else {}
    met, established = econ["outcome"] == "MET", phys["outcome"] == "ESTABLISHED"

    reasons, reviews, actions = [], [], []
    if established:
        labels = sorted({_lower(i["label"]) for i in phys["items"] if i["result"] == "ESTABLISHED"})
        reasons.append(f"Physical nexus: {', '.join(labels)}" + (f" since {nice(phys['since'])}" if phys["since"] else "") + ".")
        if phys["undated"]:
            reviews.append("Enter the start date of each physical presence so the liability period can be fixed.")
    elif phys["outcome"] == "REVIEW":
        labels = sorted({_lower(i["label"]) for i in phys["items"]})
        reviews.append(f"Possible physical nexus from {', '.join(labels)}.")
    if met:
        reasons.append(f"Economic nexus: threshold met ({econ['percent']}% of the limit, {econ['window']}).")
        if econ["sensitive_to"]:
            reviews.append("The economic nexus result depends on " + "; ".join(econ["sensitive_to"]) + ".")
        if econ["rule"]["confidence"] != "VERIFIED":
            reviews.append("This state's threshold has not been confirmed on an official page.")
    elif econ["outcome"] == "UNCERTAIN":
        reviews.append("The sales data is not detailed enough to settle the economic nexus test.")
    elif econ["applicable"] and econ["sensitive_to"]:
        reviews.append("The threshold would be met if the rule is read differently on " + "; ".join(econ["sensitive_to"]) + ".")
    if econ["trailing"]:
        reviews.append(f"The threshold was met by {nice(econ['established_on'])} but is not met now. Check for unreported periods and whether the state has a trailing nexus rule before closing or skipping registration.")

    # Does nexus actually lead to a duty to register?
    no_sales = t["all_gross"] <= 0
    only_marketplace = t["all_gross"] > 0 and t["all_marketplace"] >= t["all_gross"]
    only_resale = t["all_gross"] > 0 and t["all_resale"] >= t["all_gross"]
    no_taxable = t["all_gross"] > 0 and t["all_taxable"] <= 0 and not only_resale
    if met or established:
        if st == "AK":
            reviews.append("Alaska has no state tax. Registration is needed only for sales delivered into municipalities that joined the Commission, or directly with a borough or city where the business is present.")
        if no_sales:
            reviews.append("No sales into this state were entered. Physical presence alone leads to registration only when taxable sales are made there, so enter the sales or confirm there are none.")
        if only_marketplace:
            reviews.append("Every sale here went through a marketplace. Many states do not require a seller in this position to register, but some do. Confirm the state's rule and that the marketplace collects.")
        if only_resale:
            reviews.append("Every sale here was for resale. Some states do not require registration in this case. Keep resale certificates on file.")
        if no_taxable:
            reviews.append("No taxable sales were reported here. Confirm the products are exempt and whether the state still expects registration.")
    softening = st == "AK" or no_sales or only_marketplace or only_resale or no_taxable
    economic_solid = met and not econ["sensitive_to"] and econ["rule"]["confidence"] == "VERIFIED"
    if not has_tax:
        required = "NO"
    elif (established or economic_solid) and not softening:
        required = "YES"
    elif met or established or reviews:
        required = "REVIEW"
    else:
        required = "NO"

    # Dates
    econ_start = econ["collection_start"] if met or econ["trailing"] else None
    starts = [d for d in (phys["since"] if established else None, econ_start) if d]
    collect_from = min(starts) if starts else None
    register_by = min([d for d in (phys["since"] if established else None, econ.get("register_by") if econ_start else None) if d], default=None)

    registered = bool(reg and reg.status in DONE)
    permit = bool(registered and reg.permit_number)
    pending = bool(reg and reg.status in IN_PROGRESS)
    if registered:
        if permit:
            begin = max([d for d in (reg.effective_date, collect_from) if d], default=None)
            collection = "COLLECT"
            text = f"Collect tax on direct taxable sales{f' from {nice(begin)}' if begin else ''}."
            if not reg.collection_started:
                actions.append("Turn on tax collection and record the date it started.")
        else:
            collection, text = "WAIT_FOR_PERMIT", "Registration is approved but no permit number is recorded. Add it before collecting."
            actions.append("Record the sales tax permit number.")
    elif required == "YES":
        collection = "REGISTER_FIRST"
        text = "Register first. Tax should not be charged until the state has issued a permit."
        if collect_from:
            text += f" The rule points to collection from {nice(collect_from)}."
    elif required == "REVIEW":
        collection, text = "REVIEW", "Settle the open questions before registering or collecting."
    else:
        collection, text = "NO", "No collection duty identified."
    if t["marketplace"] > 0 and has_tax:
        text += " Marketplace facilitators normally collect on the sales they process; keep their reports as proof."

    exposure = bool(required == "YES" and not registered and collect_from and collect_from < as_of and t["all_taxable"] > 0)
    if required == "YES" and not registered:
        if pending:
            actions.append("Follow up on the pending application and record the permit when issued.")
        else:
            actions.append(f"Register with the {auth.get('name') or 'state tax authority'}.")
        if exposure:
            actions.append(f"The start date ({nice(collect_from)}) has passed. Estimate tax owed since then and consider a voluntary disclosure agreement before registering.")
    if registered and not reg.filing_frequency:
        actions.append("Record the filing frequency the state assigned.")
    if reviews:
        actions.append("Have a state and local tax professional settle the review points.")
    if econ.get("upcoming") and econ["upcoming"]["outcome"] == "MET" and not registered:
        actions.append(f"Prepare to register: nexus is expected from {nice(econ['upcoming']['nexus_on'])}, with collection from {nice(econ['upcoming']['start'])}.")
    if reg and reg.status == "Rejected":
        actions.append("Correct and resubmit the rejected application.")

    alert_floor = min(company.alert_levels or [50])
    top_percent = max(econ["percent"], econ["upcoming"]["percent"] if econ.get("upcoming") else 0)
    approaching = econ["applicable"] and not met and not econ["trailing"] and top_percent >= alert_floor

    badges = []
    if met:
        badges.append("ECONOMIC NEXUS THRESHOLD MET")
    if established:
        badges.append("PHYSICAL NEXUS IDENTIFIED")
    if approaching:
        badges.append("APPROACHING NEXUS")
    if registered:
        badges.append("REGISTRATION COMPLETED")
    elif required == "YES":
        badges.append("REGISTRATION REQUIRED")
    if collection == "COLLECT":
        badges.append("COLLECTION REQUIRED")
    if reviews and has_tax:
        badges.append("PROFESSIONAL REVIEW REQUIRED")
    if not badges:
        badges.append("NO NEXUS IDENTIFIED")
    if registered:
        primary = "COLLECTION REQUIRED" if collection == "COLLECT" else "REGISTRATION COMPLETED"
    elif required == "YES":
        primary = "REGISTRATION REQUIRED"
    elif required == "REVIEW":
        primary = "PROFESSIONAL REVIEW REQUIRED"
    elif approaching:
        primary = "APPROACHING NEXUS"
    else:
        primary = "NO NEXUS IDENTIFIED"

    certainty = ("Confirmed legal requirement" if required == "YES" and (economic_solid or any(i["rule"] and i["rule"]["confidence"] == "VERIFIED" for i in phys["items"])) else
                 "Potential obligation" if required == "YES" else "Professional review required" if required == "REVIEW" else
                 "Suggested action" if approaching else "No obligation identified")
    return {
        "state": st, "name": STATES[st], "has_tax": has_tax, "economic": econ, "physical": phys, "totals": t,
        "registration_required": required, "registration_reasons": reasons, "review_points": reviews, "certainty": certainty,
        "authority": auth.get("name"), "authority_links": {k: auth.get(k) for k in ("website", "register_url", "file_url", "pay_url")},
        "register_by": register_by, "collect_from": collect_from, "registration_status": reg.status if reg else ("Required" if required == "YES" else "Not Started"),
        "stage": _stage(reg, required), "permit_number": reg.permit_number if reg else None, "registered": registered,
        "collection": collection, "collection_text": text, "filing_required": "YES" if registered else "AFTER_REGISTRATION" if required == "YES" else "REVIEW" if required == "REVIEW" else "NO",
        "filing_frequency": reg.filing_frequency if reg else None, "exposure": exposure, "approaching": approaching, "alert_percent": top_percent,
        "badges": badges, "status": primary, "actions": actions, "penalty": rule_ref_value(book, "PENALTY", st, as_of),
    }


def rule_ref_value(book: RuleBook, category: str, st: str, on: date, key: str = "") -> dict | None:
    r = book.get(category, st, on, key)
    return {**r.value, "rule": rule_ref(r)} if r else None


def analyze_company(db: Session, company: Company, as_of: date | None = None, only: str | None = None, book: RuleBook | None = None) -> dict:
    as_of = as_of or date.today()
    book = book or RuleBook(db, ["ECONOMIC_NEXUS", "PHYSICAL_NEXUS", "AUTHORITY", "PENALTY"])
    by_state: dict[str, list[SalesRecord]] = defaultdict(list)
    everything = list(db.scalars(select(SalesRecord).where(SalesRecord.company_id == company.id).order_by(SalesRecord.period_start)))
    for r in everything:
        by_state[r.state].append(r)
    regs = {r.state: r for r in db.scalars(select(Registration).where(Registration.company_id == company.id))}
    states = [analyze_state(st, company, by_state[st], regs.get(st), book, as_of) for st in STATES if only in (None, st)]

    warnings = []
    if not everything:
        warnings.append("No sales data has been entered yet.")
    else:
        first, last = min(r.period_start for r in everything), max(r.period_end for r in everything)
        if first > date(as_of.year - 1, 1, 1) and (company.start_date is None or company.start_date < first):
            warnings.append(f"Sales data starts {nice(first)}. Tests that look at the previous year may be understated.")
        if (as_of - last).days > 62:
            warnings.append(f"Sales data ends {nice(last)}. Recent months are missing.")
        if any(r.period_type != "month" for r in everything):
            warnings.append("Some sales are entered by quarter or year. Monthly figures give a more exact nexus date.")
    if any(c in NON_GOODS for c in company.categories) and any(r.service_digital_sales is None for r in everything):
        warnings.append("The company sells services or digital items, but some rows do not split them out. States that count goods only go to review.")

    count = lambda f: sum(1 for s in states if f(s))
    summary = {
        "analyzed": len(states), "economic": count(lambda s: s["economic"]["outcome"] == "MET"), "physical": count(lambda s: s["physical"]["outcome"] == "ESTABLISHED"),
        "registration_required": count(lambda s: s["registration_required"] == "YES" and not s["registered"]), "registered": count(lambda s: s["registered"]),
        "collection": count(lambda s: s["collection"] in ("COLLECT", "REGISTER_FIRST")), "filing": count(lambda s: s["filing_required"] in ("YES", "AFTER_REGISTRATION")),
        "approaching": count(lambda s: s["approaching"]), "review": count(lambda s: "PROFESSIONAL REVIEW REQUIRED" in s["badges"]), "exposure": count(lambda s: s["exposure"]),
        "total_sales": sum((s["totals"]["gross"] for s in states), Decimal(0)),
    }
    return {"as_of": as_of, "company": {"id": company.id, "legal_name": company.legal_name}, "summary": summary, "warnings": warnings, "states": states, "disclaimer": DISCLAIMER}
