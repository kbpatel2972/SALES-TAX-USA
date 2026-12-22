"""Physical nexus. Kept apart from the economic test: neither result feeds the other."""
from datetime import date

from ..models import Presence
from .rules import RuleBook, rule_ref

KINDS = {
    "office": "Office", "employee": "Employees", "warehouse": "Own or leased warehouse", "third_party_inventory": "Inventory in a third-party warehouse",
    "fba_inventory": "Amazon FBA inventory", "representative": "Contractors or sales representatives", "installation": "Installation or repair work",
    "property": "Owned or leased property", "trade_show": "Trade shows", "other": "Other physical presence",
}


def analyze_physical(state: str, presences: list[Presence], book: RuleBook, as_of: date, has_tax: bool) -> dict:
    items, outcome, first = [], "NONE", None
    for p in presences:
        if p.start_date and p.start_date > as_of:
            continue
        ended = bool(p.end_date and p.end_date < as_of)
        rule = book.get("PHYSICAL_NEXUS", state, as_of, p.kind) if has_tax else None
        result = rule.value["result"] if rule else "NOT_APPLICABLE"
        needed = list(rule.value["info_needed"]) if rule else []
        if p.start_date:
            needed = [n for n in needed if "date" not in n.lower()]
        if p.kind == "trade_show" and p.days_per_year is not None:
            needed = [n for n in needed if not n.startswith("Days")]
        if ended and rule:
            result = "REVIEW"
        items.append({"kind": p.kind, "label": KINDS.get(p.kind, p.kind), "start_date": p.start_date, "end_date": p.end_date, "days_per_year": p.days_per_year,
                      "details": p.details, "result": result, "ended": ended,
                      "implication": ("No general sales tax in this state." if not rule else
                                      ("This presence has ended. Some states treat nexus as continuing for a time afterwards. " if ended else "") + rule.value["implication"]),
                      "info_needed": needed, "rule": rule_ref(rule)})
        if result == "ESTABLISHED":
            outcome = "ESTABLISHED"
        elif result == "REVIEW" and outcome == "NONE":
            outcome = "REVIEW"
    dated = [i["start_date"] for i in items if i["start_date"] and i["result"] == outcome]
    if dated and outcome == "ESTABLISHED":
        first = min(dated)
    undated = any(i["result"] == "ESTABLISHED" and not i["start_date"] for i in items)
    return {"outcome": outcome, "since": first, "undated": undated, "items": items}
