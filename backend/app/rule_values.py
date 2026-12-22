"""Shape of the `value` stored for each rule category. Applied to every rule an administrator enters."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .engine.physical import KINDS
from .seed.taxability import CATEGORIES
from .schemas import FREQUENCIES, Url


class V(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(V):
    type: Literal["SAME_DAY", "NEXT_DAY", "DAYS", "NTH_MONTH", "MONTH_BEGINNING_AFTER_DAYS", "MONTH_WITHIN_DAYS", "APRIL_1", "EARLIER_JAN1_OR_DAYS"]
    days: int | None = Field(None, ge=0, le=730)
    n: int | None = Field(None, ge=0, le=24)

    @model_validator(mode="after")
    def complete(self):
        if self.type in ("DAYS", "MONTH_BEGINNING_AFTER_DAYS", "MONTH_WITHIN_DAYS", "EARLIER_JAN1_OR_DAYS") and self.days is None:
            raise ValueError("this start rule needs a number of days")
        if self.type == "NTH_MONTH" and self.n is None:
            raise ValueError("this start rule needs a number of months")
        return self


class EconomicNexus(V):
    sales: Decimal = Field(gt=0)
    sales_op: Literal["gt", "gte"]
    txns: int | None = Field(None, gt=0)
    txns_op: Literal["gt", "gte"] | None = "gte"
    join: Literal["AND", "OR"] | None = None
    period: Literal["PREV_OR_CURR_CY", "PREV_CY", "ROLLING_12M", "ROLLING_12M_QTR", "CT_SEP_30", "NY_4_QTRS"]
    basis: Literal["GROSS", "RETAIL", "TAXABLE"]
    basis_alt: Literal["GROSS", "RETAIL", "TAXABLE"] | None = None
    marketplace: Literal["INCLUDE", "EXCLUDE"]
    goods_only: bool = False
    start: Start
    register_days: int | None = Field(None, ge=0, le=730)
    exclusions: list[str] = []
    confidence_by_field: dict[str, Literal["VERIFIED", "SECONDARY", "UNVERIFIED"]] = {}

    @model_validator(mode="after")
    def complete(self):
        if self.txns and not self.join:
            raise ValueError("say whether both tests (AND) or either test (OR) must be met")
        return self


class StateRate(V):
    rate: Decimal = Field(ge=0, le=Decimal("0.2"))
    uniform: bool
    has_tax: bool


class Sourcing(V):
    intrastate: Literal["ORIGIN", "DESTINATION", "MIXED"]
    interstate: Literal["DESTINATION", "ORIGIN"]


class Taxability(V):
    treatment: Literal["YES", "NO", "CONDITIONAL"]
    state_rate: Decimal | None = Field(None, ge=0, le=Decimal("0.2"))


class Filing(V):
    day: int | Literal["LAST"]
    quarterly_day: int | Literal["LAST"]
    annual: tuple[int, int] | None = None
    roll: Literal["NEXT", "PRECEDING"]
    frequencies: list[Literal["Monthly", "Quarterly", "Semiannual", "Annual"]] = FREQUENCIES
    quarters: Literal["CALENDAR", "NY"] = "CALENDAR"
    payment_day: int | None = Field(None, ge=1, le=31)
    payment_preceding_business_day: bool = False
    day_overrides: dict[str, int] = {}
    zero_return: Literal["YES", "NO", "CONFIRM"] = "CONFIRM"
    frequency_note: str = ""

    @model_validator(mode="after")
    def real_days(self):
        days = [self.day, self.quarterly_day, *self.day_overrides.values()]
        if any(d != "LAST" and not 1 <= d <= 31 for d in days):
            raise ValueError("due days must be 1 to 31, or LAST")
        if self.annual and not (1 <= self.annual[0] <= 12 and 1 <= self.annual[1] <= (28 if self.annual[0] == 2 else 30 if self.annual[0] in (4, 6, 9, 11) else 31)):
            raise ValueError("the annual due date must be a real month and day")
        return self


class Penalty(V):
    late_filing: str
    late_payment: str
    interest: str


class Authority(V):
    name: str | None = None
    website: Url | None = None
    register_url: Url | None = None
    file_url: Url | None = None
    pay_url: Url | None = None


class Physical(V):
    result: Literal["ESTABLISHED", "REVIEW", "NONE"]
    implication: str = Field(min_length=1)
    info_needed: list[str] = []


MODELS = {"ECONOMIC_NEXUS": EconomicNexus, "STATE_RATE": StateRate, "SOURCING": Sourcing, "TAXABILITY": Taxability, "FILING": Filing, "PENALTY": Penalty,
          "AUTHORITY": Authority, "PHYSICAL_NEXUS": Physical}
KEYS = {"TAXABILITY": set(CATEGORIES), "PHYSICAL_NEXUS": set(KINDS)}


def clean(category: str, key: str, value: dict) -> dict:
    if key not in KEYS.get(category, {""}):
        raise ValueError("The rule key does not fit this category.")
    try:
        out = MODELS[category].model_validate(value).model_dump(mode="json")
    except ValidationError as e:
        first = e.errors()[0]
        raise ValueError(f"{'.'.join(map(str, first['loc'])) or 'Rule'}: {first['msg']}") from None
    if category == "ECONOMIC_NEXUS":
        out["sales"] = int(float(out["sales"])) if float(out["sales"]).is_integer() else out["sales"]
        out["start"] = {k: v for k, v in out["start"].items() if v is not None}
    return out
