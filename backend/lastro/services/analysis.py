"""Monta o contexto de cada ativo a partir do banco, analisa e guarda o resultado."""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import numpy as np
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from lastro.db import transaction
from lastro.domain import scoring
from lastro.domain.fundamentals import FilingData, Fundamentals
from lastro.domain.methodology import VERSION
from lastro.domain.risk import adjust, price_stats
from lastro.logs import log
from lastro.models import Analysis, Asset, Fact, Filing, FundMonth, MacroPoint, Price, PriceEvent
from lastro.services.collect import today, tracked_tickers
from lastro.services.portfolio import BENCHMARK, SOURCE_PRIORITY, current_prices, events_of

PRICE_WINDOW = dt.timedelta(days=365 * 5)
ANALYZED_KINDS = ("STOCK", "UNIT", "FII")


@dataclass(slots=True)
class DataSet:
    """Dados de muitos ativos carregados de uma vez, para analisar em lote ou em várias datas."""

    assets: dict[str, Asset]
    filings: dict[str, list[FilingData]] = field(default_factory=dict)
    funds: dict[str, list[scoring.FundPoint]] = field(default_factory=dict)
    fund_received: dict[tuple[str, dt.date], dt.date | None] = field(default_factory=dict)
    prices: dict[str, list[tuple[dt.date, Decimal, Decimal | None, str]]] = field(default_factory=dict)
    events: dict[str, list[tuple[dt.date, Decimal]]] = field(default_factory=dict)
    market: list[tuple[dt.date, float]] = field(default_factory=list)
    dollar: list[tuple[dt.date, float]] = field(default_factory=list)


def load_filings(
    s: Session, cnpjs: Iterable[str], quarterly_since: dt.date | None
) -> dict[str, list[FilingData]]:
    query = select(Filing).where(Filing.cnpj.in_(list(cnpjs)))
    if quarterly_since:
        query = query.where(or_(Filing.doc == "DFP", Filing.ref_date >= quarterly_since))
    filings = {f.id: f for f in s.scalars(query)}
    facts: dict[int, dict[tuple[str, str], Decimal]] = defaultdict(dict)
    rows = select(Fact.filing_id, Fact.metric, Fact.basis, Fact.value).where(
        Fact.filing_id.in_(list(filings))
    )
    for filing_id, metric, basis, value in s.execute(rows):
        facts[filing_id][metric, basis] = value
    result: dict[str, list[FilingData]] = defaultdict(list)
    for identifier, f in filings.items():
        result[f.cnpj].append(
            FilingData(
                f.doc, f.ref_date, f.received_at, f.version, facts[identifier], tuple(f.warnings), f.link
            )
        )
    return result


def load_dataset(
    s: Session, tickers: Sequence[str], *, since: dt.date, quarterly_since: dt.date | None = None
) -> DataSet:
    assets = {a.ticker: a for a in s.scalars(select(Asset).where(Asset.ticker.in_(tickers)))}
    data = DataSet(assets)
    data.filings = load_filings(
        s, {a.cnpj for a in assets.values() if a.cnpj and a.kind in {"STOCK", "UNIT"}}, quarterly_since
    )
    funds = [a.cnpj for a in assets.values() if a.kind == "FII" and a.cnpj]
    months = select(FundMonth).where(FundMonth.cnpj.in_(funds)).order_by(FundMonth.cnpj, FundMonth.ref_date)
    for m in s.scalars(months):
        data.funds.setdefault(m.cnpj, []).append(
            scoring.FundPoint(m.ref_date, m.nav_per_share, m.dividend_yield, m.nav, m.holders)
        )
        data.fund_received[m.cnpj, m.ref_date] = m.received_at
    rows = (
        select(Price.ticker, Price.date, Price.close, Price.turnover, Price.source)
        .where(Price.ticker.in_([*tickers, BENCHMARK]), Price.date >= since)
        .ext(distinct_on(Price.ticker, Price.date))
        .order_by(Price.ticker, Price.date, SOURCE_PRIORITY)
    )
    for ticker, date, close, turnover, source in s.execute(rows):
        data.prices.setdefault(ticker, []).append((date, close, turnover, source))
    data.events = events_of(s, [*tickers, BENCHMARK])
    benchmark = [(d, c) for d, c, _, _ in data.prices.get(BENCHMARK, [])]
    data.market = adjust(benchmark, data.events.get(BENCHMARK, []))
    dollar = (
        select(MacroPoint.date, MacroPoint.value)
        .where(MacroPoint.series == "USD", MacroPoint.date >= since)
        .order_by(MacroPoint.date)
    )
    data.dollar = [(d, float(v)) for d, v in s.execute(dollar)]
    return data


