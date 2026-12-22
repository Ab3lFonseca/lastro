"""Comportamento diante de falhas reais observadas nas fontes."""

import datetime as dt
from decimal import Decimal as D
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from lastro import db
from lastro.config import get_settings
from lastro.models import (
    ApiUsage,
    Asset,
    Fact,
    Filing,
    FundMonth,
    MacroPoint,
    Notice,
    Price,
    Quote,
    SourceRun,
    Watch,
)
from lastro.services import collect
from lastro.sources import brapi, cvm, macro
from lastro.sources.http import HttpClient, RateLimited, SourceError

F = Path(__file__).parent / "fixtures"


def client(handler, **kw):
    return HttpClient(transport=httpx.MockTransport(handler), sleep=lambda _: None, **kw)


def count(model):
    with db.transaction() as s:
        return s.scalar(select(func.count()).select_from(model))


def cvm_server(etag="v1", mutate=None):
    names = {"dfp_cia_aberta_2025": "dfp2025", "itr_cia_aberta_2026": "itr2026", "fca_cia_aberta_2026": "fca2026",
             "inf_mensal_fii_2026": "fii2026", "ipe_cia_aberta_2026": "ipe2026"}  # fmt: skip

    def handler(request):
        if request.headers.get("if-none-match") == etag:
            return httpx.Response(304)
        name = names[Path(request.url.path).stem]
        body = (F / f"{name}.zip").read_bytes()
        return httpx.Response(200, content=mutate(body) if mutate else body, headers={"etag": etag})

    return handler


def load_all(c):
    collect.collect_securities(c, 2026)
    collect.collect_statements(c, "DFP", 2025)
    collect.collect_funds(c, 2026)
    collect.collect_notices(c, 2026)


def test_public_data_load_is_idempotent(clean):
    with client(cvm_server()) as c:
        load_all(c)
        first = [count(m) for m in (Asset, Filing, Fact, FundMonth, Notice)]
        assert all(first)
        load_all(c)
    with client(cvm_server(etag="v2")) as c:
        load_all(c)
    assert [count(m) for m in (Asset, Filing, Fact, FundMonth, Notice)] == first


@pytest.mark.parametrize(
    "mutate", [lambda b: b[: len(b) // 2], lambda b: b"<html>erro</html>", lambda b: b""]
)
def test_damaged_download_keeps_previous_data_and_is_reported(clean, mutate):
    with client(cvm_server()) as c:
        load_all(c)
    before = count(Fact)
    with client(cvm_server(etag="v2", mutate=mutate)) as c, pytest.raises(SourceError):
        collect.collect_statements(c, "DFP", 2025)
    assert count(Fact) == before
    with db.transaction() as s:
        last = s.scalar(select(SourceRun).order_by(SourceRun.id.desc()).limit(1))
        assert last.status == "error" and last.message
    assert not list(get_settings().data_dir.rglob("*.zip"))


def test_sudden_shrink_is_treated_as_truncated_source(clean):
    with collect.track("X", "1") as run:
        run.check_size(100)
    with pytest.raises(SourceError, match="antes tinha 100"), collect.track("X", "1") as run:
        run.check_size(50)


def test_restatement_adds_a_version_and_keeps_the_original(clean):
    with client(cvm_server()) as c:
        load_all(c)
    with db.transaction() as s:
        filing = s.scalar(select(Filing).limit(1))
        st = cvm.Statement(filing.cnpj, filing.ref_date, 99, "con", {("revenue", "cur"): (D(1), "3.01")})
        assert collect.store_statements(s, "DFP", [cvm.Filed(st, dt.date(2026, 12, 1), None)]) == 1
        versions = s.scalars(
            select(Filing.version).where(Filing.cnpj == filing.cnpj, Filing.ref_date == filing.ref_date)
        )
        assert len(list(versions)) == 2


def test_retries_transient_errors_then_gives_up():
    calls = []

    def flaky(_):
        calls.append(1)
        return httpx.Response(503 if len(calls) < 3 else 200)

    with client(flaky) as c:
        assert c.get("https://exemplo.gov.br/x").status_code == 200
    with client(lambda _: httpx.Response(503)) as c, pytest.raises(SourceError, match="4 tentativas"):
        c.get("https://exemplo.gov.br/x")


def test_long_retry_after_is_respected_instead_of_insisting():
    calls = []

    def limited(_):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "3600"})

    with client(limited) as c, pytest.raises(RateLimited):
        c.get("https://brapi.dev/x")
    assert len(calls) == 1


def test_minimum_interval_between_requests():
    waits = []
    with HttpClient(
        min_interval=10, transport=httpx.MockTransport(lambda _: httpx.Response(200)), sleep=waits.append
    ) as c:
        for _ in range(3):
            c.get("https://dados.cvm.gov.br/x")
    assert len(waits) == 2 and all(w > 9 for w in waits)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.b3.com.br/x",
        "https://bvmf.bmfbovespa.com.br/x",
        "https://sistemaswebb3-listados.b3.com.br/",
    ],
)
def test_automatic_requests_to_b3_are_impossible(url):
    with (
        client(lambda _: httpx.Response(200)) as c,
        pytest.raises(SourceError, match="veda coleta automatizada"),
    ):
        c.get(url)


