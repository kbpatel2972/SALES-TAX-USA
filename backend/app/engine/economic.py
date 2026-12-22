"""Economic nexus test.

Reported data is often less detailed than the law. Instead of guessing, every measure is a range (low, high):
an annual total that only partly falls inside a 12-month window counts as anything from zero to the full amount,
and an unknown marketplace split does the same. The threshold is
  MET        when even the low end passes
  NOT_MET    when even the high end does not
  UNCERTAIN  otherwise, which goes to professional review
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..models import SalesRecord, StateRule
from .periods import PERIOD_LABELS, month_end, nice, start_date, windows
from .rules import RuleBook, rule_ref

ZERO = Decimal(0)


@dataclass
class Row:
    start: date
    end: date
    kind: str
    gross: Decimal
    taxable: Decimal
    resale: Decimal
    marketplace: Decimal
    marketplace_taxable: Decimal | None
    services: Decimal | None
    txns: int
    marketplace_txns: int | None


def to_rows(records: list[SalesRecord], as_of: date) -> list[Row]:
    out = []
    for r in records:
        if r.period_start > as_of:
            continue
        out.append(Row(r.period_start, min(r.period_end, as_of), r.period_type, r.gross_sales, r.taxable_sales,
                       r.wholesale_sales + r.resale_sales, r.marketplace_sales, r.marketplace_taxable, r.service_digital_sales,
                       r.transactions, r.marketplace_transactions))
    return out


def measure(row: Row, basis: str, marketplace: str, goods_only: bool, sells_services: bool) -> tuple[Decimal, Decimal, int, int]:
    """Sales (low, high) and transactions (low, high) that count for one reporting row."""
    base = {"GROSS": row.gross, "RETAIL": max(ZERO, row.gross - row.resale), "TAXABLE": row.taxable}[basis]
    lo = hi = base
    t_lo = t_hi = row.txns
    not_taxable = max(ZERO, row.gross - row.taxable)
    if (basis == "RETAIL" and row.resale > 0) or (basis == "TAXABLE" and not_taxable > 0):
        t_lo = 0  # the count of excluded sales was not reported
    if goods_only:
        if row.services is not None:
            most = min(row.services, base)
            least = max(ZERO, row.services - not_taxable) if basis == "TAXABLE" else most
            lo, hi = lo - most, hi - least
            if row.services > 0:
                t_lo = 0
        elif sells_services:
            lo, t_lo = ZERO, 0
    if marketplace == "EXCLUDE" and row.marketplace > 0:
        if basis == "TAXABLE" and row.marketplace_taxable is None:
            most, least = min(row.marketplace, row.taxable), max(ZERO, row.marketplace - not_taxable)
        else:
            most = least = row.marketplace_taxable if basis == "TAXABLE" else row.marketplace
        lo, hi = lo - most, hi - least
        if row.marketplace >= row.gross:
            t_lo = t_hi = 0
        elif row.marketplace_txns is not None:
            t_lo, t_hi = max(0, t_lo - row.marketplace_txns), t_hi - row.marketplace_txns
        else:
            t_lo = 0
    return max(ZERO, lo), max(ZERO, hi), max(0, t_lo), max(0, t_hi)


def _passes(value, limit, op) -> bool:
    return value > limit if op == "gt" else value >= limit


def _combine(v: dict, sales, txns) -> bool:
    s = _passes(sales, Decimal(v["sales"]), v["sales_op"])
    if not v["txns"]:
        return s
    t = _passes(txns, v["txns"], v["txns_op"])
    return (s and t) if v["join"] == "AND" else (s or t)


def _test(rows: list[Row], v: dict, basis: str, marketplace: str, on: date, services: bool, spans=None) -> dict:
    best = None
    for label, s, e in spans or windows(v["period"], on):
        lo = hi = ZERO
        t_lo = t_hi = 0
        for r in rows:
            if r.end < s or r.start > e:
                continue
            a, b, c, d = measure(r, basis, marketplace, v["goods_only"], services)
            hi, t_hi = hi + b, t_hi + d
            if r.start >= s and r.end <= e:
                lo, t_lo = lo + a, t_lo + c
        outcome = "MET" if _combine(v, lo, t_lo) else "UNCERTAIN" if _combine(v, hi, t_hi) else "NOT_MET"
        ratio = float(hi / Decimal(v["sales"]))
        if v["txns"]:
            t_ratio = t_hi / v["txns"]
            ratio = min(ratio, t_ratio) if v["join"] == "AND" else max(ratio, t_ratio)
        res = {"outcome": outcome, "sales": hi, "sales_low": lo, "txns": t_hi, "txns_low": t_lo, "window": label, "window_start": s,
               "window_end": e, "percent": round(ratio * 100, 1)}
        rank = {"MET": 2, "UNCERTAIN": 1, "NOT_MET": 0}[outcome]
        if best is None or (rank, ratio) > best[0]:
            best = ((rank, ratio), res)
    return best[1]


def _soft(rule: StateRule, field: str) -> bool:
    return rule.confidence != "VERIFIED" or rule.value.get("confidence_by_field", {}).get(field, "VERIFIED") != "VERIFIED"


def _history(rows: list[Row], book: RuleBook, state: str, as_of: date, services: bool) -> tuple[dict | None, StateRule | None]:
    """The first date in the data on which the threshold was certainly met, under the rule then in force."""
    if not rows:
        return None, None
    cur = min(r.start for r in rows)
    points: set[date] = set()
    while month_end(cur) < as_of:
        points.add(month_end(cur))
        points.add(month_end(cur) + timedelta(days=1))
        cur = month_end(cur) + timedelta(days=1)
    points.add(as_of)
    for p in sorted(points):
        rule = book.get("ECONOMIC_NEXUS", state, p)
        if rule is None:
            continue
        v = rule.value
        if v["period"] == "PREV_CY":
            if (p.month, p.day) != (1, 1):
                continue
        elif p.day == 1 and p != as_of:
            continue
        res = _test(rows, v, v["basis"], v["marketplace"], p, services)
        if res["outcome"] == "MET":
            return {**res, "on": p}, rule
    return None, None


def analyze_economic(state: str, records: list[SalesRecord], book: RuleBook, as_of: date, sells_services: bool) -> dict:
    rule = book.get("ECONOMIC_NEXUS", state, as_of)
    if rule is None:
        return {"applicable": False, "outcome": "NOT_APPLICABLE", "percent": 0, "relevant_sales": ZERO, "transactions": 0, "threshold": None,
                "steps": ["This state has no general statewide sales tax, so there is no economic nexus threshold to test."], "rule": None,
                "sensitive_to": [], "established_on": None, "collection_start": None, "upcoming": None, "trailing": False}
    v = rule.value
    rows = to_rows(records, as_of)
    res = _test(rows, v, v["basis"], v["marketplace"], as_of, sells_services)

    # Would the answer change if a less certain part of the rule were read the other way?
    variants = []
    if v.get("basis_alt"):
        variants.append((f"whether the test uses {v['basis'].lower()} or {v['basis_alt'].lower()} sales", v["basis_alt"], v["marketplace"]))
    if _soft(rule, "marketplace"):
        flipped = "EXCLUDE" if v["marketplace"] == "INCLUDE" else "INCLUDE"
        variants.append(("whether marketplace sales count toward the threshold", v["basis"], flipped))
    sensitive = [why for why, basis, mkt in variants if _test(rows, v, basis, mkt, as_of, sells_services)["outcome"] != res["outcome"]]

    first, first_rule = _history(rows, book, state, as_of, sells_services)
    established = start = register_by = None
    if first:
        established = first["on"]
        start = start_date(first_rule.value["start"], established)
        reg_days = first_rule.value.get("register_days")
        register_by = established + timedelta(days=reg_days) if reg_days else start

    upcoming = None
    if v["period"] == "PREV_CY" and res["outcome"] != "MET":
        y = as_of.year
        this_year = _test(rows, v, v["basis"], v["marketplace"], as_of, sells_services, [(f"Calendar year {y} to date", date(y, 1, 1), as_of)])
        if this_year["percent"] > res["percent"]:
            upcoming = {**this_year, "nexus_on": date(y + 1, 1, 1), "start": start_date(v["start"], date(y + 1, 1, 1))}

    limit = Decimal(v["sales"])
    names = {"GROSS": "gross sales", "RETAIL": "retail sales (gross less wholesale and resale)", "TAXABLE": "taxable sales"}
    steps = [f"Rule version {rule.version}, applied to dates from {nice(rule.effective_from)}. Measurement period: {PERIOD_LABELS[v['period']].lower()}.",
             f"Window tested: {res['window']} ({nice(res['window_start'])} to {nice(res['window_end'])}).",
             f"Basis: {names[v['basis']]}{' of goods only' if v['goods_only'] else ''}. Marketplace-facilitated sales are {'counted' if v['marketplace'] == 'INCLUDE' else 'left out'}."]
    fmt = lambda x: f"${x:,.2f}"
    steps.append(f"Relevant sales: {fmt(res['sales'])}" + (f" (at least {fmt(res['sales_low'])}, depending on detail not in the data)" if res["sales_low"] != res["sales"] else "")
                 + f" against a threshold of {'more than' if v['sales_op'] == 'gt' else 'at least'} {fmt(limit)}.")
    if v["txns"]:
        steps.append(f"Transactions: {res['txns']:,}" + (f" (at least {res['txns_low']:,})" if res["txns_low"] != res["txns"] else "")
                     + f" against {'more than' if v['txns_op'] == 'gt' else 'at least'} {v['txns']:,}. {'Both tests must be met.' if v['join'] == 'AND' else 'Either test is enough.'}")
    else:
        steps.append("This state has no transaction-count test in force.")
    steps.append({"MET": "Result: threshold met.", "NOT_MET": "Result: threshold not met.",
                  "UNCERTAIN": "Result: cannot be settled with the data entered. Add monthly figures or the missing marketplace, resale or service split."}[res["outcome"]])
    if first:
        steps.append(f"The data first shows the threshold met by {nice(established)}. Collection start under the rule then in force: {nice(start)}.")
    if sensitive:
        steps.append("The answer depends on a part of the rule not confirmed on an official page: " + "; ".join(sensitive) + ".")
    if upcoming:
        steps.append(f"This state looks only at the previous calendar year. {upcoming['window']} is at {upcoming['percent']}% of the threshold"
                     + (f", so nexus is expected from {nice(upcoming['nexus_on'])}." if upcoming["outcome"] == "MET" else "."))

    return {"applicable": True, "outcome": res["outcome"], "percent": res["percent"], "relevant_sales": res["sales"], "relevant_sales_low": res["sales_low"],
            "transactions": res["txns"], "transactions_low": res["txns_low"], "threshold": limit, "threshold_op": v["sales_op"], "txn_threshold": v["txns"], "join": v["join"],
            "excess": max(ZERO, res["sales"] - limit), "period": PERIOD_LABELS[v["period"]], "window": res["window"],
            "basis": v["basis"], "marketplace": v["marketplace"], "goods_only": v["goods_only"], "exclusions": v["exclusions"],
            "established_on": established, "collection_start": start, "register_by": register_by, "start_confirmed": not _soft(first_rule or rule, "start"),
            "trailing": bool(first) and res["outcome"] != "MET", "sensitive_to": sensitive, "upcoming": upcoming, "steps": steps, "rule": rule_ref(rule)}