def context(
    data: DataSet, ticker: str, as_of: dt.date, price: scoring.PriceInput | None = None
) -> scoring.Context:
    """Contexto do ativo como ele seria visto em `as_of`."""
    asset = data.assets[ticker]
    cutoff = as_of - PRICE_WINDOW
    rows = [r for r in data.prices.get(ticker, []) if cutoff <= r[0] <= as_of]
    events = [e for e in data.events.get(ticker, []) if e[0] <= as_of]
    if price is None and rows:
        price = scoring.PriceInput(rows[-1][1], rows[-1][0], rows[-1][3])
    stats = price_stats(
        [(r[0], r[1]) for r in rows],
        events,
        [r[2] for r in rows],
        [m for m in data.market if cutoff <= m[0] <= as_of],
        [d for d in data.dollar if cutoff <= d[0] <= as_of],
    )
    if asset.kind == "FII":
        points = [
            p
            for p in data.funds.get(asset.cnpj or "", [])
            if (data.fund_received[asset.cnpj or "", p.ref_date] or p.ref_date + dt.timedelta(days=45))
            <= as_of
        ]
        return scoring.Context(ticker, "fii", as_of, price, stats, fund=points)
    composition = 1
    if asset.kind == "UNIT":
        composition = (asset.unit_on or 0) + (asset.unit_pn or 0)
    return scoring.Context(
        ticker,
        asset.sector or "general",
        as_of,
        price,
        stats,
        Fundamentals(data.filings.get(asset.cnpj or "", []), as_of),
        shares_per_security=composition or None,
    )


def has_data(c: scoring.Context) -> bool:
    return bool(c.fund) or bool(c.fundamentals and c.fundamentals.latest)


def analyzable(s: Session) -> list[str]:
    year = today().year
    return list(
        s.scalars(
            select(Asset.ticker)
            .where(Asset.kind.in_(ANALYZED_KINDS), Asset.cnpj.is_not(None), Asset.listed_until >= year - 1)
            .order_by(Asset.ticker)
        )
    )


def refresh(tickers: Sequence[str] | None = None) -> int:
    """Recalcula e guarda análises. Mantém no histórico uma por semana (acompanhados) ou por mês."""
    now = today()
    with transaction() as s:
        names = list(tickers) if tickers is not None else analyzable(s)
        tracked = set(tracked_tickers(s))
        data = load_dataset(s, names, since=now - PRICE_WINDOW, quarterly_since=now - dt.timedelta(days=500))
        latest = current_prices(s, names)
        done = 0
        for ticker in names:
            if ticker not in data.assets or data.assets[ticker].kind not in ANALYZED_KINDS:
                continue
            current = latest.get(ticker)
            price = scoring.PriceInput(current.price, current.date, current.source) if current else None
            c = context(data, ticker, now, price)
            if not has_data(c):
                continue
            payload = scoring.analyze(c)
            start = now - dt.timedelta(days=now.weekday()) if ticker in tracked else now.replace(day=1)
            s.execute(delete(Analysis).where(Analysis.ticker == ticker, Analysis.as_of >= start))
            s.execute(
                insert(Analysis).values(
                    ticker=ticker, as_of=now, methodology=VERSION, score=payload["score"], payload=payload
                )
            )
            done += 1
    log.info("analises_atualizadas", total=done)
    return done


