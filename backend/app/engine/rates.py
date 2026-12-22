"""Rate calculator. Picks the address the law points to, then adds up the components on file for that date."""
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..models import LocalRate, RateArea
from .rules import RuleBook, rule_ref

ZERO = Decimal(0)
KINDS = ("county", "city", "district", "other")


@dataclass
class Local:
    """What is on file for one address. `low` and `high` are set when the address could fall under more than one total."""
    rows: list[LocalRate] = field(default_factory=list)
    found: bool = False
    low: Decimal | None = None
    high: Decimal | None = None
    steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _rate(r: LocalRate, food: bool) -> Decimal:
    return r.food_rate if food and r.food_rate is not None else r.rate


def _live(model, st: str, on: date):
    return and_(model.state == st, model.effective_from <= on, or_(model.effective_to.is_(None), model.effective_to >= on))


def _plain(s: str) -> str:
    return " ".join(s.lower().replace(".", "").removesuffix(" county").split()).replace("saint ", "st ")


def _local(db: Session, addr: dict, on: date, food: bool) -> Local:
    """ZIP boundaries first, then rates an administrator uploaded, then the state's city and county lists."""
    st, zip9, city, county = addr["state"], addr.get("zip"), addr.get("city"), addr.get("county")
    if zip9:
        found = _by_boundary(db, st, zip9, on, food)
        if found:
            return found
        rows = list(db.scalars(select(LocalRate).where(_live(LocalRate, st, on), LocalRate.zip == zip9[:5])))
        if rows:
            return Local(rows, True, warnings=["ZIP codes can cross tax boundaries. Confirm the exact address with the state's lookup before invoicing."])
    if not city and not county:
        return Local(warnings=["Add a city or county: this state's rates are listed by place, not by ZIP code."] if _has_lists(db, st) else [])
    listed = list(db.scalars(select(LocalRate).where(_live(LocalRate, st, on), LocalRate.zip.is_(None), or_(LocalRate.city.is_not(None), LocalRate.county.is_not(None)))))
    named = [r for r in listed if city and r.city and _plain(r.city) == _plain(city)]
    uploaded = [r for r in named if r.area is None]
    if uploaded:
        return Local(uploaded, True)
    if county:
        named = [r for r in named if r.county and _plain(r.county) == _plain(county)]
    outside = not named and county
    if outside:
        named = [r for r in listed if r.city is None and r.county and _plain(r.county) == _plain(county)]
    if not named:
        return Local(warnings=["The state's list has no entry for this city on its own. Add the county to use the county rate."] if listed and city and not county else [])
    areas: dict[str, list[LocalRate]] = defaultdict(list)
    for r in named:
        areas[r.area].append(r)
    totals = {a: sum((_rate(r, food) for r in rows), ZERO) for a, rows in areas.items()}
    out = Local(areas[min(totals, key=totals.get)], True)
    if len(set(totals.values())) > 1:
        out.low, out.high = min(totals.values()), max(totals.values())
        places = sorted({r.county for r in named if r.county})
        out.warnings.append("The state lists more than one rate for this place" + (f", in {' and '.join(places)} counties. Add the county to narrow it." if len(places) > 1 else ". It depends on the exact address."))
    if outside and city:
        out.steps.append(f"{city} is not listed separately, so the rate for {named[0].county} County is used.")
    out.warnings.append("This is the rate listed for the place as a whole. Some addresses fall in special districts or outside the city limits. Confirm the exact address with the state's lookup.")
    return out


def _has_lists(db: Session, st: str) -> bool:
    return db.scalar(select(LocalRate.id).where(LocalRate.state == st, LocalRate.area.is_not(None), LocalRate.county.is_not(None)).limit(1)) is not None


def _by_boundary(db: Session, st: str, zip9: str, on: date, food: bool) -> Local | None:
    zip5, plus4 = zip9[:5], int(zip9[6:]) if len(zip9) == 10 else None
    areas = list(db.scalars(select(RateArea).where(_live(RateArea, st, on), RateArea.zip == zip5)))
    if not areas:
        return None
    codes = {c for a in areas for c in a.parts.split(",") if c}
    rates = {r.code: r for r in db.scalars(select(LocalRate).where(_live(LocalRate, st, on), LocalRate.code.in_(codes), LocalRate.file_id.is_not(None)))}
    rows = lambda parts: [rates[c] for c in dict.fromkeys(parts.split(",")) if c in rates]
    total = lambda parts: sum((_rate(r, food) for r in rows(parts)), ZERO)
    shown = lambda parts: [r for r in rows(parts) if _rate(r, food)]
    if plus4 is not None:
        hits = [a for a in areas if a.source != "Z" and a.low <= plus4 <= a.high]
        if hits:
            narrow = min(a.high - a.low for a in hits)
            best = {a.parts for a in hits if a.high - a.low == narrow}
            pick = min(best, key=total)
            out = Local(shown(pick), True, steps=[f"ZIP+4 {zip9} was matched in the state's boundary file."])
            if len({total(p) for p in best}) > 1:
                out.low, out.high = min(map(total, best)), max(map(total, best))
                out.warnings.append("This ZIP+4 crosses a tax boundary. Confirm the street address with the state's lookup.")
            return out
    whole = {a.parts for a in areas if a.source == "Z"}
    every = {total(a.parts) for a in areas}
    pick = min(whole or {a.parts for a in areas}, key=total)
    out = Local(shown(pick), True, steps=[f"ZIP {zip5} was matched in the state's boundary file."])
    if plus4 is not None:
        out.warnings.append(f"ZIP+4 {zip9} is not in the boundary file, so the rate for the whole ZIP is shown.")
    if len(every) > 1:
        out.low, out.high = min(every), max(every)
        out.warnings.append("This ZIP covers places with different rates. Add the ZIP+4 for the exact rate.")
    return out


