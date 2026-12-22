"""Carteira persistida: leitura, inclusão, estorno e avaliação."""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from lastro.domain.ledger import INCOME_KINDS, ZERO, CashFlow, Entry, LedgerError, Position, replay
from lastro.domain.returns import DayValue, PriceBook, daily_values, xirr
from lastro.models import (
    Asset,
    AuditLog,
    MacroPoint,
    Movement,
    Price,
    PriceEvent,
    Quote,
    UpcomingIncome,
    User,
)
from lastro.services.collect import today

# Entre fontes para a mesma data, o arquivo oficial da B3 prevalece.
SOURCE_PRIORITY = case({"b3": 0, "brapi": 1}, value=Price.source, else_=2)
BENCHMARK = "BOVA11"


def entry_of(m: Movement) -> Entry:
    return Entry(
        id=m.id,
        kind=m.kind,
        ticker=m.ticker,
        date=m.date,
        quantity=m.quantity,
        unit_price=m.unit_price,
        factor=m.factor,
        amount=m.amount,
        costs=m.costs,
        tax=m.tax,
        reverses_id=m.reverses_id,
    )


def entries(s: Session) -> list[Entry]:
    return [entry_of(m) for m in s.scalars(select(Movement).order_by(Movement.id))]


def holdings(s: Session) -> tuple[dict[str, Position], list[CashFlow]]:
    return replay(entries(s))


def validate(kind: str, data: dict[str, Any]) -> None:
    """Regras de cada tipo de movimentação, com mensagens para o usuário."""

    def need(field: str, label: str) -> None:
        if not data.get(field) or data[field] <= 0:
            raise LedgerError(f"Informe {label} maior que zero.")

    if data["date"] > today():
        raise LedgerError("A data não pode estar no futuro. Proventos futuros vão em 'previstos'.")
    if kind in {"BUY", "SELL"}:
        need("quantity", "a quantidade")
        need("unit_price", "o preço")
    elif kind == "SPLIT":
        if bool(data.get("factor")) == bool(data.get("quantity")):
            raise LedgerError("Informe o fator ou a quantidade creditada, mas não os dois.")
        need("factor" if data.get("factor") else "quantity", "o fator ou a quantidade")
    elif kind == "BONUS":
        need("quantity", "a quantidade recebida")
        if data.get("unit_price") is None:
            raise LedgerError("Informe o custo atribuído por ação na bonificação (use 0 se não houver).")
    elif kind in INCOME_KINDS or kind == "AMORTIZATION":
        need("amount", "o valor bruto")
        if data["amount"] - (data.get("costs") or ZERO) - (data.get("tax") or ZERO) < 0:
            raise LedgerError("Custos e impostos superam o valor bruto.")
    else:
        raise LedgerError("Tipo de movimentação desconhecido.")


def ensure_asset(s: Session, ticker: str) -> None:
    s.execute(
        insert(Asset)
        .values(ticker=ticker, kind="OTHER", name=ticker, source="usuário")
        .on_conflict_do_nothing()
    )


def add_movements(s: Session, user: User, rows: Iterable[dict[str, Any]]) -> list[Movement]:
    """Inclui movimentações e confere o livro inteiro antes de confirmar a transação."""
    # Serializa inclusões: duas vendas simultâneas não podem passar pela mesma posição.
    s.execute(select(User.id).where(User.id == user.id).with_for_update())
    created = []
    for row in rows:
        validate(row["kind"], row)
        ensure_asset(s, row["ticker"])
        movement = Movement(user_id=user.id, **row)
        s.add(movement)
        created.append(movement)
    s.flush()
    positions, _ = holdings(s)
    for movement in created:
        if movement.kind == "SPLIT":
            _record_price_event(s, movement, positions[movement.ticker])
    s.add(
        AuditLog(
            user_id=user.id,
            action="movement.create",
            detail={"ids": [m.id for m in created], "source": created[0].source if created else ""},
        )
    )
    return created


def _record_price_event(s: Session, m: Movement, position: Position) -> None:
    """Um desdobramento lançado também corrige o histórico de preços usado nos cálculos."""
    factor = m.factor or next((f for d, f in position.factors if d == m.date), None)
    if factor:
        s.execute(
            insert(PriceEvent)
            .values(ticker=m.ticker, ex_date=m.date, factor=factor, source=f"movimentação {m.id}")
            .on_conflict_do_nothing()
        )


