from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
                        LargeBinary, Numeric, String, Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

Money = Numeric(16, 2)


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20))  # admin | staff | client (read only)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Raised on password change or deactivation, which ends every open session.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("role in ('admin','staff','client')", name="user_role"),)


class CompanyAccess(Base):
    __tablename__ = "company_access"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(300))
    dba: Mapped[str | None] = mapped_column(String(300))
    entity_type: Mapped[str] = mapped_column(String(40))
    ein: Mapped[str | None] = mapped_column(String(10))
    formation_state: Mapped[str | None] = mapped_column(String(2))
    formation_date: Mapped[date | None] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(10))
    start_date: Mapped[date | None] = mapped_column(Date)
    year_end: Mapped[str | None] = mapped_column(String(5))  # MM-DD
    nature: Mapped[str | None] = mapped_column(Text)
    categories: Mapped[list[str]] = mapped_column(JSONB, default=list)
    website: Mapped[str | None] = mapped_column(String(300))
    contact_name: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    alert_levels: Mapped[list[int]] = mapped_column(JSONB, default=lambda: [50, 75, 90, 100])
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    presences: Mapped[list["Presence"]] = relationship(cascade="all, delete-orphan", order_by="Presence.state")
    locations: Mapped[list["Location"]] = relationship(cascade="all, delete-orphan", order_by="Location.id")


class Location(Base):
    """Offices and warehouses that goods can ship from. Used for origin sourcing."""
    __tablename__ = "locations"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(30))  # office | warehouse | store | other
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(10))


class Presence(Base):
    __tablename__ = "presences"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    state: Mapped[str] = mapped_column(String(2))
    kind: Mapped[str] = mapped_column(String(40))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    days_per_year: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[str | None] = mapped_column(Text)


class SalesRecord(Base):
    __tablename__ = "sales_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(2))
    period_type: Mapped[str] = mapped_column(String(10))  # month | quarter | year
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    gross_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    taxable_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    exempt_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    wholesale_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    resale_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    nontaxable_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    transactions: Mapped[int] = mapped_column(Integer, default=0)
    marketplace_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    direct_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    other_sales: Mapped[Decimal] = mapped_column(Money, default=0)
    returns: Mapped[Decimal] = mapped_column(Money, default=0)
    # Optional splits. NULL means "not provided", which the engine treats as a range, not as zero.
    marketplace_taxable: Mapped[Decimal | None] = mapped_column(Money)
    marketplace_transactions: Mapped[int | None] = mapped_column(Integer)
    service_digital_sales: Mapped[Decimal | None] = mapped_column(Money)
    tax_collected: Mapped[Decimal | None] = mapped_column(Money)
    marketplace_tax_collected: Mapped[Decimal | None] = mapped_column(Money)
    tax_liability: Mapped[Decimal | None] = mapped_column(Money)  # computed by the client's own tax engine
    category: Mapped[str | None] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(30), default="manual")
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    __table_args__ = (UniqueConstraint("company_id", "state", "period_start", "period_end", name="uq_sales_period"),
                      Index("ix_sales_company_state", "company_id", "state"))


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20))  # summary | transactions
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_error: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SalesTransaction(Base):
    __tablename__ = "sales_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"))
    transaction_id: Mapped[str] = mapped_column(String(120))
    txn_date: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(10))
    channel: Mapped[str] = mapped_column(String(20))  # direct | marketplace | other
    sale_type: Mapped[str] = mapped_column(String(20))  # taxable | exempt | wholesale | resale | nontaxable
    category: Mapped[str | None] = mapped_column(String(60))
    amount: Mapped[Decimal] = mapped_column(Money)
    refund: Mapped[Decimal] = mapped_column(Money, default=0)
    tax_collected: Mapped[Decimal] = mapped_column(Money, default=0)
    __table_args__ = (UniqueConstraint("company_id", "transaction_id", name="uq_txn"),
                      Index("ix_txn_company_state_date", "company_id", "state", "txn_date"))


class StateRule(Base):
    """One version of one rule. Rows are never edited: a change is a new row (see engine/rules.py)."""
    __tablename__ = "state_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(2))
    category: Mapped[str] = mapped_column(String(30))
    key: Mapped[str] = mapped_column(String(60), default="")
    value: Mapped[dict[str, Any]] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(Integer, default=1)
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    confidence: Mapped[str] = mapped_column(String(12))  # VERIFIED | SECONDARY | UNVERIFIED
    source_name: Mapped[str | None] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(Text)
    source_date: Mapped[date | None] = mapped_column(Date)
    verified_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    signed_off_by: Mapped[str | None] = mapped_column(String(255))
    signed_off_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[int | None] = mapped_column(ForeignKey("state_rules.id"))
    created_by: Mapped[str] = mapped_column(String(255), default="seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index("ix_rules_lookup", "category", "state", "key", "effective_from"),
                      UniqueConstraint("state", "category", "key", "version", name="uq_rule_version"),
                      CheckConstraint("confidence in ('VERIFIED','SECONDARY','UNVERIFIED')", name="rule_confidence"))


