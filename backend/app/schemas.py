import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from .engine.determination import REG_STATUSES
from .engine.periods import month_end
from .engine.physical import KINDS
from .engine.rules import CATEGORIES as RULE_CATEGORIES
from .importer import Bad, check_record
from .seed.common import STATES
from .seed.taxability import CATEGORIES

ENTITY_TYPES = ["LLC", "C Corporation", "S Corporation", "Partnership", "Sole Proprietorship", "Other"]
FREQUENCIES = ["Monthly", "Quarterly", "Semiannual", "Annual"]


def _one_of(allowed, what):
    def check(v):
        if v is not None and v not in allowed:
            raise ValueError(f"{what} is not on the list")
        return v
    return AfterValidator(check)


def _pattern(rx, message):
    def check(v):
        if v and not re.fullmatch(rx, v):
            raise ValueError(message)
        return v or None
    return AfterValidator(check)


def _url(v):
    if not v:
        return None
    if not re.match(r"https?://", v):
        if ":" in v.split("/")[0]:
            raise ValueError("Enter a web address that starts with https://")
        v = "https://" + v
    return v


State = Annotated[str, _one_of(STATES, "State")]
Zip = Annotated[str, _pattern(r"\d{5}(-\d{4})?", "ZIP code must be 5 digits, or 5+4")]
Email = Annotated[str, Field(max_length=255), _pattern(r"[^@\s]+@[^@\s]+\.[^@\s]+", "Enter a valid email address")]
Url = Annotated[str, AfterValidator(_url)]
Amount = Annotated[Decimal, Field(ge=0, lt=10**13)]
Category = Annotated[str, _one_of(CATEGORIES, "Category")]


class In(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class LoginIn(In):
    email: str
    password: str


class SetupIn(In):
    name: str = Field(min_length=1, max_length=200)
    email: Email = Field(min_length=3)
    password: str = Field(min_length=12, max_length=200)
    setup_token: str = ""


class UserIn(In):
    name: str = Field(min_length=1, max_length=200)
    email: Email = Field(min_length=3)
    password: str = Field(min_length=12, max_length=200)
    role: Literal["admin", "staff", "client"]
    company_ids: list[int] = []


class UserPatch(In):
    name: str | None = Field(None, min_length=1, max_length=200)
    role: Literal["admin", "staff", "client"] | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=12, max_length=200)
    company_ids: list[int] | None = None


class PasswordIn(In):
    current: str
    new: str = Field(min_length=12, max_length=200)


class PresenceIn(In):
    state: State
    kind: Annotated[str, _one_of(KINDS, "Presence type")]
    start_date: date | None = None
    end_date: date | None = None
    days_per_year: int | None = Field(None, ge=0, le=366)
    details: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("The end date is before the start date")
        return self


class LocationIn(In):
    label: str = Field(min_length=1, max_length=120)
    kind: Literal["office", "warehouse", "store", "other"] = "office"
    address: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=120)
    state: State
    zip: Zip | None = None


