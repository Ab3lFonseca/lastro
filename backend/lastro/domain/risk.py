"""Estatísticas de preço. Usa ponto flutuante: são estimativas, não valores monetários."""

import datetime as dt
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np

TRADING_DAYS = 252
# Variação diária além disso, sem evento cadastrado, quase sempre é desdobramento ou grupamento.
SUSPICIOUS_MOVE = 0.40


@dataclass(slots=True)
class PriceStats:
    observations: int = 0
    first: dt.date | None = None
    last: dt.date | None = None
    volatility: float | None = None
    max_drawdown: float | None = None
    worst_month: float | None = None
    change_12m: float | None = None
    beta: float | None = None
    fx_beta: float | None = None
    turnover_median: Decimal | None = None
    suspicious: list[dt.date] = field(default_factory=list)


def adjust(
    prices: Sequence[tuple[dt.date, Decimal]], events: Sequence[tuple[dt.date, Decimal]]
) -> list[tuple[dt.date, float]]:
    """Leva os preços à base atual de quantidade. Não ajusta por proventos em dinheiro."""
    pending = sorted(events)
    result = []
    for date, price in prices:
        divisor = math.prod(float(f) for d, f in pending if d > date)
        result.append((date, float(price) / divisor))
    return result


def _aligned_beta(series: dict[dt.date, float], reference: dict[dt.date, float]) -> float | None:
    """Beta de retornos semanais nas datas em comum."""
    common = sorted(series.keys() & reference.keys())[::5]
    if len(common) < 40:
        return None
    y = np.diff(np.log([series[d] for d in common]))
    x = np.diff(np.log([reference[d] for d in common]))
    variance = float(np.var(x, ddof=1))
    return float(np.cov(x, y, ddof=1)[0, 1] / variance) if variance > 0 else None


def price_stats(
    prices: Sequence[tuple[dt.date, Decimal]],
    events: Sequence[tuple[dt.date, Decimal]] = (),
    turnover: Sequence[Decimal | None] = (),
    market: Sequence[tuple[dt.date, float]] = (),
    dollar: Sequence[tuple[dt.date, float]] = (),
) -> PriceStats:
    if not prices:
        return PriceStats()
    adjusted = adjust(prices, events)
    dates = [d for d, _ in adjusted]
    values = np.array([v for _, v in adjusted])
    stats = PriceStats(observations=len(values), first=dates[0], last=dates[-1])
    known = [t for t in turnover[-60:] if t is not None]
    if len(known) >= 20:
        stats.turnover_median = sorted(known)[len(known) // 2]
    if len(values) < 2:
        return stats
    returns = np.diff(np.log(values))
    unusual = np.abs(np.exp(returns) - 1) > SUSPICIOUS_MOVE
    stats.suspicious = [dates[i + 1] for i in np.flatnonzero(unusual)]
    if stats.suspicious:
        # Sem saber o fator, qualquer estatística que atravesse o salto estaria errada.
        cut = dates.index(stats.suspicious[-1])
        dates, values, returns = dates[cut:], values[cut:], returns[cut:]
    recent = returns[-TRADING_DAYS:]
    if len(recent) >= 40:
        stats.volatility = float(np.std(recent, ddof=1) * math.sqrt(TRADING_DAYS))
    if len(values) >= 120:
        stats.max_drawdown = float((values / np.maximum.accumulate(values) - 1).min())
        stats.worst_month = float((values[21:] / values[:-21] - 1).min())
    year_ago = dates[-1] - dt.timedelta(days=365)
    if dates[0] <= year_ago:
        base = max(i for i, d in enumerate(dates) if d <= year_ago)
        stats.change_12m = float(values[-1] / values[base] - 1)
    own = dict(zip(dates, values.tolist(), strict=True))
    stats.beta = _aligned_beta(own, dict(market))
    stats.fx_beta = _aligned_beta(own, dict(dollar))
    return stats