def reverse_movement(s: Session, user: User, movement_id: int, reason: str) -> Movement:
    s.execute(select(User.id).where(User.id == user.id).with_for_update())
    original = s.get(Movement, movement_id)
    if original is None or original.user_id != user.id:
        raise LedgerError("Movimentação não encontrada.")
    if original.kind == "REVERSAL":
        raise LedgerError("Um estorno não pode ser estornado. Lance a movimentação novamente.")
    if s.scalar(select(Movement.id).where(Movement.reverses_id == movement_id)):
        raise LedgerError("Esta movimentação já foi estornada.")
    reversal = Movement(
        user_id=user.id,
        kind="REVERSAL",
        ticker=original.ticker,
        date=original.date,
        source="usuário",
        notes=reason,
        reverses_id=movement_id,
    )
    s.add(reversal)
    s.flush()
    try:
        holdings(s)
    except LedgerError as error:
        raise LedgerError(f"O estorno deixaria a carteira inconsistente. {error}") from error
    s.execute(delete(PriceEvent).where(PriceEvent.source == f"movimentação {movement_id}"))
    s.add(AuditLog(user_id=user.id, action="movement.reverse", detail={"id": movement_id, "reason": reason}))
    return reversal


# --- Preços --------------------------------------------------------------------------------------


def load_prices(
    s: Session, tickers: Iterable[str], start: dt.date | None = None, end: dt.date | None = None
) -> dict[str, list[tuple[dt.date, Decimal]]]:
    query = (
        select(Price.ticker, Price.date, Price.close)
        .where(Price.ticker.in_(list(tickers)))
        .ext(distinct_on(Price.ticker, Price.date))
        .order_by(Price.ticker, Price.date, SOURCE_PRIORITY)
    )
    if start:
        query = query.where(Price.date >= start)
    if end:
        query = query.where(Price.date <= end)
    result: dict[str, list[tuple[dt.date, Decimal]]] = defaultdict(list)
    for ticker, date, close in s.execute(query):
        result[ticker].append((date, close))
    return result


@dataclass(slots=True)
class CurrentPrice:
    price: Decimal
    date: dt.date
    quoted_at: dt.datetime | None
    source: str
    previous: Decimal | None

    @property
    def stale(self) -> bool:
        return (today() - self.date).days > 4


def current_prices(s: Session, tickers: Iterable[str]) -> dict[str, CurrentPrice]:
    """O dado mais recente entre cotação e último fechamento, sempre com a data dele."""
    names = list(tickers)
    result: dict[str, CurrentPrice] = {}
    recent: dict[str, list[tuple[dt.date, Decimal, str]]] = defaultdict(list)
    ranked = (
        select(Price.ticker, Price.date, Price.close, Price.source)
        .where(Price.ticker.in_(names), Price.date >= today() - dt.timedelta(days=3650))
        .ext(distinct_on(Price.ticker, Price.date))
        .order_by(Price.ticker, Price.date.desc(), SOURCE_PRIORITY)
    )
    for ticker, date, close, source in s.execute(ranked):
        if len(recent[ticker]) < 2:
            recent[ticker].append((date, close, source))
    for ticker, rows in recent.items():
        date, close, source = rows[0]
        label = {"b3": "B3, arquivo importado", "brapi": "brapi"}.get(source, "informado por você")
        result[ticker] = CurrentPrice(close, date, None, label, rows[1][1] if len(rows) > 1 else None)
    for q in s.scalars(select(Quote).where(Quote.ticker.in_(names))):
        day = q.quoted_at.astimezone(dt.timezone(dt.timedelta(hours=-3))).date()
        if q.ticker not in result or day >= result[q.ticker].date:
            result[q.ticker] = CurrentPrice(q.price, day, q.quoted_at, "brapi", q.previous_close)
    return result


def events_of(s: Session, tickers: Iterable[str]) -> dict[str, list[tuple[dt.date, Decimal]]]:
    result: dict[str, list[tuple[dt.date, Decimal]]] = defaultdict(list)
    query = select(PriceEvent).where(PriceEvent.ticker.in_(list(tickers))).order_by(PriceEvent.ex_date)
    for event in s.scalars(query):
        result[event.ticker].append((event.ex_date, event.factor))
    return result