class RateFile(Base):
    """One load of an official rate file. Kept, so the library can show what was loaded and when."""
    __tablename__ = "rate_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(2), index=True)
    name: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text)
    rates: Mapped[int] = mapped_column(Integer)
    ranges: Mapped[int] = mapped_column(Integer, default=0)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RateArea(Base):
    """Which taxing jurisdictions cover a ZIP or a ZIP+4 range, from the states' boundary files."""
    __tablename__ = "rate_areas"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(2))
    zip: Mapped[str] = mapped_column(String(5))
    source: Mapped[str] = mapped_column(String(1))  # Z = whole ZIP, 4 = ZIP+4 range, A = worked out from address records
    low: Mapped[int] = mapped_column(Integer)
    high: Mapped[int] = mapped_column(Integer)
    parts: Mapped[str] = mapped_column(Text)  # rate codes, such as "00:119,01:41000"
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    __table_args__ = (Index("ix_area_zip", "state", "zip"),)


class LocalRate(Base):
    __tablename__ = "local_rates"
    id: Mapped[int] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(2))
    zip: Mapped[str | None] = mapped_column(String(5))
    city: Mapped[str | None] = mapped_column(String(120))
    county: Mapped[str | None] = mapped_column(String(120))
    # Rows with the same area are added together. Empty for rows an administrator uploaded.
    area: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10))  # county | city | district | other
    jurisdiction: Mapped[str] = mapped_column(String(200))
    code: Mapped[str | None] = mapped_column(String(40))
    rate: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    food_rate: Mapped[Decimal | None] = mapped_column(Numeric(8, 6))  # only where the source gives one
    file_id: Mapped[int | None] = mapped_column(ForeignKey("rate_files.id"))
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    verified_on: Mapped[date | None] = mapped_column(Date)
    confidence: Mapped[str] = mapped_column(String(12), default="UNVERIFIED")
    __table_args__ = (Index("ix_local_zip", "state", "zip"), Index("ix_local_city", "state", "city"), Index("ix_local_code", "state", "code"))


class Registration(Base):
    __tablename__ = "registrations"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(30), default="Not Started")
    application_date: Mapped[date | None] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(120))
    approval_date: Mapped[date | None] = mapped_column(Date)
    permit_number: Mapped[str | None] = mapped_column(String(120))
    effective_date: Mapped[date | None] = mapped_column(Date)
    collection_started: Mapped[date | None] = mapped_column(Date)
    cancelled_date: Mapped[date | None] = mapped_column(Date)
    filing_frequency: Mapped[str | None] = mapped_column(String(20))
    first_return_due: Mapped[date | None] = mapped_column(Date)
    average_local_rate: Mapped[Decimal | None] = mapped_column(Numeric(8, 6))
    checklist: Mapped[dict[str, bool]] = mapped_column(JSONB, default=dict)
    notes: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("company_id", "state", name="uq_registration"),)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    state: Mapped[str | None] = mapped_column(String(2))
    filename: Mapped[str] = mapped_column(String(300))
    size: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_by: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TaxReturn(Base):
    __tablename__ = "tax_returns"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(String(2))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    filed_on: Mapped[date | None] = mapped_column(Date)
    confirmation: Mapped[str | None] = mapped_column(String(120))
    liability_override: Mapped[Decimal | None] = mapped_column(Money)
    tax_collected: Mapped[Decimal | None] = mapped_column(Money)
    credits: Mapped[Decimal] = mapped_column(Money, default=0)
    paid: Mapped[Decimal] = mapped_column(Money, default=0)
    paid_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("company_id", "state", "period_start", "period_end", name="uq_return"),)


class AlertAck(Base):
    __tablename__ = "alert_acks"
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    alert_key: Mapped[str] = mapped_column(String(200), primary_key=True)
    acknowledged_by: Mapped[str] = mapped_column(String(255))
    acknowledged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AnalysisSnapshot(Base):
    __tablename__ = "analysis_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    states: Mapped[list[Any]] = mapped_column(JSONB)
    created_by: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    user_email: Mapped[str] = mapped_column(String(255))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
