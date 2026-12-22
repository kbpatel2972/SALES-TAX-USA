"""Rate calculator. Picks the address the law points to, then adds up the components on file for that date."""
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..models import LocalRate
from .rules import RuleBook, rule_ref

ZERO = Decimal(0)


def _local(db: Session, st: str, zip5: str | None, city: str | None, on: date) -> list[LocalRate]:
    """ZIP matches win over city matches. A ZIP can cross boundaries, which the result says."""
    live = and_(LocalRate.state == st, LocalRate.effective_from <= on, or_(LocalRate.effective_to.is_(None), LocalRate.effective_to >= on))
    if zip5:
        rows = list(db.scalars(select(LocalRate).where(live, LocalRate.zip == zip5[:5])))
        if rows:
            return rows
    if city:
        return list(db.scalars(select(LocalRate).where(live, LocalRate.zip.is_(None), func.lower(LocalRate.city) == city.strip().lower())))
    return []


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
    here = _local(db, st, ship_to.get("zip"), ship_to.get("city"), on)
    there = _local(db, st, ship_from.get("zip"), ship_from.get("city"), on) if in_state else []
    if method == "ORIGIN":
        locals_ = there
    elif method == "MIXED":
        locals_ = [r for r in there if r.kind in ("county", "city")] + [r for r in here if r.kind not in ("county", "city")]
    else:
        locals_ = here

    info = _tax_info(tax_rule)
    state_rate = Decimal(rate_rule.value["rate"])
    if info.get("state_rate") is not None:
        state_rate = Decimal(info["state_rate"])
        steps.append(f"This category has its own state rate of {state_rate * 100:.3f}%.")
    components = [{"kind": "state", "name": f"{st} state", "rate": state_rate, "effective_from": rate_rule.effective_from, "source_url": rate_rule.source_url, "confidence": rate_rule.confidence}]
    components += [{"kind": r.kind, "name": r.jurisdiction, "rate": r.rate, "effective_from": r.effective_from, "source_url": r.source_url, "confidence": r.confidence}
                   for r in sorted(locals_, key=lambda r: ("county", "city", "district", "other").index(r.kind))]
    if rate_rule.value["uniform"]:
        local_status = "NOT_NEEDED"
        steps.append("This state has no general local sales tax.")
    elif locals_:
        local_status = "LOADED"
        if (ship_from if method == "ORIGIN" else ship_to).get("zip"):
            warnings.append("ZIP codes can cross tax boundaries. Confirm the exact address with the state's lookup before invoicing.")
    else:
        local_status = "MISSING"
        warnings.append("Local rates for this address are not loaded, so the result shows the state rate only. Do not invoice from it.")
    if any(r.confidence == "UNVERIFIED" for r in locals_):
        warnings.append("One or more local rates shown are UNVERIFIED placeholders. Confirm them with the state before invoicing.")
    combined = sum((c["rate"] for c in components), ZERO)
    if info["treatment"] == "NO":
        tax = ZERO
        steps.append("This category is not taxable in this state, so no tax is charged.")
    else:
        tax = (amount * combined).quantize(Decimal("0.01"))
        steps.append(f"${amount:,.2f} x {combined * 100:.4f}% = ${tax:,.2f}.")
        if info["treatment"] == "CONDITIONAL":
            warnings.append("Taxability depends on the facts. The tax shown applies only if the sale is taxable.")
    for label, r in (("state rate", rate_rule), ("sourcing rule", src_rule), ("taxability rule", tax_rule)):
        if r is None or r.confidence != "VERIFIED":
            warnings.append(f"The {label} has not been confirmed on an official page.")
    if category == "food" and info["treatment"] != "NO":
        warnings.append("Local tax on groceries often differs from the general local rate.")
    return {"state": st, "sourcing": method, "components": components, "combined_rate": combined, "tax": tax, "local_status": local_status, "taxability": info,
            "steps": steps, "warnings": warnings, "rate_rule": rule_ref(rate_rule), "sourcing_rule": rule_ref(src_rule)}


def _tax_info(rule) -> dict:
    if rule is None:
        return {"treatment": "CONDITIONAL", "notes": "No rule on file. Review needed.", "rule": None}
    return {"treatment": rule.value["treatment"], "state_rate": rule.value.get("state_rate"), "notes": rule.notes, "rule": rule_ref(rule)}
