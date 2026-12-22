"""Análise e teste histórico sobre o banco, com balanços reais da CVM e preços sintéticos."""

import datetime as dt
import math
from decimal import Decimal as D

import pytest
from sqlalchemy import select, update
from test_sources import client, cvm_server

from lastro import db
from lastro.models import Analysis, Asset, Fact, Filing, Price, PriceEvent, Quote, Watch
from lastro.services import analysis, collect

TICKERS = {"PETR4": 35.0, "ITUB4": 38.0, "SAPR4": 6.0, "BOVA11": 150.0}
START, END = dt.date(2024, 1, 2), dt.date(2026, 12, 18)


def business_days(start=START, end=END):
    return [
        start + dt.timedelta(days=n)
        for n in range((end - start).days + 1)
        if (start + dt.timedelta(days=n)).weekday() < 5
    ]


def price(ticker, i):
    return round(TICKERS[ticker] * (1 + i / 2000 + 0.04 * math.sin(i / 11 + TICKERS[ticker])), 2)


@pytest.fixture
def market(clean, monkeypatch):
    monkeypatch.setattr(collect, "today", lambda: dt.date(2026, 12, 21))
    monkeypatch.setattr(analysis, "today", lambda: dt.date(2026, 12, 21))
    with client(cvm_server()) as c:
        collect.collect_securities(c, 2026)
        collect.collect_statements(c, "DFP", 2025)
        collect.collect_statements(c, "ITR", 2026)
        collect.collect_funds(c, 2026)
    with db.transaction() as s:
        s.add(Asset(ticker="BOVA11", kind="ETF", name="BOVA11", source="t"))
        s.execute(update(Asset).values(listed_from=2018, listed_until=2026))
        s.flush()
        rows = [
            {"ticker": t, "date": d, "source": "b3", "close": D(str(price(t, i))), "turnover": D(50_000_000)}
            for i, d in enumerate(business_days())
            for t in TICKERS
        ]
        collect.upsert(s, Price, rows, ["ticker", "date", "source"])


def backtest():
    return analysis.run_backtest(dt.date(2026, 4, 15), dt.date(2026, 12, 15), 2, 3, D("0.001"))


def test_backtest_only_knows_what_was_public_on_each_date(market):
    result = backtest()
    assert len(result["rebalances"]) == 3 and all(r["selected"] for r in result["rebalances"])
    assert all(r["executed_on"] > r["decided_on"] for r in result["rebalances"])
    first = result["rebalances"][0]["selected"]
    with db.transaction() as s:
        # Tudo que foi entregue depois da primeira decisão some: a primeira escolha não pode mudar.
        for f in s.scalars(select(Filing).where(Filing.received_at > dt.date(2026, 4, 15))):
            s.delete(f)
    assert backtest()["rebalances"][0]["selected"] == first


def test_unadjusted_split_is_reported_in_the_backtest(market):
    with db.transaction() as s:
        s.execute(
            update(Price)
            .where(Price.date >= dt.date(2026, 6, 1), Price.ticker != "BOVA11")
            .values(close=Price.close / 10)
        )
    assert any("salto de preço" in w for w in backtest()["warnings"])


def test_refresh_keeps_one_analysis_per_period_and_no_score_without_price(market, user):
    with db.transaction() as s:
        s.add(Watch(user_id=user.id, ticker="PETR4"))
    assert analysis.refresh() == analysis.refresh() > 3
    with db.transaction() as s:
        latest = analysis.latest_analyses(s)
        assert latest["PETR4"].score is not None
        without_price = [a for t, a in latest.items() if t not in TICKERS]
        assert without_price and all(a.score is None for a in without_price)
        assert len(list(s.scalars(select(Analysis).where(Analysis.ticker == "PETR4")))) == 1


def test_stale_price_lowers_data_quality(market):
    with db.transaction() as s:
        s.execute(Price.__table__.delete().where(Price.date > dt.date(2026, 11, 1)))
    analysis.refresh(["PETR4"])
    with db.transaction() as s:
        quality = analysis.latest_analyses(s, ["PETR4"])["PETR4"].payload["data_quality"]
    assert quality["stale"] is True and quality["level"] != "alta"


def test_quote_is_preferred_over_older_close(market):
    now = dt.datetime(2026, 12, 21, 15, tzinfo=dt.UTC)
    with db.transaction() as s:
        s.add(Quote(ticker="PETR4", price=D("99"), quoted_at=now, fetched_at=now, source="brapi"))
    analysis.refresh(["PETR4"])
    with db.transaction() as s:
        payload = analysis.latest_analyses(s, ["PETR4"])["PETR4"].payload
    pl = next(i for i in payload["indicators"] if i["code"] == "pl")
    assert "21/12/2026" in pl["source"]


def split_petr4(shares_too: bool) -> dt.date:
    """Divide o preço por dois em 03/08/2026 e, se pedido, dobra as ações informadas à CVM depois disso."""
    ex = dt.date(2026, 8, 3)
    with db.transaction() as s:
        s.execute(
            update(Price).where(Price.date >= ex, Price.ticker == "PETR4").values(close=Price.close / 2)
        )
        cnpj = s.scalar(select(Asset.cnpj).where(Asset.ticker == "PETR4"))
        for f in s.scalars(select(Filing).where(Filing.cnpj == cnpj, Filing.ref_date >= dt.date(2026, 3, 1))):
            s.execute(Fact.__table__.delete().where(Fact.filing_id == f.id, Fact.metric == "shares"))
            count = D(2000) if shares_too and f.ref_date >= ex else D(1000)
            row = s.execute(select(Fact).where(Fact.filing_id == f.id).limit(1)).scalar_one()
            values = {c.name: getattr(row, c.key) for c in Fact.__table__.columns if c.name != "id"}
            s.execute(Fact.__table__.insert().values(**values | {"metric": "shares", "value": count}))
    return ex


def test_split_is_inferred_only_when_price_and_share_count_agree(market):
    ex = split_petr4(shares_too=True)
    found = analysis.infer_price_events()
    assert [e["ticker"] for e in found] == ["PETR4"]
    with db.transaction() as s:
        assert s.get(PriceEvent, ("PETR4", ex)).factor == 2


def test_price_crash_without_new_shares_is_not_a_split(market):
    split_petr4(shares_too=False)
    assert analysis.infer_price_events() == []


def test_user_event_is_never_replaced_by_inference(market):
    ex = split_petr4(shares_too=True)
    with db.transaction() as s:
        s.add(PriceEvent(ticker="PETR4", ex_date=ex, factor=D(3), source="usuário"))
    assert analysis.infer_price_events() == []
    with db.transaction() as s:
        assert s.get(PriceEvent, ("PETR4", ex)).factor == 3