def latest_analyses(s: Session, tickers: Sequence[str] | None = None) -> dict[str, Analysis]:
    query = (
        select(Analysis).ext(distinct_on(Analysis.ticker)).order_by(Analysis.ticker, Analysis.as_of.desc())
    )
    if tickers is not None:
        query = query.where(Analysis.ticker.in_(tickers))
    return {a.ticker: a for a in s.scalars(query)}


# --- Desdobramentos e grupamentos ----------------------------------------------------------------


def _simple_factor(ratio: float) -> Decimal | None:
    """Aproxima para uma proporção usual (2, 3, 1,5, 0,1...). None quando não há proporção clara."""
    options = [Decimal(n) for n in (2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 50, 100)]
    options += [Decimal(1) / n for n in options] + [Decimal("1.5"), Decimal("2.5")]
    best = min(options, key=lambda o: abs(float(o) / ratio - 1))
    return best if abs(float(best) / ratio - 1) < 0.06 else None


def infer_price_events() -> list[dict[str, Any]]:
    """Reconhece desdobramentos quando o salto de preço e a quantidade de ações da CVM concordam."""
    found: list[dict[str, Any]] = []
    with transaction() as s:
        jumps = s.execute(
            text(
                "WITH best AS (SELECT DISTINCT ON (ticker, date) ticker, date, close FROM price "
                "ORDER BY ticker, date, CASE source WHEN 'b3' THEN 0 WHEN 'brapi' THEN 1 ELSE 2 END), "
                "steps AS (SELECT ticker, date, close, lag(close) OVER (PARTITION BY ticker ORDER BY date) AS before "
                "FROM best) "
                "SELECT s.ticker, s.date, s.before / s.close, a.cnpj FROM steps s JOIN asset a USING (ticker) "
                "WHERE a.kind = 'STOCK' AND (s.before / s.close > 1.4 OR s.before / s.close < 0.7) "
                "AND NOT EXISTS (SELECT 1 FROM price_event e WHERE e.ticker = s.ticker "
                "AND e.ex_date BETWEEN s.date - 5 AND s.date + 5)"
            )
        ).all()
        for ticker, date, ratio, cnpj in jumps:
            around = s.execute(
                select(Filing.ref_date, Fact.value)
                .join(Fact, Fact.filing_id == Filing.id)
                .where(
                    Filing.cnpj == cnpj,
                    Fact.metric == "shares",
                    Filing.ref_date.between(date - dt.timedelta(days=200), date + dt.timedelta(days=200)),
                )
                .order_by(Filing.ref_date)
            ).all()
            before = [v for d, v in around if d < date]
            after = [v for d, v in around if d >= date]
            if not before or not after:
                continue
            factor = _simple_factor(float(after[0] / before[-1]))
            if factor and abs(float(ratio / factor) - 1) < 0.15:
                s.execute(
                    insert(PriceEvent)
                    .values(
                        ticker=ticker, ex_date=date, factor=factor, source="inferido: preço e ações da CVM"
                    )
                    .on_conflict_do_nothing()
                )
                found.append({"ticker": ticker, "date": date, "factor": factor})
    if found:
        log.info("eventos_inferidos", total=len(found))
    return found


# --- Backtest ------------------------------------------------------------------------------------


