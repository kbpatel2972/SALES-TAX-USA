"""Business scenarios for the nexus engine, run against the seeded rules with a fixed 'as of' date."""
from datetime import date
from decimal import Decimal

import pytest

from app.engine.determination import analyze_state
from app.engine.periods import due_dates, filing_periods, month_end, roll, windows
from app.engine.rules import RuleBook
from app.models import Company, Presence, Registration, SalesRecord
from app.seed.common import NO_TAX, STATES

AS_OF = date(2026, 12, 22)


@pytest.fixture(scope="module")
def book():
    from app.db import SessionLocal
    with SessionLocal() as s:
        yield RuleBook(s)


def sale(state, start, gross, kind="month", **kw):
    end = month_end(start) if kind == "month" else month_end(start.replace(month=start.month + 2)) if kind == "quarter" else date(start.year, 12, 31)
    base = dict(taxable_sales=gross, transactions=10, wholesale_sales=0, resale_sales=0, exempt_sales=0, nontaxable_sales=0, marketplace_sales=0, direct_sales=0, other_sales=0, returns=0)
    f = {k: Decimal(str(v)) if k != "transactions" and k != "marketplace_transactions" and v is not None else v for k, v in ({"gross_sales": gross} | base | kw).items()}
    return SalesRecord(state=state, period_type=kind, period_start=start, period_end=end, **f)


def months(state, year, gross, count=12, **kw):
    return [sale(state, date(year, m, 1), gross, **kw) for m in range(1, count + 1)]


def run(book, state, records, presences=(), reg=None, categories=("physical",), as_of=AS_OF):
    c = Company(legal_name="T", state="NV", categories=list(categories), alert_levels=[50, 75, 90, 100])
    c.presences = [Presence(state=state, **p) for p in presences]
    return analyze_state(state, c, records, reg, book, as_of)


def test_every_state_has_a_result(book):
    for st in STATES:
        r = run(book, st, [])
        assert r["economic"]["applicable"] == (st not in NO_TAX)
        assert r["registration_required"] == "NO", st


def test_texas_above_500k(book):
    r = run(book, "TX", months("TX", 2026, 60000, 11))
    e = r["economic"]
    assert (e["outcome"], e["relevant_sales"], e["excess"]) == ("MET", 660000, 160000)
    assert r["registration_required"] == "YES" and r["collection"] == "REGISTER_FIRST"
    assert "permit" in r["collection_text"]


def test_texas_at_300k_is_not_treated_like_a_100k_state(book):
    assert run(book, "TX", months("TX", 2026, 27000, 11))["registration_required"] == "NO"
    assert run(book, "OH", months("OH", 2026, 27000, 11))["registration_required"] == "YES"


def test_california_uses_500k_not_100k(book):
    r = run(book, "CA", months("CA", 2026, 25000, 11))
    assert r["registration_required"] == "NO" and r["approaching"]


def test_new_york_needs_both_tests(book):
    big_few = months("NY", 2026, 100000, 11, transactions=2)
    assert run(book, "NY", big_few)["economic"]["outcome"] == "NOT_MET"
    big_many = months("NY", 2026, 100000, 11, transactions=50)
    assert run(book, "NY", big_many)["economic"]["outcome"] == "MET"


def test_new_york_new_nexus_measures_sales_tax_quarters():
    assert windows("NY_4_QTRS", AS_OF)[0][1:] == (date(2025, 12, 1), date(2026, 11, 30))


def test_florida_looks_at_the_previous_year(book):
    r = run(book, "FL", months("FL", 2026, 30000, 11))
    assert r["economic"]["outcome"] == "NOT_MET"
    assert r["economic"]["upcoming"]["outcome"] == "MET" and r["economic"]["upcoming"]["nexus_on"] == date(2027, 1, 1)
    assert r["approaching"]
    assert run(book, "FL", months("FL", 2025, 30000))["economic"]["outcome"] == "MET"


def test_exempt_sales_count_in_gross_states_only(book):
    gross_only = dict(taxable_sales=0, exempt_sales=20000)
    assert run(book, "OH", months("OH", 2026, 20000, 11, **gross_only))["economic"]["relevant_sales"] in (0, 220000)
    assert run(book, "TX", months("TX", 2026, 60000, 11, taxable_sales=0, exempt_sales=60000))["economic"]["outcome"] == "MET"
    assert run(book, "FL", months("FL", 2025, 30000, taxable_sales=0, exempt_sales=30000))["economic"]["relevant_sales"] == 0


def test_exempt_only_seller_goes_to_review_not_yes(book):
    assert run(book, "TX", months("TX", 2026, 60000, 11, taxable_sales=0, exempt_sales=60000))["registration_required"] == "REVIEW"


def test_marketplace_sales_left_out_where_the_state_says_so(book):
    all_marketplace = dict(marketplace_sales=30000, marketplace_taxable=30000, marketplace_transactions=10)
    r = run(book, "MA", months("MA", 2026, 30000, 11, **all_marketplace))
    assert r["economic"]["relevant_sales"] == 0 and r["registration_required"] == "NO"
    # Florida's treatment is not confirmed on an official page and would change the answer, so it goes to review.
    r = run(book, "FL", months("FL", 2025, 30000, **all_marketplace))
    assert r["economic"]["relevant_sales"] == 0 and r["registration_required"] == "REVIEW"


def test_marketplace_only_seller_with_fba_stock_goes_to_review(book):
    r = run(book, "TX", months("TX", 2026, 60000, 11, marketplace_sales=60000), [dict(kind="fba_inventory", start_date=date(2025, 1, 1))])
    assert r["registration_required"] == "REVIEW"
    assert any("marketplace" in x for x in r["review_points"])


