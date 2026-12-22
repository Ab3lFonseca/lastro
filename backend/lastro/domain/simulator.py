"""Projeção mensal de patrimônio e renda. Tudo aqui é hipótese do usuário, nunca previsão."""

from dataclasses import dataclass
from decimal import Decimal, localcontext

ONE = Decimal(1)
ZERO = Decimal(0)
MONTHS = 12


@dataclass(frozen=True, slots=True)
class Assumptions:
    """Taxas anuais em fração (0.06 = 6% ao ano)."""

    initial: Decimal
    monthly: Decimal
    years: int
    price_return: Decimal
    income_yield: Decimal
    long_run_yield: Decimal
    inflation: Decimal
    contribution_growth: Decimal = ZERO
    # Anos até o rendimento inicial chegar ao de longo prazo, em linha reta.
    convergence_years: int = 5
    reinvest: bool = True
    # Imposto médio sobre proventos (JCP na fonte; dividendos e FII podem ser isentos).
    income_tax: Decimal = ZERO
    trade_cost: Decimal = ZERO
    annual_cost: Decimal = ZERO
    target_income: Decimal | None = None


@dataclass(frozen=True, slots=True)
class YearPoint:
    year: int
    invested: Decimal
    value: Decimal
    value_real: Decimal
    income_month: Decimal
    income_month_real: Decimal
    income_accumulated: Decimal
    income_yield: Decimal


@dataclass(frozen=True, slots=True)
class Projection:
    points: list[YearPoint]
    # Mês em que a renda líquida real atinge a meta; None se não atinge no prazo.
    target_month: int | None


def _yield_at(a: Assumptions, month: int) -> Decimal:
    span = a.convergence_years * MONTHS
    if span <= 0 or month >= span:
        return a.long_run_yield
    return a.income_yield + (a.long_run_yield - a.income_yield) * month / span


def simulate(a: Assumptions) -> Projection:
    with localcontext(prec=34):
        monthly = lambda rate: (ONE + rate) ** (ONE / MONTHS)  # noqa: E731
        growth = monthly(a.price_return) * (ONE - a.annual_cost) ** (ONE / MONTHS)
        inflation = monthly(a.inflation)
        value = invested = a.initial
        deflator = ONE
        accumulated = ZERO
        target_month = None
        first = a.initial * _yield_at(a, 0) / MONTHS * (ONE - a.income_tax)
        points = [YearPoint(0, invested, value, value, first, first, ZERO, _yield_at(a, 0))]
        contribution = a.monthly
        for month in range(1, a.years * MONTHS + 1):
            if month > 1 and (month - 1) % MONTHS == 0:
                contribution *= ONE + a.contribution_growth
            # Aporte no início do mês; rendimento do mês pago no fim e reinvestido na mesma data.
            invested += contribution
            value += contribution * (ONE - a.trade_cost)
            current = _yield_at(a, month - 1)
            income = value * current / MONTHS * (ONE - a.income_tax)
            value *= growth
            accumulated += income
            if a.reinvest:
                value += income * (ONE - a.trade_cost)
            deflator *= inflation
            income_real = income / deflator
            if target_month is None and a.target_income and income_real >= a.target_income:
                target_month = month
            if month % MONTHS == 0:
                points.append(
                    YearPoint(
                        month // MONTHS,
                        invested,
                        value,
                        value / deflator,
                        income,
                        income_real,
                        accumulated,
                        current,
                    )
                )
        return Projection(points, target_month)