def calculate(db: Session, book: RuleBook, *, on: date, category: str, amount: Decimal, ship_from: dict, ship_to: dict) -> dict:
    st = ship_to["state"]
    rate_rule = book.get("STATE_RATE", st, on)
    tax_rule = book.get("TAXABILITY", st, on, category)
    warnings, steps = [], []
    if not rate_rule:
        return {"error": f"No state rate is on file for {st} on {on}.", "warnings": [], "steps": [], "components": []}
    if not rate_rule.value["has_tax"]:
        return {"state": st, "sourcing": None, "components": [], "combined_rate": ZERO, "tax": ZERO, "local_status": "NOT_NEEDED", "taxability": _tax_info(tax_rule),
                "steps": [f"{st} has no general sales tax."], "warnings": [], "rate_rule": rule_ref(rate_rule), "sourcing_rule": None}

    src_rule = book.get("SOURCING", st, on)
    in_state = ship_from["state"] == st
    method = src_rule.value["intrastate" if in_state else "interstate"] if src_rule else "DESTINATION"
    steps.append(f"The seller ships from {ship_from['state']} to {st}, so this is an {'in-state' if in_state else 'interstate'} sale.")
    steps.append({"DESTINATION": "Destination sourcing: local tax follows the delivery address.", "ORIGIN": "Origin sourcing: local tax follows the seller's shipping location, not the head office.",
                  "MIXED": "Mixed sourcing: city and county tax follow the shipping location, district tax follows the delivery address."}[method])
    food = category == "food"
    uniform = rate_rule.value["uniform"]
    here = Local() if uniform else _local(db, ship_to, on, food)
    there = _local(db, ship_from, on, food) if in_state and not uniform and method != "DESTINATION" else Local()
    if method == "ORIGIN":
        local = there
    elif method == "MIXED":
        # City and county tax come from the shipping location and districts from the delivery address.
        local = replace(here, rows=[r for r in there.rows if r.kind in ("county", "city")] + [r for r in here.rows if r.kind not in ("county", "city")])
    else:
        local = here
    steps += local.steps
    warnings += local.warnings
    locals_ = local.rows

    info = _tax_info(tax_rule)
    state_rate = Decimal(rate_rule.value["rate"])
    if info.get("state_rate") is not None:
        state_rate = Decimal(info["state_rate"])
        steps.append(f"This category has its own state rate of {state_rate * 100:.3f}%.")
    components = [{"kind": "state", "name": f"{st} state", "rate": state_rate, "effective_from": rate_rule.effective_from, "source_url": rate_rule.source_url, "confidence": rate_rule.confidence}]
    components += [{"kind": r.kind, "name": r.jurisdiction, "rate": _rate(r, food), "effective_from": r.effective_from, "source_url": r.source_url, "confidence": r.confidence}
                   for r in sorted(locals_, key=lambda r: KINDS.index(r.kind))]
    if uniform:
        local_status = "NOT_NEEDED"
        steps.append("This state has no general local sales tax.")
    elif local.low is not None:
        local_status = "RANGE"
    elif local.found:
        local_status = "LOADED"
    else:
        local_status = "MISSING"
        warnings.append("Local rates for this address are not loaded, so the result shows the state rate only. Do not invoice from it.")
    if any(r.confidence == "UNVERIFIED" for r in locals_):
        warnings.append("One or more local rates shown are UNVERIFIED. Confirm them with the state before invoicing.")
    combined = sum((c["rate"] for c in components), ZERO)
    if info["treatment"] == "NO":
        tax = ZERO
        steps.append("This category is not taxable in this state, so no tax is charged.")
    else:
        tax = (amount * combined).quantize(Decimal("0.01"))
        if local_status == "RANGE":
            low, high = ((amount * (state_rate + r)).quantize(Decimal("0.01")) for r in (local.low, local.high))
            steps.append(f"Tax on ${amount:,.2f} is between ${low:,.2f} and ${high:,.2f}, depending on the exact address.")
        else:
            steps.append(f"${amount:,.2f} x {combined * 100:.4f}% = ${tax:,.2f}.")
        if info["treatment"] == "CONDITIONAL":
            warnings.append("Taxability depends on the facts. The tax shown applies only if the sale is taxable.")
    for label, r in (("state rate", rate_rule), ("sourcing rule", src_rule), ("taxability rule", tax_rule)):
        if r is None or r.confidence != "VERIFIED":
            warnings.append(f"The {label} has not been confirmed on an official page.")
    if food and info["treatment"] != "NO" and any(r.food_rate is None for r in locals_):
        warnings.append("Groceries are exempt from state tax here, and the local part shown may not apply to them." if not state_rate else "Local tax on groceries often differs from the general local rate.")
    return {"state": st, "sourcing": method, "components": components, "combined_rate": combined, "tax": tax, "local_status": local_status,
            "range": [state_rate + local.low, state_rate + local.high] if local_status == "RANGE" else None, "taxability": info,
            "steps": steps, "warnings": warnings, "rate_rule": rule_ref(rate_rule), "sourcing_rule": rule_ref(src_rule)}


def _tax_info(rule) -> dict:
    if rule is None:
        return {"treatment": "CONDITIONAL", "notes": "No rule on file. Review needed.", "rule": None}
    return {"treatment": rule.value["treatment"], "state_rate": rule.value.get("state_rate"), "notes": rule.notes, "rule": rule_ref(rule)}
