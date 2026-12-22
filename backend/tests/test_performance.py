"""Limites de tempo com volume acima do esperado para uma pessoa. Rodar com: pytest -m perf"""

import datetime as dt
import random
import time
from decimal import Decimal as D

import pytest
from test_analysis import business_days
from test_importing import cotahist_file, record

from lastro import db
from lastro.importing import cotahist
from lastro.models import Asset, Price, User
from lastro.services import collect, portfolio

pytestmark = pytest.mark.perf


@pytest.fixture
def big(clean):
    rng = random.Random(7)
    tickers = [f"AB{chr(65 + i // 26)}{chr(65 + i % 26)}3" for i in range(40)]
    days = business_days(dt.date(2016, 12, 20), collect.today() - dt.timedelta(days=1))
    with db.transaction() as s:
        s.add_all(Asset(ticker=t, kind="STOCK", name=t, sector="general", source="t") for t in tickers)
        s.flush()
        rows = (
            {"ticker": t, "date": d, "source": "b3", "close": D(rng.randint(900, 1100)) / 100}
            for d in days
            for t in tickers
        )
        collect.upsert(s, Price, rows, ["ticker", "date", "source"])
        user = User(name="x", password_hash="x")
        s.add(user)
        s.flush()
        moves = [
            {"kind": "BUY", "ticker": rng.choice(tickers), "date": rng.choice(days), "quantity": D(rng.randint(1, 100)),
             "unit_price": D(rng.randint(900, 1100)) / 100, "costs": D("0.5"), "source": "manual"}
            for _ in range(5000)
        ]  # fmt: skip
        portfolio.add_movements(s, user, moves)


def timed(limit, action):
    start = time.perf_counter()
    result = action()
    spent = time.perf_counter() - start
    print(f"{spent:.2f}s (limite {limit}s)")
    assert spent < limit
    return result


def test_ten_years_with_five_thousand_trades(big):
    with db.transaction() as s:
        view = timed(1.5, lambda: portfolio.summary(s))
        assert len(view["positions"]) == 40
    with db.transaction() as s:
        assert len(timed(6, lambda: portfolio.history(s))) > 2000


def test_cotahist_of_two_hundred_thousand_lines(clean, tmp_path):
    days = business_days(dt.date(2025, 1, 2), dt.date(2025, 12, 30))[:250]
    lines = [record(f"A{i:03d}3"[:6], f"{d:%Y%m%d}", 1000 + i) for d in days for i in range(800)]
    path = cotahist_file(tmp_path / "c.zip", *lines)
    with db.transaction() as s:
        timed(40, lambda: cotahist.load(s, path))