# --- Avaliação -----------------------------------------------------------------------------------


def _ratio(a: Decimal, b: Decimal) -> Decimal | None:
    return a / b if b else None


def summary(s: Session) -> dict[str, Any]:
    """Posição atual. Ativos sem cotação ficam fora do valor de mercado e são listados."""
    book = entries(s)
    positions, flows = replay(book)
    held = {t: p for t, p in positions.items() if p.quantity}
    prices = current_prices(s, held)
    assets = {a.ticker: a for a in s.scalars(select(Asset).where(Asset.ticker.in_(list(positions))))}
    since = today() - dt.timedelta(days=365)
    income_12m: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for flow in flows:
        if flow.kind in INCOME_KINDS and flow.date > since:
            income_12m[flow.ticker] += flow.amount
    rows: list[dict[str, Any]] = []
    for ticker, p in sorted(held.items()):
        # Cotação anterior a um desdobramento precisa ir para a base nova de quantidade.
        current = prices.get(ticker)
        price = current.price if current else None
        if current and price is not None:
            for date, factor in p.factors:
                if current.date < date:
                    price /= factor
        value = p.quantity * price if price is not None else None
        asset = assets.get(ticker)
        total = value - p.cost + p.realized + p.income if value is not None else None
        rows.append(
            {
                "ticker": ticker,
                "name": asset.name if asset else ticker,
                "kind": asset.kind if asset else "OTHER",
                "sector": (asset.sector if asset else None) or "general",
                "quantity": p.quantity,
                "average_price": p.average,
                "cost": p.cost,
                "price": price,
                "price_date": current.date if current else None,
                "price_source": current.source if current else None,
                "price_stale": current.stale if current else None,
                "day_change": _ratio(current.price - current.previous, current.previous)
                if current and current.previous
                else None,
                "market_value": value,
                "unrealized": value - p.cost if value is not None else None,
                "unrealized_pct": _ratio(value - p.cost, p.cost) if value is not None else None,
                "realized": p.realized,
                "income": p.income,
                "income_12m": income_12m[ticker],
                "yield_on_cost": _ratio(income_12m[ticker], p.cost),
                "total_return": total,
                "total_return_pct": _ratio(total, p.bought) if total is not None else None,
            }
        )
    priced = [r for r in rows if r["market_value"] is not None]
    market = sum((r["market_value"] for r in priced), ZERO)
    for r in rows:
        r["weight"] = _ratio(r["market_value"], market) if r["market_value"] is not None else None
    unpriced = [r["ticker"] for r in rows if r["market_value"] is None]
    irr = None
    # Anualizar período menor que um ano extrapola: 5% num mês viraria 80% ao ano.
    if flows and not unpriced and (today() - flows[0].date).days >= 365:
        irr = xirr([*((f.date, f.amount) for f in flows), (today(), market)])
    dates = [r["price_date"] for r in priced]
    priced_cost = sum((r["cost"] for r in priced), ZERO)
    return {
        "positions": rows,
        "closed": [
            {"ticker": t, "realized": p.realized, "income": p.income}
            for t, p in sorted(positions.items())
            if not p.quantity
        ],
        "totals": {
            "cost": sum((r["cost"] for r in rows), ZERO),
            "market_value": market if priced else None,
            "unrealized": market - priced_cost if priced else None,
            "unrealized_pct": _ratio(market - priced_cost, priced_cost) if priced else None,
            "realized": sum((p.realized for p in positions.values()), ZERO),
            "income": sum((p.income for p in positions.values()), ZERO),
            "income_12m": sum(income_12m.values(), ZERO),
            "yield_on_cost": _ratio(
                sum((income_12m[t] for t in held), ZERO), sum((r["cost"] for r in rows), ZERO)
            ),
            "irr": irr,
            "unpriced": unpriced,
            "stale": [r["ticker"] for r in rows if r["price_stale"]],
            "oldest_price": min(dates) if dates else None,
            "newest_price": max(dates) if dates else None,
        },
        "allocation": {
            "sector": _group(priced, "sector", market),
            "kind": _group(priced, "kind", market),
        },
        "concentration": _concentration(priced, market),
    }


