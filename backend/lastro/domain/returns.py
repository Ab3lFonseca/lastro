"""Rentabilidade da carteira: TWR, TIR e série diária de patrimônio."""

import datetime as dt
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from lastro.domain.ledger import ZERO, CashFlow, Entry, Position, apply, effective


@dataclass(frozen=True, slots=True)
class DayValue:
    date: dt.date
    value: Decimal
    invested: Decimal
    income: Decimal
    twr: Decimal
    # Ativos sem cotação até a data, avaliados pelo custo. O número é estimativa.
    estimated: tuple[str, ...]


def xirr(flows: Iterable[tuple[dt.date, Decimal]]) -> float | None:
    """TIR anual (base 365 dias). Devolve None quando não existe solução única confiável."""
    data = sorted((d, float(v)) for d, v in flows if v)
    if len(data) < 2 or not (any(v < 0 for _, v in data) and any(v > 0 for _, v in data)):
        return None
    start = data[0][0]
    if (data[-1][0] - start).days < 1:
        return None

    def npv(rate: float) -> float:
        return sum(v / (1 + rate) ** ((d - start).days / 365) for d, v in data)

    # Varre a faixa procurando troca de sinal: bisseção é lenta, mas não diverge como Newton.
    grid = [-0.9999, -0.99, -0.9, -0.5, 0.0, 0.5, 1.0, 5.0, 10.0, 100.0, 1000.0]
    brackets = [(a, b) for a, b in zip(grid, grid[1:], strict=False) if npv(a) * npv(b) <= 0]
    if len(brackets) != 1:
        return None
    low, high = brackets[0]
    low_value = npv(low)
    for _ in range(200):
        middle = (low + high) / 2
        value = npv(middle)
        if low_value * value <= 0:
            high = middle
        else:
            low, low_value = middle, value
        if high - low < 1e-10:
            break
    return (low + high) / 2


class PriceBook:
    """Último preço conhecido até uma data, trazido para a base de quantidade daquela data."""

    def __init__(self, prices: Mapping[str, Sequence[tuple[dt.date, Decimal]]]):
        self._dates = {t: [d for d, _ in rows] for t, rows in prices.items()}
        self._values = {t: [v for _, v in rows] for t, rows in prices.items()}

    def at(
        self, ticker: str, date: dt.date, factors: Iterable[tuple[dt.date, Decimal]] = ()
    ) -> tuple[dt.date, Decimal] | None:
        dates = self._dates.get(ticker)
        if not dates:
            return None
        index = bisect_right(dates, date) - 1
        if index < 0:
            return None
        priced_on, value = dates[index], self._values[ticker][index]
        for event_date, factor in factors:
            if priced_on < event_date <= date:
                value /= factor
        return priced_on, value


def _value(positions: Mapping[str, Position], prices: PriceBook, day: dt.date) -> tuple[Decimal, list[str]]:
    total = ZERO
    estimated = []
    for position in positions.values():
        if not position.quantity:
            continue
        price = prices.at(position.ticker, day, position.factors)
        if price is None:
            estimated.append(position.ticker)
            total += position.cost
        else:
            total += position.quantity * price[1]
    return total, estimated


def daily_values(entries: Iterable[Entry], prices: PriceBook, end: dt.date) -> list[DayValue]:
    """Série diária. O TWR encadeia, em cada dia:

    1. a variação do que já estava na carteira, avaliado pelo fechamento do dia;
    2. o efeito das operações do dia (custos, preço executado x fechamento e proventos).
    """
    ordered = effective(entries)
    if not ordered:
        return []
    by_day: dict[dt.date, list[Entry]] = defaultdict(list)
    for entry in ordered:
        by_day[entry.date].append(entry)
    positions: dict[str, Position] = {}
    result: list[DayValue] = []
    invested = ZERO
    previous = ZERO
    index = Decimal(1)
    day = ordered[0].date
    while day <= end:
        entries_today = by_day.get(day, [])
        # Eventos sem dinheiro vêm primeiro na ordenação e não são operações.
        events = [e for e in entries_today if e.kind in {"SPLIT", "BONUS"}]
        trades = [e for e in entries_today if e.kind not in {"SPLIT", "BONUS"}]
        for entry in events:
            apply(positions.setdefault(entry.ticker, Position(entry.ticker)), entry)
        if day.weekday() < 5 or entries_today or day == end:
            held, _ = _value(positions, prices, day)
            if previous > 0:
                index *= held / previous
            flows: list[CashFlow] = []
            for entry in trades:
                position = positions.setdefault(entry.ticker, Position(entry.ticker))
                if flow := apply(position, entry):
                    flows.append(flow)
            value, estimated = _value(positions, prices, day)
            inflow = -sum((f.amount for f in flows if f.amount < 0), ZERO)
            outflow = sum((f.amount for f in flows if f.amount > 0), ZERO)
            if flows and held + inflow > 0:
                index *= (value + outflow) / (held + inflow)
            invested += inflow - sum((f.amount for f in flows if f.kind in {"SELL", "AMORTIZATION"}), ZERO)
            income = sum((p.income for p in positions.values()), ZERO)
            result.append(DayValue(day, value, invested, income, index - 1, tuple(sorted(estimated))))
            previous = value
        day += dt.timedelta(days=1)
    return result
