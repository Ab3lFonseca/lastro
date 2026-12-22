"""Regras de alerta. Cada notificação traz a data do fato e só é criada uma vez."""

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from lastro.domain.methodology import SECTOR_LABELS
from lastro.models import (
    AlertRule,
    Analysis,
    Asset,
    Filing,
    Notice,
    Notification,
    SourceRun,
    UpcomingIncome,
    User,
)
from lastro.services.collect import today, tracked_tickers
from lastro.services.portfolio import current_prices, summary

# tipo -> (nome, unidade do limite ou None, valor inicial, exige ativo)
KINDS: dict[str, tuple[str, str | None, Decimal | None, bool]] = {
    "price_below": ("Preço abaixo de", "R$", None, True),
    "price_above": ("Preço acima de", "R$", None, True),
    "day_change": ("Variação diária a partir de", "%", Decimal(5), False),
    "notice": ("Comunicados e fatos relevantes", None, None, False),
    "result": ("Novo balanço publicado", None, None, False),
    "income": ("Provento a receber em até", "dias", Decimal(7), False),
    "score": ("Mudança na nota a partir de", "pontos", Decimal(10), False),
    "dividend_risk": ("Novo sinal de risco nos proventos", None, None, False),
    "concentration": ("Ativo ou setor acima de", "%", Decimal(30), False),
    "source": ("Falha na atualização de dados", None, None, False),
}


@dataclass(slots=True)
class Found:
    key: str
    title: str
    body: str
    reference: dt.date
    ticker: str | None = None
    link: str | None = None


def create_defaults(s: Session, user: User) -> None:
    for kind, (_, _, default, needs_ticker) in KINDS.items():
        if not needs_ticker:
            s.add(AlertRule(user_id=user.id, kind=kind, threshold=default))