class CompanyBase(In):
    legal_name: str = Field(min_length=1, max_length=300)
    dba: str | None = Field(None, max_length=300)
    entity_type: Annotated[str, _one_of(ENTITY_TYPES, "Entity type")]
    ein: Annotated[str, _pattern(r"\d{2}-\d{7}", "EIN must look like 12-3456789")] | None = None
    formation_state: State | None = None
    formation_date: date | None = None
    address: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=120)
    state: State
    zip: Zip | None = None
    start_date: date | None = None
    year_end: Annotated[str, _pattern(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", "Year-end must look like 12-31")] | None = None
    nature: str | None = Field(None, max_length=5000)
    categories: list[Category] = []
    website: Url | None = Field(None, max_length=300)
    contact_name: str | None = Field(None, max_length=200)
    contact_email: Email | None = None
    contact_phone: str | None = Field(None, max_length=40)
    alert_levels: list[Annotated[int, Field(ge=1, le=100)]] = Field([50, 75, 90, 100], min_length=1, max_length=10)


class CompanyIn(CompanyBase):
    presences: list[PresenceIn] = []


class CompanyPut(CompanyBase):
    archived: bool = False


class SalesIn(In):
    state: State
    period_type: Literal["month", "quarter", "year"]
    period_start: date
    gross_sales: Amount
    taxable_sales: Amount
    exempt_sales: Amount = Decimal(0)
    wholesale_sales: Amount = Decimal(0)
    resale_sales: Amount = Decimal(0)
    nontaxable_sales: Amount = Decimal(0)
    transactions: int = Field(ge=0, le=2_000_000_000)
    marketplace_sales: Amount = Decimal(0)
    direct_sales: Amount = Decimal(0)
    other_sales: Amount = Decimal(0)
    returns: Amount = Decimal(0)
    marketplace_taxable: Amount | None = None
    marketplace_transactions: int | None = Field(None, ge=0, le=2_000_000_000)
    service_digital_sales: Amount | None = None
    tax_collected: Amount | None = None
    marketplace_tax_collected: Amount | None = None
    tax_liability: Amount | None = None
    category: Category | None = None

    @model_validator(mode="after")
    def consistent(self):
        p = self.period_start
        ok = p.day == 1 and {"month": True, "quarter": p.month in (1, 4, 7, 10), "year": p.month == 1}[self.period_type]
        if not ok:
            raise ValueError("The period does not start on the first day of a month, quarter or year")
        if p > date.today():
            raise ValueError("The period is in the future")
        try:
            check_record(self.model_dump())
        except Bad as e:
            raise ValueError(str(e)) from None
        return self

    @property
    def period_end(self) -> date:
        m = self.period_start.month + {"month": 0, "quarter": 2, "year": 11}[self.period_type]
        return month_end(self.period_start.replace(month=m))


class RegistrationIn(In):
    status: Annotated[str, _one_of(REG_STATUSES, "Status")] = "Not Started"
    application_date: date | None = None
    reference: str | None = Field(None, max_length=120)
    approval_date: date | None = None
    permit_number: str | None = Field(None, max_length=120)
    effective_date: date | None = None
    collection_started: date | None = None
    cancelled_date: date | None = None
    filing_frequency: Annotated[str, _one_of(FREQUENCIES, "Filing frequency")] | None = None
    first_return_due: date | None = None
    average_local_rate: Decimal | None = Field(None, ge=0, le=Decimal("0.2"))
    checklist: dict[str, bool] = {}
    notes: str | None = Field(None, max_length=5000)


class ReturnIn(In):
    state: State
    period_start: date
    period_end: date
    filed_on: date | None = None
    confirmation: str | None = Field(None, max_length=120)
    liability_override: Amount | None = None
    tax_collected: Amount | None = None
    credits: Amount = Decimal(0)
    paid: Amount = Decimal(0)
    paid_on: date | None = None
    notes: str | None = Field(None, max_length=5000)


class AckIn(In):
    key: str = Field(max_length=200)
    acknowledged: bool = True


class RuleIn(In):
    state: State
    category: Annotated[str, _one_of(RULE_CATEGORIES, "Rule category")]
    key: str = Field("", max_length=60)
    value: dict[str, Any]
    effective_from: date
    effective_to: date | None = None
    confidence: Literal["VERIFIED", "SECONDARY", "UNVERIFIED"]
    source_name: str | None = Field(None, max_length=300)
    source_url: Url | None = None
    source_date: date | None = None
    notes: str | None = Field(None, max_length=5000)


class AddressIn(In):
    state: State
    zip: Zip | None = None
    city: str | None = Field(None, max_length=120)
    county: str | None = Field(None, max_length=120)


class RateIn(In):
    ship_from: AddressIn
    ship_to: AddressIn
    category: Category
    amount: Amount
    date: date


class QuestionIn(In):
    question: str = Field(min_length=2, max_length=2000)