def run_backtest(
    start: dt.date, end: dt.date, top: int, months: int, cost: Decimal, min_turnover: float = 1_000_000
) -> dict[str, Any]:
    from lastro.domain import backtest

    with transaction() as s:
        s.execute(text("SET LOCAL transaction_read_only = on"))
        tickers = list(
            s.scalars(
                select(Asset.ticker).where(
                    Asset.kind.in_(["STOCK", "UNIT"]),
                    Asset.cnpj.is_not(None),
                    Asset.listed_until >= start.year,
                )
            )
        )
        first_price = s.scalar(
            select(func.min(Price.date)).where(Price.ticker == BENCHMARK, Price.source == "b3")
        )
        if not first_price or first_price > start - dt.timedelta(days=200):
            raise ValueError(
                "Importe os arquivos anuais COTAHIST desde o ano anterior ao início: a nota usa preços passados."
            )
        data = load_dataset(s, tickers, since=start - PRICE_WINDOW)
    calendar = [d for d, _ in data.market if start <= d <= end]
    if len(calendar) < 60:
        raise ValueError("Não há pregões suficientes no período.")
    decisions = [start]
    while True:
        previous = decisions[-1]
        month = previous.month - 1 + months
        following = dt.date(previous.year + month // 12, month % 12 + 1, min(start.day, 28))
        if following >= end:
            break
        decisions.append(following)

    def choose(day: dt.date) -> tuple[list[str], int]:
        ranked: dict[str, tuple[float, str]] = {}
        universe = 0
        for ticker, asset in data.assets.items():
            if not (asset.listed_from or 0) <= day.year <= (asset.listed_until or 0):
                continue
            c = context(data, ticker, day)
            if not c.price or (day - c.price.date).days > 10 or not has_data(c):
                continue
            universe += 1
            if not c.stats.turnover_median or c.stats.turnover_median < min_turnover:
                continue
            score = scoring.analyze(c)["score"]
            # Uma classe por companhia: PETR3 e PETR4 não são diversificação.
            key = asset.cnpj or ticker
            if score is not None and (key not in ranked or score > ranked[key][0]):
                ranked[key] = (score, ticker)
        return [t for _, t in sorted(ranked.values(), reverse=True)[:top]], universe

    def series(ticker: str) -> list[tuple[dt.date, float]]:
        return adjust([(r[0], r[1]) for r in data.prices.get(ticker, [])], data.events.get(ticker, []))

    result = backtest.run(calendar, decisions, choose, series, data.market, float(cost))
    warnings = []
    for r in result.rebalances:
        for ticker in r.selected:
            values = [v for d, v in series(ticker) if d >= r.executed_on]
            if len(values) > 1 and float(np.max(np.abs(np.diff(values) / values[:-1]))) > 0.4:
                warnings.append(
                    f"{ticker}: salto de preço sem evento cadastrado após {r.executed_on:%d/%m/%Y}."
                )
    step = max(1, len(result.dates) // 500)
    return {
        "dates": [d.isoformat() for d in result.dates][::step],
        "strategy": result.strategy[::step],
        "benchmark": [None if np.isnan(v) else v for v in result.benchmark][::step],
        "metrics": {
            "strategy": backtest.metrics(result.dates, result.strategy),
            "benchmark": backtest.metrics(result.dates, result.benchmark),
        },
        "rebalances": [
            {"decided_on": r.decided_on.isoformat(), "executed_on": r.executed_on.isoformat(),
             "selected": r.selected, "turnover": r.turnover, "universe": r.universe}
            for r in result.rebalances
        ],
        "lost_quotes": result.lost_quotes,
        "warnings": sorted(set(warnings)),
        "limitations": [
            "Os proventos não entram na estratégia (não há fonte gratuita com datas), mas entram no BOVA11, que os reinveste. A comparação é desfavorável à estratégia.",
            "A lista de ativos começa em 2018; companhias que saíram da bolsa antes disso não aparecem.",
            "Quando a CVM guarda só a última versão de um balanço, vale a data em que essa versão foi recebida.",
            "As curvas da nota foram definidas em 2026, com conhecimento geral do passado: há viés que nenhum backtest elimina.",
            "Resultado passado não indica resultado futuro.",
        ],
    }  # fmt: skip