def _brl(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pct(value: Decimal) -> str:
    return f"{value * 100:.1f}%".replace(".", ",")


def _check(s: Session, rule: AlertRule, tracked: list[str], assets: dict[str, Asset]) -> Iterator[Found]:
    tickers = [rule.ticker] if rule.ticker else tracked
    limit = rule.threshold or Decimal(0)
    now = today()
    if rule.kind in {"price_below", "price_above", "day_change"}:
        for ticker, p in current_prices(s, tickers).items():
            # Cotação velha não dispara alerta de preço.
            if p.stale:
                continue
            when = f"Cotação de {p.date:%d/%m/%Y} ({p.source})."
            if rule.kind == "day_change":
                change = p.price / p.previous - 1 if p.previous else Decimal(0)
                if abs(change) * 100 >= limit:
                    verb = "subiu" if change > 0 else "caiu"
                    yield Found(f"{ticker}:{p.date}", f"{ticker} {verb} {_pct(abs(change))}", f"{_brl(p.price)}. {when}", p.date, ticker)  # fmt: skip
            elif (p.price <= limit) if rule.kind == "price_below" else (p.price >= limit):
                side = "abaixo" if rule.kind == "price_below" else "acima"
                yield Found(f"{ticker}:{limit}:{p.date:%G-%V}", f"{ticker} {side} de {_brl(limit)}", f"Está em {_brl(p.price)}. {when}", p.date, ticker)  # fmt: skip
        return
    by_cnpj = {a.cnpj: a.ticker for t in tickers if (a := assets.get(t)) and a.cnpj}
    since = max(rule.created_at.date(), now - dt.timedelta(days=10))
    if rule.kind == "notice":
        query = select(Notice).where(Notice.cnpj.in_(list(by_cnpj)), Notice.delivered_at >= since)
        for n in s.scalars(query):
            ticker = by_cnpj[n.cnpj]
            yield Found(n.protocol, f"{ticker}: {n.category}", n.subject or n.kind or "Sem assunto informado.", n.delivered_at, ticker, n.link)  # fmt: skip
    elif rule.kind == "result":
        filings = select(Filing).where(Filing.cnpj.in_(list(by_cnpj)), Filing.received_at >= since)
        for f in s.scalars(filings):
            ticker = by_cnpj[f.cnpj]
            what = "Balanço anual" if f.doc == "DFP" else "Balanço trimestral"
            again = f" (reapresentação, versão {f.version})" if f.version > 1 else ""
            yield Found(f"{f.cnpj}:{f.doc}:{f.ref_date}:{f.version}", f"{ticker}: {what} de {f.ref_date:%d/%m/%Y}{again}", f"Recebido pela CVM em {f.received_at:%d/%m/%Y}.", f.received_at, ticker, f.link)  # fmt: skip
    elif rule.kind == "income":
        incomes = select(UpcomingIncome).where(
            UpcomingIncome.user_id == rule.user_id,
            UpcomingIncome.pay_date.between(now, now + dt.timedelta(days=int(limit))),
        )
        for u in s.scalars(incomes):
            assert u.pay_date
            yield Found(u.fingerprint, f"{u.ticker}: provento previsto para {u.pay_date:%d/%m/%Y}", f"{_brl(u.net_amount)} líquidos, segundo {u.source}. Valor ainda não recebido.", u.pay_date, u.ticker)  # fmt: skip
    elif rule.kind in {"score", "dividend_risk"}:
        for ticker in tickers:
            recent = list(
                s.scalars(
                    select(Analysis).where(Analysis.ticker == ticker).order_by(Analysis.as_of.desc()).limit(2)
                )
            )
            if len(recent) < 2 or recent[0].methodology != recent[1].methodology:
                continue
            new, old = recent
            if rule.kind == "score" and new.score is not None and old.score is not None:
                delta = new.score - old.score
                if abs(delta) >= limit:
                    yield Found(f"{ticker}:{new.as_of}", f"{ticker}: nota foi de {old.score:.0f} para {new.score:.0f}", f"Comparação entre {old.as_of:%d/%m/%Y} e {new.as_of:%d/%m/%Y}. Veja o que mudou na análise.", new.as_of, ticker)  # fmt: skip
            if rule.kind == "dividend_risk":
                known = {f["code"] for f in old.payload["dividend_flags"]}
                for flag in new.payload["dividend_flags"]:
                    if flag["code"] not in known:
                        yield Found(f"{ticker}:{flag['code']}:{new.as_of}", f"{ticker}: sinal de risco nos proventos", flag["text"], new.as_of, ticker)  # fmt: skip
    elif rule.kind == "concentration":
        view = summary(s)
        groups = [("O ativo", r["ticker"], r["weight"]) for r in view["positions"]]
        groups += [
            ("O setor", SECTOR_LABELS.get(g["key"], g["key"]), g["weight"])
            for g in view["allocation"]["sector"]
        ]
        for what, name, weight in groups:
            if weight is not None and weight * 100 > limit:
                yield Found(f"{name}:{now:%Y-%m}", f"{what} {name} representa {_pct(weight)} da carteira", f"Acima do limite de {limit:.0f}% que você definiu.", now)  # fmt: skip
    elif rule.kind == "source":
        last = (
            select(SourceRun)
            .ext(distinct_on(SourceRun.source, SourceRun.scope))
            .order_by(SourceRun.source, SourceRun.scope, SourceRun.started_at.desc())
        )
        for run in s.scalars(last):
            if run.status == "error" and run.started_at.date() >= now - dt.timedelta(days=2):
                name = f"{run.source} {run.scope}".strip()
                yield Found(f"{name}:{now}", f"Falha ao atualizar {name}", f"{run.message} Os dados anteriores continuam disponíveis.", run.started_at.date())  # fmt: skip


def evaluate(s: Session) -> int:
    created = 0
    tracked = tracked_tickers(s)
    rules = list(s.scalars(select(AlertRule).where(AlertRule.enabled).order_by(AlertRule.id)))
    names = {*tracked, *(r.ticker for r in rules if r.ticker)}
    assets = {a.ticker: a for a in s.scalars(select(Asset).where(Asset.ticker.in_(names)))}
    for rule in rules:
        for f in _check(s, rule, tracked, assets):
            result = s.execute(
                insert(Notification)
                .values(
                    user_id=rule.user_id, kind=rule.kind, ticker=f.ticker, title=f.title, body=f.body, link=f.link,
                    reference_date=f.reference, dedupe_key=f"{rule.kind}:{f.key}",
                )
                .on_conflict_do_nothing()
                .returning(Notification.id)
            )  # fmt: skip
            created += len(result.all())
    return created