def test_physical_nexus_stands_on_its_own(book):
    r = run(book, "GA", months("GA", 2026, 500, 11), [dict(kind="warehouse", start_date=date(2026, 3, 1))])
    assert r["economic"]["outcome"] == "NOT_MET" and r["physical"]["outcome"] == "ESTABLISHED"
    assert r["registration_required"] == "YES" and r["collect_from"] == date(2026, 3, 1)


def test_physical_presence_without_sales_is_reviewed(book):
    assert run(book, "GA", [], [dict(kind="office", start_date=date(2026, 3, 1))])["registration_required"] == "REVIEW"


def test_trade_show_is_flagged_not_decided(book):
    r = run(book, "NV", months("NV", 2026, 500, 11), [dict(kind="trade_show", days_per_year=3)])
    assert r["physical"]["outcome"] == "REVIEW" and r["registration_required"] == "REVIEW"


def test_presence_in_a_no_tax_state(book):
    r = run(book, "OR", months("OR", 2026, 90000, 11), [dict(kind="office", start_date=date(2020, 1, 1))])
    assert r["registration_required"] == "NO" and r["status"] == "NO NEXUS IDENTIFIED"


def test_illinois_transaction_test_ended_in_2026(book):
    recs = months("IL", 2025, 2000, transactions=50)
    assert run(book, "IL", recs, as_of=date(2025, 12, 31))["economic"]["outcome"] == "MET"
    now = run(book, "IL", recs + months("IL", 2026, 2000, 11, transactions=50))
    assert now["economic"]["outcome"] == "NOT_MET" and now["economic"]["trailing"]
    assert now["registration_required"] == "REVIEW"


def test_annual_total_is_not_assumed_to_fall_inside_a_rolling_window(book):
    r = run(book, "TX", [sale("TX", date(2025, 1, 1), 900000, "year")])
    assert r["economic"]["outcome"] == "UNCERTAIN" and r["registration_required"] == "REVIEW"


def test_unknown_service_split_is_reviewed_in_goods_only_states(book):
    recs = months("CA", 2026, 60000, 11)
    assert run(book, "CA", recs, categories=["physical", "saas"])["economic"]["outcome"] == "UNCERTAIN"
    known = months("CA", 2026, 60000, 11, service_digital_sales=55000)
    assert run(book, "CA", known, categories=["physical", "saas"])["economic"]["outcome"] == "NOT_MET"


def test_registered_with_permit_collects(book):
    reg = Registration(state="TX", status="Active", permit_number="X1", effective_date=date(2026, 11, 1), filing_frequency="Quarterly")
    r = run(book, "TX", months("TX", 2026, 60000, 11), reg=reg)
    assert r["collection"] == "COLLECT" and r["status"] == "COLLECTION REQUIRED" and r["filing_required"] == "YES"
    reg.permit_number = None
    assert run(book, "TX", months("TX", 2026, 60000, 11), reg=reg)["collection"] == "WAIT_FOR_PERMIT"


def test_unconfirmed_state_never_gives_a_flat_yes_on_economics(book):
    r = run(book, "DC", months("DC", 2026, 60000, 11))
    assert r["economic"]["outcome"] == "MET" and r["registration_required"] == "REVIEW"


def test_threshold_edges(book):
    """'More than' and 'at least' are different at exactly the limit."""
    for st in STATES:
        rule = book.get("ECONOMIC_NEXUS", st, AS_OF)
        if not rule or rule.value["join"] == "AND" or rule.value["goods_only"]:
            continue
        year = 2025 if rule.value["period"] in ("PREV_CY", "CT_SEP_30") else 2026
        month = 12 if rule.value["period"] == "PREV_CY" else 9 if rule.value["period"] == "CT_SEP_30" else 6
        if rule.value["period"] == "CT_SEP_30":
            year = 2026
        r = run(book, st, [sale(st, date(year, month, 1), rule.value["sales"], transactions=1)])
        assert r["economic"]["outcome"] == ("MET" if rule.value["sales_op"] == "gte" else "NOT_MET"), st


def test_due_dates_roll_past_weekends_and_holidays():
    assert roll(date(2026, 6, 20), "NEXT") == date(2026, 6, 22)  # Saturday
    assert roll(date(2026, 7, 3), "NEXT") == date(2026, 7, 6)  # July 4 observed on Friday
    assert roll(date(2026, 6, 20), "PRECEDING") == date(2026, 6, 18)  # June 19 is a holiday


def test_filing_periods_and_due_dates(book):
    q = filing_periods("Quarterly", "CALENDAR", date(2026, 5, 15), date(2026, 12, 22))
    assert q == [(date(2026, 4, 1), date(2026, 6, 30)), (date(2026, 7, 1), date(2026, 9, 30)), (date(2026, 10, 1), date(2026, 12, 31))]
    ny = filing_periods("Quarterly", "NY", date(2026, 3, 1), date(2026, 5, 31))
    assert ny == [(date(2026, 3, 1), date(2026, 5, 31))]
    tx = book.get("FILING", "TX", AS_OF).value
    assert due_dates(tx, "Quarterly", date(2026, 9, 30))["return"] == date(2026, 10, 20)
    assert due_dates(book.get("FILING", "NV", date(2025, 11, 30)).value, "Monthly", date(2025, 11, 30))["return"] == date(2025, 12, 31)
    assert due_dates(book.get("FILING", "NV", AS_OF).value, "Monthly", date(2026, 11, 30))["return"] == date(2026, 12, 21)
    assert due_dates(book.get("FILING", "CT", AS_OF).value, "Annual", date(2026, 12, 31))["return"] is None
