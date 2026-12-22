"""Three invented clients for trying the app out. Run once: python -m app.seed.demo"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..engine.periods import add_months, month_end
from ..models import Company, Location, Presence, Registration, SalesRecord, TaxReturn

MARK = "(sample)"


def _d(x: float) -> Decimal:
    return Decimal(str(round(x, 2)))


def _sales(db: Session, c: Company, today: date, plan: dict[str, tuple], years: int = 3, services: float | None = 0, resale: float = 0) -> None:
    """plan: state -> (first-month sales, monthly growth, marketplace share, taxable share, average order, tax rate collected or None)"""
    first = date(today.year - years, 1, 1)
    n = (today.year - first.year) * 12 + today.month - 1  # completed months only
    for st, (base, growth, market, taxable, order, rate) in plan.items():
        for i in range(n):
            m = add_months(first, i)
            season = 1.35 if m.month in (11, 12) else 0.9 if m.month in (1, 2) else 1.0
            gross = base * (1 + growth) ** i * season
            mkt, tax, res = gross * market, gross * taxable * (1 - resale), gross * resale
            count = max(1, round(gross / order))
            direct_tax = tax - tax * market
            db.add(SalesRecord(company_id=c.id, state=st, period_type="month", period_start=m, period_end=month_end(m), source="manual", gross_sales=_d(gross), taxable_sales=_d(tax), resale_sales=_d(res),
                               nontaxable_sales=_d(gross) - _d(tax) - _d(res), transactions=count, marketplace_sales=_d(mkt), direct_sales=_d(gross) - _d(mkt), returns=_d(gross * 0.02), marketplace_taxable=_d(tax * market),
                               marketplace_transactions=round(count * market), service_digital_sales=_d(gross * services) if services is not None else None, tax_collected=_d(direct_tax * rate) if rate else _d(0),
                               marketplace_tax_collected=_d(tax * market * 0.08)))


def load_demo(db: Session, today: date | None = None) -> int:
    if db.scalar(select(Company.id).where(Company.legal_name.contains(MARK)).limit(1)):
        return 0
    today = today or date.today()
    y = today.year

    a = Company(legal_name=f"Cedar Trail Outfitters LLC {MARK}", dba="Cedar Trail", entity_type="LLC", formation_state="TX", formation_date=date(y - 4, 10, 2), address="100 Sample Street", city="Dallas", state="TX", zip="75201",
                start_date=date(y - 3, 1, 1), year_end="12-31", nature="Online retailer of outdoor clothing and camping gear, sold on its own site and on a marketplace", categories=["physical", "clothing", "shipping"])
    a.presences = [Presence(state="TX", kind="office", start_date=date(y - 3, 1, 1), details="Head office and showroom"), Presence(state="NV", kind="warehouse", start_date=date(y - 1, 5, 1), details="Leased warehouse in Reno"),
                   Presence(state="KY", kind="fba_inventory", start_date=date(y - 2, 2, 1), details="Stock placed by the marketplace"), Presence(state="CO", kind="trade_show", days_per_year=3, details="One outdoor trade show a year"),
                   Presence(state="OR", kind="employee", start_date=date(y - 1, 9, 1), details="Remote designer")]
    a.locations = [Location(label="Primary address", kind="office", address="100 Sample Street", city="Dallas", state="TX", zip="75201"), Location(label="Reno warehouse", kind="warehouse", city="Reno", state="NV", zip="89502")]
    b = Company(legal_name=f"Northbeam Software Inc {MARK}", entity_type="C Corporation", formation_state="DE", formation_date=date(2020, 1, 15), city="Denver", state="CO", zip="80202", start_date=date(2020, 3, 1), year_end="12-31",
                nature="Subscription project software sold directly to businesses", categories=["saas", "consulting"])
    b.presences = [Presence(state="CO", kind="office", start_date=date(2020, 3, 1)), Presence(state="NY", kind="employee", start_date=date(y - 1, 3, 1), details="Two remote engineers"), Presence(state="WA", kind="employee", start_date=date(y, 2, 1), details="One sales employee")]
    b.locations = [Location(label="Primary address", kind="office", city="Denver", state="CO", zip="80202")]
    w = Company(legal_name=f"Harbor and Vale Wholesale Co {MARK}", entity_type="S Corporation", formation_state="GA", city="Savannah", state="GA", zip="31401", start_date=date(y - 3, 1, 1), year_end="06-30",
                nature="Wholesale kitchenware sold to retailers for resale", categories=["physical"])
    w.presences = [Presence(state="GA", kind="warehouse", start_date=date(y - 3, 1, 1)), Presence(state="SC", kind="representative", start_date=date(y - 1, 1, 1), details="Independent sales representative, calls on stores monthly")]
    w.locations = [Location(label="Savannah warehouse", kind="warehouse", city="Savannah", state="GA", zip="31401")]
    db.add_all([a, b, w])
    db.flush()

    _sales(db, a, today, {
        "TX": (42000, 0.008, 0.35, 0.96, 95, 0.0825), "CA": (24000, 0.018, 0.5, 0.97, 95, 0.0875), "NY": (6500, 0.012, 0.55, 0.7, 90, None), "FL": (6200, 0.014, 0.4, 0.97, 90, None), "NV": (2600, 0.01, 0.3, 0.98, 90, None),
        "PA": (7800, 0.011, 0.45, 0.55, 95, None), "OH": (6100, 0.012, 0.45, 0.97, 90, None), "WA": (7900, 0.012, 0.5, 0.97, 95, None), "CO": (5200, 0.011, 0.5, 0.96, 90, None), "IL": (7600, 0.009, 0.6, 0.97, 90, None),
        "GA": (4300, 0.013, 0.5, 0.97, 85, None), "NC": (6100, 0.008, 0.4, 0.97, 85, None), "KY": (900, 0.01, 1.0, 0.98, 80, None), "TN": (3900, 0.012, 0.5, 0.97, 85, None), "AZ": (5600, 0.01, 0.5, 0.97, 90, None),
        "OR": (4100, 0.012, 0.4, 0.0, 95, None), "MA": (3900, 0.01, 0.5, 0.5, 95, None), "MI": (3800, 0.01, 0.5, 0.97, 85, None), "MT": (900, 0.01, 0.4, 0.0, 95, None), "VA": (3500, 0.011, 0.5, 0.97, 85, None)})
    _sales(db, b, today, {
        "CO": (21000, 0.02, 0, 0.0, 450, None), "NY": (16000, 0.022, 0, 1.0, 450, None), "TX": (17000, 0.025, 0, 0.8, 450, None), "CA": (26000, 0.024, 0, 0.0, 450, None), "WA": (7000, 0.02, 0, 1.0, 450, None),
        "PA": (5200, 0.018, 0, 1.0, 450, None), "MA": (6900, 0.02, 0, 1.0, 450, None), "UT": (3200, 0.02, 0, 1.0, 450, None), "FL": (6800, 0.02, 0, 0.0, 450, None), "CT": (3300, 0.018, 0, 1.0, 450, None)}, services=1.0)
    _sales(db, w, today, {"GA": (52000, 0.004, 0, 1.0, 2100, 0.07), "SC": (21000, 0.004, 0, 1.0, 1900, None), "FL": (34000, 0.005, 0, 1.0, 2200, None), "NC": (12500, 0.003, 0, 1.0, 1900, None), "TN": (9800, 0.004, 0, 1.0, 1700, None)}, resale=0.94)
    db.flush()

    db.add_all([
        Registration(company_id=a.id, state="TX", status="Active", application_date=date(y - 4, 11, 10), approval_date=date(y - 4, 11, 28), permit_number="SAMPLE-TX-001", effective_date=date(y - 3, 1, 1), collection_started=date(y - 3, 1, 1),
                     filing_frequency="Quarterly", average_local_rate=Decimal("0.02"), checklist={"EIN confirmation letter": True, "Permit saved": True}),
        Registration(company_id=a.id, state="CA", status="Active", application_date=date(y - 1, 3, 3), approval_date=date(y - 1, 3, 20), permit_number="SAMPLE-CA-002", effective_date=date(y - 1, 4, 1), collection_started=date(y - 1, 4, 1),
                     filing_frequency="Quarterly", average_local_rate=Decimal("0.015")),
        Registration(company_id=a.id, state="WA", status="Submitted", application_date=add_months(today, -1), reference="SAMPLE-APP-77"),
        Registration(company_id=b.id, state="NY", status="Active", permit_number="SAMPLE-NY-010", approval_date=date(y, 5, 20), effective_date=date(y, 6, 1), filing_frequency="Quarterly", average_local_rate=Decimal("0.045")),
        Registration(company_id=w.id, state="GA", status="Active", permit_number="SAMPLE-GA-100", effective_date=date(y - 3, 1, 1), collection_started=date(y - 3, 1, 1), filing_frequency="Monthly", average_local_rate=Decimal("0.03")),
    ])
    db.commit()

    # Mark older periods as filed and paid, leaving the most recent ones open.
    from ..engine.filings import company_calendar
    for c, keep in ((a, 3), (b, 1), (w, 2)):
        db.refresh(c)
        rows = company_calendar(db, c, today)["rows"]
        for st in {r["state"] for r in rows}:
            mine = [r for r in rows if r["state"] == st]
            for r in mine[:-keep] if len(mine) > keep else []:
                amount = max(r["liability"] or Decimal(0), r["tax_collected"] or Decimal(0))
                on = r["due"] or r["period_end"]
                db.add(TaxReturn(company_id=c.id, state=st, period_start=r["period_start"], period_end=r["period_end"], filed_on=on, confirmation="SAMPLE", paid=amount, paid_on=on))
    db.commit()
    return 3


if __name__ == "__main__":
    from ..db import SessionLocal
    with SessionLocal() as session:
        n = load_demo(session)
    print(f"Added {n} sample clients" if n else "Sample clients are already loaded")
