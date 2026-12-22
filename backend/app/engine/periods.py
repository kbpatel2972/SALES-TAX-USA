"""Dates: measurement windows, collection start dates, filing periods, holidays."""
import calendar
from datetime import date, timedelta


def nice(d: date) -> str:
    """Dates as written in text shown to people."""
    return f"{d:%b} {d.day}, {d.year}"


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def add_months(d: date, n: int) -> date:
    """First day of the month n months away from d's month."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def last_completed_month_end(d: date) -> date:
    return d if d == month_end(d) else d.replace(day=1) - timedelta(days=1)


def _last_quarter_end(d: date, months: tuple[int, ...]) -> date:
    e = last_completed_month_end(d)
    while e.month not in months:
        e = e.replace(day=1) - timedelta(days=1)
    return e


def _twelve_months_to(e: date) -> tuple[date, date]:
    return add_months(e, -11), e


PERIOD_LABELS = {
    "PREV_OR_CURR_CY": "Current or previous calendar year", "PREV_CY": "Previous calendar year",
    "ROLLING_12M": "Preceding 12 calendar months", "ROLLING_12M_QTR": "Preceding 12 months, tested each quarter end",
    "CT_SEP_30": "12 months ending September 30", "NY_4_QTRS": "Preceding four New York sales tax quarters",
}


def windows(period: str, on: date) -> list[tuple[str, date, date]]:
    y = on.year
    prev = (f"Calendar year {y - 1}", date(y - 1, 1, 1), date(y - 1, 12, 31))
    if period == "PREV_OR_CURR_CY":
        return [(f"Calendar year {y} to date", date(y, 1, 1), on), prev]
    if period == "PREV_CY":
        return [prev]
    if period == "ROLLING_12M":
        s, e = _twelve_months_to(last_completed_month_end(on))
    elif period == "ROLLING_12M_QTR":
        s, e = _twelve_months_to(_last_quarter_end(on, (3, 6, 9, 12)))
    elif period == "CT_SEP_30":
        s, e = _twelve_months_to(_last_quarter_end(on, (9,)))
    elif period == "NY_4_QTRS":
        s, e = _twelve_months_to(_last_quarter_end(on, (2, 5, 8, 11)))
    else:
        raise ValueError(f"Unknown measurement period {period!r}")
    return [(f"12 months to {e:%b} {e.day}, {e.year}", s, e)]


def start_date(rule: dict, crossed: date) -> date:
    """The date collection is expected to begin after the threshold is passed on `crossed`."""
    kind = rule["type"]
    if kind == "SAME_DAY":
        return crossed
    if kind == "NEXT_DAY":
        return crossed + timedelta(days=1)
    if kind == "DAYS":
        return crossed + timedelta(days=rule["days"])
    if kind == "NTH_MONTH":
        return add_months(crossed, rule["n"])
    if kind == "MONTH_BEGINNING_AFTER_DAYS":
        target = crossed + timedelta(days=rule["days"])
        return target if target.day == 1 else add_months(target, 1)
    if kind == "MONTH_WITHIN_DAYS":
        return (crossed + timedelta(days=rule["days"])).replace(day=1)
    if kind == "APRIL_1":
        return date(crossed.year, 4, 1)
    if kind == "EARLIER_JAN1_OR_DAYS":
        return min(date(crossed.year + 1, 1, 1), crossed + timedelta(days=rule["days"]))
    raise ValueError(f"Unknown start rule {kind!r}")


# --- Business days --------------------------------------------------------------------------------

def _nth_weekday(y: int, m: int, weekday: int, n: int) -> date:
    first = date(y, m, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def federal_holidays(y: int) -> set[date]:
    last_monday_may = date(y, 5, 31) - timedelta(days=date(y, 5, 31).weekday())
    days = {_nth_weekday(y, 1, 0, 3), _nth_weekday(y, 2, 0, 3), last_monday_may, _nth_weekday(y, 9, 0, 1),
            _nth_weekday(y, 10, 0, 2), _nth_weekday(y, 11, 3, 4)}
    for m, dd in ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25)):
        h = date(y, m, dd)
        days.add(h + timedelta(days={5: -1, 6: 1}.get(h.weekday(), 0)))
    nye = date(y, 12, 31)
    if nye.weekday() == 4:  # New Year's Day on a Saturday is observed on Friday
        days.add(nye)
    return days


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in federal_holidays(d.year)


def roll(d: date, direction: str) -> date:
    step = timedelta(days=-1 if direction == "PRECEDING" else 1)
    while not is_business_day(d):
        d += step
    return d


# --- Filing periods -------------------------------------------------------------------------------

def filing_periods(frequency: str, quarters: str, start: date, end: date) -> list[tuple[date, date]]:
    """Filing periods that overlap start..end."""
    size = {"Monthly": 1, "Quarterly": 3, "Semiannual": 6, "Annual": 12}[frequency]
    offset = 2 if quarters == "NY" and size in (3, 12) else 0  # New York years start March 1
    p = date(start.year - 1, 1 + offset, 1)
    out = []
    while p <= end:
        nxt = add_months(p, size)
        if nxt > start:
            out.append((p, nxt - timedelta(days=1)))
        p = nxt
    return out


def due_dates(rule: dict, frequency: str, period_end: date) -> dict:
    """Return and payment due dates for one period. `return` is None when the state's rule is not known."""
    if frequency == "Annual":
        if not rule.get("annual"):
            return {"return": None, "payment": None, "statutory": None}
        m, d = rule["annual"]
        base = date(period_end.year + (0 if (m, d) > (period_end.month, period_end.day) else 1), m, d)
    else:
        nxt = add_months(period_end, 1)
        day = rule.get("day_overrides", {}).get(str(period_end.month)) or rule["quarterly_day" if frequency != "Monthly" else "day"]
        last = month_end(nxt).day
        base = nxt.replace(day=last if day == "LAST" else min(day, last))
    due = roll(base, rule["roll"])
    pay = due
    if rule.get("payment_day") and frequency != "Annual":
        pay = roll(base.replace(day=rule["payment_day"]), rule["roll"])
    if rule.get("payment_preceding_business_day"):
        pay = roll(base - timedelta(days=1), "PRECEDING")
    return {"return": due, "payment": pay, "statutory": base}
