"""Simulação histórica da nota, sem informação futura.

Controles: a carteira é escolhida com dados recebidos até a data e executada no pregão seguinte;
o universo inclui companhias que depois saíram da bolsa; cada troca paga custo.
"""

import datetime as dt
import math
from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from lastro.domain.risk import TRADING_DAYS

STALE_DAYS = 15


@dataclass(slots=True)
class Rebalance:
    decided_on: dt.date
    executed_on: dt.date
    selected: list[str]
    turnover: float
    universe: int


@dataclass(slots=True)
class Result:
    dates: list[dt.date]
    strategy: list[float]
    benchmark: list[float]
    rebalances: list[Rebalance] = field(default_factory=list)
    lost_quotes: list[dict[str, str]] = field(default_factory=list)


def _at(series: Sequence[tuple[dt.date, float]], day: dt.date) -> tuple[dt.date, float] | None:
    index = bisect_right(series, day, key=lambda p: p[0]) - 1
    return series[index] if index >= 0 else None


def _price(series: Sequence[tuple[dt.date, float]], day: dt.date) -> float:
    point = _at(series, day)
    if point is None:
        raise ValueError("Ativo sem preço na data.")
    return point[1]


def run(
    calendar: Sequence[dt.date],
    decisions: Sequence[dt.date],
    select: Callable[[dt.date], tuple[list[str], int]],
    prices: Callable[[str], Sequence[tuple[dt.date, float]]],
    benchmark: Sequence[tuple[dt.date, float]],
    cost: float,
) -> Result:
    """`calendar` são os pregões; `prices` devolve séries já ajustadas por eventos."""
    result = Result([], [], [])
    execution: dict[dt.date, dt.date] = {}
    for decision in decisions:
        index = bisect_right(calendar, decision)
        if index < len(calendar):
            execution[calendar[index]] = decision
    cash, units = 1.0, dict[str, float]()
    series: dict[str, Sequence[tuple[dt.date, float]]] = {}
    base = None
    for day in calendar:
        for ticker in list(units):
            point = _at(series[ticker], day)
            assert point is not None
            if (day - point[0]).days > STALE_DAYS:
                # Saiu da bolsa: vira caixa pelo último preço. É otimista em caso de falência.
                cash += units.pop(ticker) * point[1]
                result.lost_quotes.append({"ticker": ticker, "last_price": point[0].isoformat()})
        value = cash + sum(q * _price(series[t], day) for t, q in units.items())
        if day in execution:
            decision = execution[day]
            chosen, universe = select(decision)
            for ticker in chosen:
                series[ticker] = prices(ticker)
            tradable = [t for t in chosen if (p := _at(series[t], day)) and (day - p[0]).days <= STALE_DAYS]
            old = {t: q * _price(series[t], day) / value for t, q in units.items()}
            target = {t: 1 / len(chosen) for t in tradable} if chosen else {}
            turnover = sum(abs(target.get(t, 0) - old.get(t, 0)) for t in target.keys() | old.keys())
            value *= 1 - turnover * cost
            units = {t: value * w / _price(series[t], day) for t, w in target.items()}
            cash = value * (1 - sum(target.values()))
            result.rebalances.append(Rebalance(decision, day, tradable, turnover, universe))
        if not result.rebalances:
            continue
        reference = _at(benchmark, day)
        if base is None and reference:
            base = reference[1]
        result.dates.append(day)
        result.strategy.append(value)
        result.benchmark.append(reference[1] / base if reference and base else math.nan)
    return result


def metrics(dates: Sequence[dt.date], values: Sequence[float]) -> dict[str, float | None]:
    if len(values) < 40 or any(math.isnan(v) for v in values):
        return {"total": None, "annual": None, "volatility": None, "drawdown": None}
    data = np.array(values)
    years = (dates[-1] - dates[0]).days / 365
    returns = np.diff(np.log(data))
    return {
        "total": float(data[-1] / data[0] - 1),
        "annual": float((data[-1] / data[0]) ** (1 / years) - 1),
        "volatility": float(np.std(returns, ddof=1) * math.sqrt(TRADING_DAYS)),
        "drawdown": float((data / np.maximum.accumulate(data) - 1).min()),
    }
