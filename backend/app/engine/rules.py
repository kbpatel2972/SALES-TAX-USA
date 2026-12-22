"""Versioned rule library.

A rule row is never edited. A change adds a row:
  law change   the new row starts on a later date and the open row is closed the day before
  correction   the new row replaces a row with the same start date, which is marked superseded and kept
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import StateRule

CATEGORIES = ["ECONOMIC_NEXUS", "PHYSICAL_NEXUS", "STATE_RATE", "SOURCING", "TAXABILITY", "FILING", "PENALTY", "AUTHORITY"]


class RuleBook:
    """All current rule versions, loaded once per request."""

    def __init__(self, db: Session, categories: list[str] | None = None):
        q = select(StateRule).where(StateRule.superseded_by.is_(None))
        if categories:
            q = q.where(StateRule.category.in_(categories))
        self._rows: dict[tuple[str, str, str], list[StateRule]] = defaultdict(list)
        for r in db.scalars(q.order_by(StateRule.effective_from)):
            self._rows[(r.category, r.state, r.key)].append(r)

    def get(self, category: str, state: str, on: date, key: str = "") -> StateRule | None:
        found = None
        for r in self._rows.get((category, state, key), []):
            if r.effective_from <= on and (r.effective_to is None or r.effective_to >= on):
                found = r
        return found

    def all(self) -> list[StateRule]:
        return [r for rows in self._rows.values() for r in rows]


def rule_ref(r: StateRule | None) -> dict | None:
    if r is None:
        return None
    return {"id": r.id, "version": r.version, "confidence": r.confidence, "source_name": r.source_name, "source_url": r.source_url,
            "effective_from": r.effective_from, "effective_to": r.effective_to, "verified_on": r.verified_on,
            "signed_off_by": r.signed_off_by, "notes": r.notes}


def add_version(db: Session, *, state: str, category: str, key: str, value: dict, effective_from: date, effective_to: date | None,
                confidence: str, source_name: str | None, source_url: str | None, source_date: date | None, notes: str | None,
                created_by: str) -> StateRule:
    if confidence == "VERIFIED" and not source_url:
        raise ValueError("A verified rule needs an official source link.")
    if effective_to and effective_to < effective_from:
        raise ValueError("The end date is before the start date.")
    same = (StateRule.state == state, StateRule.category == category, StateRule.key == key)
    version = (db.scalar(select(func.max(StateRule.version)).where(*same)) or 0) + 1
    current = list(db.scalars(select(StateRule).where(*same, StateRule.superseded_by.is_(None)).order_by(StateRule.effective_from)
                              .with_for_update()))
    replaced = next((r for r in current if r.effective_from == effective_from), None)
    earlier = [r for r in current if r.effective_from < effective_from]
    later = [r for r in current if r.effective_from > effective_from]
    if later:
        latest_end = later[0].effective_from - timedelta(days=1)
        effective_to = min(effective_to, latest_end) if effective_to else latest_end
    row = StateRule(state=state, category=category, key=key, value=value, version=version, effective_from=effective_from,
                    effective_to=effective_to, confidence=confidence, source_name=source_name, source_url=source_url,
                    source_date=source_date, verified_on=date.today() if confidence == "VERIFIED" else None, notes=notes, created_by=created_by)
    if earlier and (earlier[-1].effective_to is None or earlier[-1].effective_to >= effective_from):
        earlier[-1].effective_to = effective_from - timedelta(days=1)
    db.add(row)
    db.flush()
    if replaced:
        replaced.superseded_by = row.id
    db.flush()
    return row


def sign_off(rule: StateRule, email: str) -> None:
    rule.signed_off_by = email
    rule.signed_off_at = datetime.now(timezone.utc)