def test_redirect_to_b3_is_also_refused():
    def handler(request):
        return httpx.Response(302, headers={"location": "https://www.b3.com.br/"})

    with client(handler) as c, pytest.raises(SourceError, match="veda"):
        c.get("https://exemplo.com/")


def sgs(values):
    def handler(request):
        if "ibge" in request.url.host:
            body = [{"resultados": [{"series": [{"serie": {"202611": "0.36"}}]}]}]
            return httpx.Response(200, json=body)
        return httpx.Response(200, json=values)

    return handler


def test_html_error_page_with_status_200_is_an_outage():
    handler = lambda _: httpx.Response(200, html="<html>")  # noqa: E731
    with client(handler) as c, pytest.raises(SourceError, match="página de erro"):
        list(macro.fetch_sgs(c, "CDI", dt.date(2026, 1, 1), dt.date(2026, 2, 1)))


def test_macro_failure_midway_keeps_what_arrived(clean, monkeypatch):
    monkeypatch.setattr(collect, "today", lambda: dt.date(2017, 6, 1))
    calls = []

    def handler(_):
        calls.append(1)
        return (
            httpx.Response(200, json=[{"data": "02/03/2015", "valor": "0.04"}])
            if len(calls) == 1
            else httpx.Response(500)
        )

    with client(handler) as c, pytest.raises(SourceError):
        collect.collect_macro(c, "CDI")
    assert count(MacroPoint) == 1


def test_ipca_divergence_between_sources_blocks_the_value(clean, monkeypatch):
    monkeypatch.setattr(collect, "today", lambda: dt.date(2026, 12, 22))
    with (
        client(sgs([{"data": "01/11/2026", "valor": "3.60"}])) as c,
        pytest.raises(SourceError, match="diverge"),
    ):
        collect.collect_macro(c, "IPCA")
    assert count(MacroPoint) == 0
    with client(sgs([{"data": "01/11/2026", "valor": "0.36"}])) as c:
        collect.collect_macro(c, "IPCA")
    assert count(MacroPoint) == 1


def quote_json(price=40.7, closes=(39.0, 40.0), day=1797822000):
    bars = [
        {"date": day + i * 86400, "open": c, "high": c, "low": c, "close": c, "volume": 100}
        for i, c in enumerate(closes)
    ]
    body = {"symbol": "PETR4", "regularMarketPrice": price, "regularMarketTime": "2026-12-22T14:27:30.000Z",
            "regularMarketPreviousClose": 41.57, "historicalDataPrice": bars}  # fmt: skip
    return {"results": [body]}


SP = dt.timezone(dt.timedelta(hours=-3))


def test_bar_of_a_day_still_trading_is_not_stored_as_close(clean):
    with client(lambda _: httpx.Response(200, json=quote_json())) as c:
        q = brapi.fetch_quote(c, "PETR4", None)
    with db.transaction() as s:
        collect.store_quote(s, q, dt.datetime(2026, 12, 22, 11, 30, tzinfo=SP))
    with db.transaction() as s:
        assert [p.date for p in s.scalars(select(Price))] == [dt.date(2026, 12, 21)]
        assert s.get(Quote, "PETR4").price == D("40.7")
        collect.store_quote(s, q, dt.datetime(2026, 12, 22, 19, 0, tzinfo=SP))
    assert count(Price) == 2


def test_rebased_history_is_reported_and_does_not_overwrite(clean):
    evening = dt.datetime(2026, 12, 22, 19, 0, tzinfo=SP)
    with client(lambda _: httpx.Response(200, json=quote_json())) as c, db.transaction() as s:
        assert collect.store_quote(s, brapi.fetch_quote(c, "PETR4", None), evening) is None
    with (
        client(lambda _: httpx.Response(200, json=quote_json(closes=(19.5, 20.0)))) as c,
        db.transaction() as s,
    ):
        assert collect.store_quote(s, brapi.fetch_quote(c, "PETR4", None), evening) == "2.0000"
    with db.transaction() as s:
        assert set(s.scalars(select(Price.close))) == {D(39), D(40)}


@pytest.mark.parametrize(
    "body", [{}, {"results": []}, {"results": [{"symbol": "PETR4", "regularMarketPrice": 0}]}, []]
)
def test_unexpected_brapi_answer_is_an_error_not_a_price(body):
    with (
        client(lambda _: httpx.Response(200, json=body)) as c,
        pytest.raises(SourceError, match="inesperada"),
    ):
        brapi.fetch_quote(c, "PETR4", None)


def test_monthly_limit_stops_before_calling(clean, user, monkeypatch):
    monkeypatch.setattr(get_settings(), "brapi_monthly_limit", 2)
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(200, json=quote_json())

    with client(handler) as c:
        failures = collect.collect_quotes(c, ["PETR4"] * 3)
    assert len(calls) == 2 and "Limite" in failures["PETR4"]
    assert count(ApiUsage) == 1


def test_without_token_other_tickers_are_not_requested(clean, user):
    with db.transaction() as s:
        s.add(Asset(ticker="BBAS3", kind="STOCK", name="BB", source="t"))
        s.add(Watch(user_id=user.id, ticker="BBAS3"))
    with client(lambda _: pytest.fail("não deveria chamar")) as c:
        failures = collect.collect_quotes(c)
    assert "token" in failures["BBAS3"]