def _group(rows: list[dict[str, Any]], key: str, total: Decimal) -> list[dict[str, Any]]:
    groups: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for r in rows:
        groups[r[key]] += r["market_value"]
    ordered = sorted(groups.items(), key=lambda g: g[1], reverse=True)
    return [{"key": k, "value": v, "weight": _ratio(v, total)} for k, v in ordered]


def _concentration(rows: list[dict[str, Any]], total: Decimal) -> dict[str, Any] | None:
    if not rows or not total:
        return None
    weights = sorted((r["market_value"] / total for r in rows), reverse=True)
    index = sum((w * w for w in weights), ZERO)
    return {"largest": weights[0], "top5": sum(weights[:5], ZERO), "effective_assets": 1 / index}


def history(s: Session) -> list[DayValue]:
    book = entries(s)
    if not book:
        return []
    tickers = {e.ticker for e in book}
    first = min(e.date for e in book)
    prices = load_prices(s, tickers, first - dt.timedelta(days=30))
    for ticker, current in current_prices(s, tickers).items():
        rows = prices[ticker]
        if not rows or rows[-1][0] < current.date:
            rows.append((current.date, current.price))
    return daily_values(book, PriceBook(prices), today())


def benchmark_index(s: Session, name: str, dates: list[dt.date]) -> list[Decimal | None]:
    """Retorno acumulado do índice desde a primeira data. None quando não há dado para o dia."""
    if not dates:
        return []
    if name in {"CDI", "IPCA"}:
        points = s.execute(
            select(MacroPoint.date, MacroPoint.value)
            .where(MacroPoint.series == name, MacroPoint.date >= dates[0].replace(day=1))
            .order_by(MacroPoint.date)
        ).all()
        if not points:
            return [None] * len(dates)
        # O IPCA do mês só se completa no fim dele; o CDI vale para o próprio dia.
        dated = [
            (_month_end(d) if name == "IPCA" else d, 1 + v / 100)
            for d, v in points
            if name == "IPCA" or d > dates[0]
        ]
        limit = dated[-1][0] if dated else dates[0]
        result: list[Decimal | None] = []
        index, position = Decimal(1), 0
        for day in dates:
            while position < len(dated) and dated[position][0] <= day:
                if dated[position][0] > dates[0]:
                    index *= dated[position][1]
                position += 1
            tolerance = dt.timedelta(days=45 if name == "IPCA" else 7)
            result.append(index - 1 if day <= limit + tolerance else None)
        return result
    prices = load_prices(s, [BENCHMARK], dates[0] - dt.timedelta(days=10))
    if not prices.get(BENCHMARK):
        return [None] * len(dates)
    book, events = PriceBook(prices), events_of(s, [BENCHMARK])[BENCHMARK]
    base = book.at(BENCHMARK, dates[0])
    result = []
    for day in dates:
        point = book.at(BENCHMARK, day, events)
        fresh = base and point and (day - point[0]).days <= 7
        result.append(point[1] / base[1] - 1 if fresh and base and point else None)
    return result


def _month_end(day: dt.date) -> dt.date:
    return (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)


def income_report(s: Session) -> dict[str, Any]:
    """Proventos recebidos (fatos) e anunciados (previsão), sempre separados."""
    _, flows = holdings(s)
    received = [f for f in flows if f.kind in INCOME_KINDS]
    months: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_asset: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for f in received:
        months[f"{f.date:%Y-%m}"] += f.amount
        by_asset[f.ticker] += f.amount
    upcoming = s.scalars(
        select(UpcomingIncome)
        .where((UpcomingIncome.pay_date >= today()) | UpcomingIncome.pay_date.is_(None))
        .order_by(UpcomingIncome.pay_date.nulls_last())
    )
    return {
        "months": [{"month": m, "amount": v} for m, v in sorted(months.items())],
        "by_asset": [
            {"ticker": t, "amount": v} for t, v in sorted(by_asset.items(), key=lambda i: i[1], reverse=True)
        ],
        "upcoming": [
            {"id": u.id, "ticker": u.ticker, "kind": u.kind, "pay_date": u.pay_date, "net_amount": u.net_amount,
             "source": u.source}
            for u in upcoming
        ],
    }  # fmt: skip
