"""Load the seeded rule library. Safe to run again: existing rules are left alone."""
from datetime import date
from itertools import chain

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import LocalRate, StateRule
from .admin_rules import authority_rules, filing_rules, penalty_rules, physical_rules, rate_rules, sourcing_rules
from .common import VERIFIED_ON, V
from .nexus import NEXUS
from .taxability import taxability_rules


def _nexus():
    for st, versions in NEXUS.items():
        for r in versions:
            yield dict(state=st, category="ECONOMIC_NEXUS", key="", frm=r["from"], to=r["to"], conf=r["confidence"], name=r["name"], url=r["url"], notes=r["notes"] or None, value=r["value"])


MTA = "https://comptroller.texas.gov/taxes/sales/mta.php"
PA = "https://www.avalara.com/blog/en/north-america/2026/08/pennsylvania-changes-local-sales-tax-sourcing-rules-october-2026.html"
LOCAL = [  # A small starter set. Load the rest by CSV from each state's own rate files.
    ("TX", "Dallas", "city", "City of Dallas", None, "0.01", "https://comptroller.texas.gov/taxes/sales/", "UNVERIFIED"),
    ("TX", "Dallas", "district", "Dallas MTA (DART)", "3057994", "0.01", MTA, V),
    ("PA", "Philadelphia", "county", "Philadelphia", None, "0.02", PA, "SECONDARY"),
    ("PA", "Pittsburgh", "county", "Allegheny County", None, "0.01", PA, "SECONDARY"),
]


def load_rules(db: Session) -> int:
    have = set(db.execute(select(StateRule.state, StateRule.category, StateRule.key)).all())
    rows = sorted(chain(_nexus(), rate_rules(), sourcing_rules(), filing_rules(), penalty_rules(), authority_rules(), physical_rules(), taxability_rules()),
                  key=lambda r: (r["state"], r["category"], r["key"], r["frm"]))
    version: dict[tuple, int] = {}
    added = 0
    for r in rows:
        k = (r["state"], r["category"], r["key"])
        if k in have:
            continue
        version[k] = version.get(k, 0) + 1
        db.add(StateRule(state=r["state"], category=r["category"], key=r["key"], value=r["value"], version=version[k], effective_from=r["frm"], effective_to=r["to"],
                         confidence=r["conf"], source_name=r["name"], source_url=r["url"], verified_on=VERIFIED_ON if r["conf"] == V else None, notes=r["notes"]))
        added += 1
    if not db.scalar(select(LocalRate.id).limit(1)):
        for st, city, kind, name, code, rate, url, conf in LOCAL:
            db.add(LocalRate(state=st, city=city, kind=kind, jurisdiction=name, code=code, rate=rate, effective_from=date(2023, 1, 1), source_url=url, confidence=conf,
                             verified_on=VERIFIED_ON if conf == V else None))
    db.commit()
    return added


if __name__ == "__main__":
    from ..db import SessionLocal
    with SessionLocal() as session:
        print(f"Added {load_rules(session)} rules")
