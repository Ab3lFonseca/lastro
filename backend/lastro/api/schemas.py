import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TICKER_PATTERN = r"^[A-Z][A-Z0-9]{3}\d{1,2}$"
Ticker = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=TICKER_PATTERN)]
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")
]
Password = Annotated[str, StringConstraints(max_length=200)]
Amount = Annotated[Decimal, Field(ge=0, le=Decimal("1e12"), max_digits=22, decimal_places=8)]
Rate = Annotated[Decimal, Field(ge=Decimal("-0.5"), le=1, decimal_places=8)]
Fraction = Annotated[Decimal, Field(ge=0, le=1, decimal_places=8)]
Day = Annotated[dt.date, Field(ge=dt.date(1990, 1, 1), le=dt.date(2100, 1, 1))]
Kind = Literal[
    "BUY", "SELL", "SPLIT", "BONUS", "AMORTIZATION", "DIVIDEND", "JCP", "FII_INCOME", "OTHER_INCOME"
]
AssetKind = Literal["STOCK", "UNIT", "FII", "ETF", "BDR", "OTHER"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Setup(Input):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\x00]*$")
    ]
    password: Password


class Login(Input):
    password: Password


class PasswordChange(Input):
    current: Password
    new: Password


class MovementIn(Input):
    kind: Kind
    ticker: Ticker
    date: Day
    quantity: Amount | None = None
    unit_price: Amount | None = None
    factor: Amount | None = None
    amount: Amount | None = None
    costs: Amount = Decimal(0)
    tax: Amount = Decimal(0)
    broker: Text | None = None
    notes: Text | None = None


class ReverseIn(Input):
    reason: Text


class ItemEdit(Input):
    accept: bool
    data: MovementIn | None = None


class CommitIn(Input):
    ignore_review: bool = False


class EventIn(Input):
    ex_date: Day
    factor: Annotated[Decimal, Field(gt=0, le=10_000, decimal_places=8)]


class ManualPrice(Input):
    date: Day
    price: Annotated[Decimal, Field(gt=0, le=10_000_000, decimal_places=8)]


class AssetEdit(Input):
    kind: AssetKind
    name: Text


class OpportunityIn(Input):
    budget: Annotated[Decimal, Field(gt=0, le=10_000_000, decimal_places=2)]
    min_score: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)] = Decimal(60)
    max_asset: Annotated[Decimal, Field(gt=0, le=1, decimal_places=4)] = Decimal("0.15")
    max_sector: Annotated[Decimal, Field(gt=0, le=1, decimal_places=4)] = Decimal("0.35")
    max_assets: Annotated[int, Field(ge=1, le=20)] = 5
    fixed_cost: Annotated[Decimal, Field(ge=0, le=1000, decimal_places=2)] = Decimal(0)
    percent_cost: Annotated[Decimal, Field(ge=0, le=Decimal("0.05"), decimal_places=8)] = Decimal("0.0003")
    kinds: Annotated[list[Literal["STOCK", "UNIT", "FII"]], Field(min_length=1, max_length=3)] = [
        "STOCK",
        "UNIT",
        "FII",
    ]
    max_price_age: Annotated[int, Field(ge=1, le=30)] = 4
    include_flagged: bool = False
    only: Annotated[list[Ticker], Field(max_length=30)] | None = None


class Scenario(Input):
    price_return: Rate
    income_yield: Fraction
    long_run_yield: Fraction
    inflation: Annotated[Decimal, Field(ge=Decimal("-0.05"), le=1, decimal_places=8)]


class SimulationIn(Input):
    initial: Amount
    monthly: Amount
    contribution_growth: Rate = Decimal(0)
    years: Annotated[int, Field(ge=1, le=60)]
    convergence_years: Annotated[int, Field(ge=0, le=60)] = 5
    reinvest: bool = True
    income_tax: Fraction = Decimal(0)
    trade_cost: Annotated[Decimal, Field(ge=0, le=Decimal("0.1"), decimal_places=8)] = Decimal(0)
    annual_cost: Annotated[Decimal, Field(ge=0, le=Decimal("0.1"), decimal_places=8)] = Decimal(0)
    target_income: Amount | None = None
    scenarios: dict[Literal["conservative", "base", "optimistic"], Scenario]


class SaveSimulation(Input):
    name: Text
    params: SimulationIn


class BacktestIn(Input):
    start: Day
    end: Day
    top: Annotated[int, Field(ge=1, le=30)] = 10
    months: Literal[3, 6, 12] = 12
    cost: Annotated[Decimal, Field(ge=0, le=Decimal("0.05"), decimal_places=6)] = Decimal("0.001")


class RuleIn(Input):
    kind: Annotated[str, StringConstraints(max_length=24, pattern=r"^[a-z_]+$")]
    ticker: Ticker | None = None
    threshold: Annotated[Decimal, Field(ge=0, le=10_000_000, decimal_places=4)] | None = None


class RuleEdit(Input):
    enabled: bool | None = None
    threshold: Annotated[Decimal, Field(ge=0, le=10_000_000, decimal_places=4)] | None = None


class PreferencesIn(Input):
    theme: Literal["system", "light", "dark"] = "system"
    monthly_budget: Amount | None = None
    income_goal: Amount | None = None
    onboarded: bool = False
