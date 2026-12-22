import datetime as dt
import io
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from procrastinate.testing import InMemoryConnector
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from test_importing import MOVES, TRADES, cotahist_file, record, sheet

from lastro import db, worker
from lastro.api.app import create_app
from lastro.models import (
    Asset,
    AuditLog,
    LoginSession,
    Movement,
    Notification,
    Price,
    Quote,
    UpcomingIncome,
    User,
)
from lastro.services import alerts, auth, collect

PASSWORD = "uma-senha-bem-longa"
TODAY = collect.today()


@pytest.fixture
def anonymous(clean):
    connector = InMemoryConnector()
    with worker.queue.replace_connector(connector):
        with TestClient(create_app(), base_url="http://localhost", headers={"x-lastro": "1"}) as c:
            c.jobs = connector.jobs
            yield c


@pytest.fixture
def api(anonymous):
    assert anonymous.post("/api/auth/setup", json={"name": "Ana", "password": PASSWORD}).status_code == 201
    return anonymous


def move(api, kind="BUY", ticker="PETR4", days=10, status=201, **kw):
    if kind in {"BUY", "SELL"}:
        kw = {"quantity": "100", "unit_price": "10"} | kw
    body = {"kind": kind, "ticker": ticker, "date": str(TODAY - dt.timedelta(days=days))} | kw
    r = api.post("/api/movements", json=body)
    assert r.status_code == status, r.text
    return r.json()


def set_price(ticker, price, previous=None, days=0):
    now = dt.datetime.now(dt.UTC) - dt.timedelta(days=days)
    with db.transaction() as s:
        collect.upsert(s, Quote, [{"ticker": ticker, "price": D(price), "previous_close": previous and D(previous),
                                   "quoted_at": now, "fetched_at": now, "source": "brapi"}], ["ticker"])  # fmt: skip


def upload(api, name, content):
    return api.post("/api/imports", files={"file": (name, io.BytesIO(content))})


# --- Acesso e segurança --------------------------------------------------------------------------


def test_every_private_route_requires_login(anonymous):
    paths = anonymous.get("/api/openapi.json").json()["paths"]
    allowed = {"/api/health", "/api/auth/status", "/api/auth/setup", "/api/auth/login", "/api/auth/logout"}
    checked = 0
    for path, methods in paths.items():
        if path in allowed:
            continue
        url = path.replace("{ticker}", "PETR4").replace("{ex_date}", "2026-01-01")
        for name in ("batch_id", "item_id", "movement_id", "rule_id", "simulation_id"):
            url = url.replace("{" + name + "}", "1")
        for method in methods:
            assert anonymous.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked > 35


def test_only_one_user_can_exist(api):
    r = api.post("/api/auth/setup", json={"name": "Outro", "password": PASSWORD})
    assert r.status_code == 409


@pytest.mark.parametrize("password", ["curta", "aaaaaaaaaaaaaaaa"])
def test_weak_password_is_refused(anonymous, password):
    assert anonymous.post("/api/auth/setup", json={"name": "Ana", "password": password}).status_code == 422


def test_cookie_and_stored_secrets(api):
    r = api.post("/api/auth/login", json={"password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = r.cookies["lastro_session"]
    with db.transaction() as s:
        assert token not in set(s.scalars(select(LoginSession.token_hash)))
        assert s.scalar(select(User.password_hash)).startswith("$argon2id$")


def test_brute_force_is_blocked_even_with_the_right_password_afterwards(api):
    api.cookies.clear()
    for _ in range(5):
        assert api.post("/api/auth/login", json={"password": "errada"}).status_code == 401
    assert api.post("/api/auth/login", json={"password": PASSWORD}).status_code == 429


def test_logout_and_password_change_invalidate_old_sessions(api):
    old = api.cookies["lastro_session"]
    r = api.post("/api/auth/password", json={"current": PASSWORD, "new": "outra-senha-bem-longa"})
    assert r.status_code == 204
    assert api.get("/api/portfolio").status_code == 200
    api.cookies.clear()
    api.cookies.set("lastro_session", old, path="/api")
    assert api.get("/api/portfolio").status_code == 401


def test_expired_session_is_refused(api):
    with db.transaction() as s:
        s.execute(text("UPDATE login_session SET expires_at = now() - interval '1 second'"))
    assert api.get("/api/portfolio").status_code == 401


def test_write_from_another_origin_is_refused(api):
    body = {"kind": "BUY", "ticker": "PETR4", "date": str(TODAY), "quantity": "1", "unit_price": "1"}
    assert (
        api.post("/api/movements", json=body, headers={"origin": "https://malicioso.com"}).status_code == 403
    )
    assert api.post("/api/movements", json=body, headers={"x-lastro": ""}).status_code == 403
    assert api.post("/api/movements", json=body, headers={"origin": "http://localhost"}).status_code == 201


def test_unknown_host_is_refused_to_stop_dns_rebinding(api):
    assert api.get("/api/health", headers={"host": "malicioso.com"}).status_code == 400


def test_security_headers_and_no_store(api):
    r = api.get("/api/portfolio")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"


def test_large_bodies_are_refused(api):
    assert api.post("/api/auth/login", content=b"x" * (2 * 1024 * 1024)).status_code == 413

    def stream():
        for _ in range(40):
            yield b"x" * 65536

    assert api.post("/api/auth/login", content=stream()).status_code == 413


def test_validation_error_does_not_echo_the_password(anonymous):
    r = anonymous.post("/api/auth/setup", json={"name": "", "password": "segredo-que-vazou"})
    assert r.status_code == 422 and "segredo" not in r.text


def test_brapi_token_never_leaves_the_server(api, monkeypatch):
    from pydantic import SecretStr

    from lastro.config import get_settings

    monkeypatch.setattr(get_settings(), "brapi_token", SecretStr("tok-secreto"))
    r = api.get("/api/sources")
    assert r.json()["brapi"]["configured"] is True and "tok-secreto" not in r.text


# --- Carteira ------------------------------------------------------------------------------------


def test_ledger_cannot_be_changed_even_by_direct_sql(api):
    move(api)
    for sql in (
        "UPDATE movement SET quantity = 1",
        "DELETE FROM movement",
        "TRUNCATE movement CASCADE",
        "DELETE FROM audit_log",
    ):
        with pytest.raises(DBAPIError, match="aceita apenas inclusão"), db.engine().begin() as c:
            c.execute(text(sql))


def test_portfolio_numbers(api):
    move(api, days=800, costs="5")
    move(api, days=400, unit_price="12", costs="5")
    move(api, "SELL", days=100, quantity="50", unit_price="15", costs="5")
    move(api, "JCP", days=5, amount="100", tax="17.5")
    set_price("PETR4", "20", "19")
    p = api.get("/api/portfolio").json()
    row, totals = p["positions"][0], p["totals"]
    assert isinstance(row["cost"], str)
    assert (D(row["average_price"]), D(row["market_value"])) == (D("11.05"), D(3000))
    assert D(totals["realized"]) == D("192.5")
    assert D(totals["unrealized"]) == D("1342.5")
    assert D(totals["income"]) == D("82.5")
    assert D(row["total_return"]) == D("1342.5") + D("192.5") + D("82.5")
    assert totals["irr"] > 0


def test_annual_return_is_not_extrapolated_from_a_short_period(api):
    move(api, days=30)
    set_price("PETR4", "11")
    assert api.get("/api/portfolio").json()["totals"]["irr"] is None


def test_asset_without_price_is_listed_and_not_counted_as_zero(api):
    move(api)
    move(api, ticker="VALE3")
    set_price("PETR4", "11")
    t = api.get("/api/portfolio").json()["totals"]
    assert t["unpriced"] == ["VALE3"] and t["irr"] is None
    assert D(t["unrealized"]) == D(100)
    h = api.get("/api/portfolio/history").json()
    assert h["estimated"][-1] == ["VALE3"]
    assert D(h["value"][-1]) == D(2100)


def test_old_quote_is_marked_as_stale(api):
    move(api, days=60)
    set_price("PETR4", "11", days=20)
    p = api.get("/api/portfolio").json()
    assert p["positions"][0]["price_stale"] is True and p["totals"]["stale"] == ["PETR4"]


def test_quote_older_than_a_split_is_rebased(api):
    move(api, days=30)
    set_price("PETR4", "10", days=3)
    move(api, "SPLIT", days=1, factor="2")
    row = api.get("/api/portfolio").json()["positions"][0]
    assert (D(row["quantity"]), D(row["market_value"])) == (D(200), D(1000))


def test_correction_is_a_reversal_that_keeps_the_original(api):
    wrong = move(api, quantity="1000")
    assert (
        api.post(f"/api/movements/{wrong['id']}/reverse", json={"reason": "digitei errado"}).status_code
        == 201
    )
    assert api.post(f"/api/movements/{wrong['id']}/reverse", json={"reason": "de novo"}).status_code == 422
    items = api.get("/api/movements").json()["items"]
    assert len(items) == 2 and items[1]["reversed_by"] == items[0]["id"]
    assert api.get("/api/portfolio").json()["positions"] == []


def test_reversal_that_breaks_the_ledger_is_refused(api):
    first = move(api)
    move(api, "SELL", days=5)
    r = api.post(f"/api/movements/{first['id']}/reverse", json={"reason": "x"})
    assert r.status_code == 422 and "inconsistente" in r.json()["detail"]
    assert api.get("/api/movements").json()["total"] == 2


@pytest.mark.parametrize(
    "bad",
    [{"quantity": "0"}, {"quantity": "-1"}, {"unit_price": "NaN"}, {"ticker": "petr"}, {"date": "2999-01-01"},
     {"quantity": "1e30"}, {"extra": 1}],
)  # fmt: skip
def test_invalid_movement_is_refused(api, bad):
    body = {"kind": "BUY", "ticker": "PETR4", "date": str(TODAY), "quantity": "1", "unit_price": "1"} | bad
    assert api.post("/api/movements", json=body).status_code == 422
    assert api.get("/api/movements").json()["total"] == 0


def test_export_neutralizes_formulas(api):
    move(api, notes='=HYPERLINK("http://x")')
    assert "'=HYPERLINK" in api.get("/api/movements/export").text


def test_audit_records_actions(api):
    move(api)
    actions = [a["action"] for a in api.get("/api/audit").json()]
    assert actions == ["movement.create", "auth.setup"]


# --- Importação ----------------------------------------------------------------------------------

ROW = ["05/01/2026", "Compra", "Mercado à Vista", "-", "X", "PETR4", 100, 30.5, 3050]
ROW2 = ["06/01/2026", "Compra", "Mercado à Vista", "-", "X", "VALE3", 10, 60, 600]


def test_import_needs_confirmation_and_overlap_does_not_duplicate(api):
    batch = upload(api, "negociacao.xlsx", sheet(TRADES, ROW, ROW)).json()
    assert batch["counts"] == {"new": 2}
    assert api.get("/api/movements").json()["total"] == 0
    assert api.post(f"/api/imports/{batch['id']}/commit", json={}).json()["movements"] == 2
    assert api.post(f"/api/imports/{batch['id']}/commit", json={}).status_code == 422
    again = upload(api, "outro-nome.xlsx", sheet(TRADES, ROW2, ROW, ROW)).json()
    assert again["counts"] == {"duplicate": 2, "new": 1}
    api.post(f"/api/imports/{again['id']}/commit", json={})
    assert api.get("/api/movements").json()["total"] == 3
    assert api.get("/api/movements").json()["items"][0]["source"] == "B3, Negociação"


def test_import_equal_to_a_manual_entry_is_a_duplicate(api):
    body = {"kind": "BUY", "ticker": "PETR4", "date": "2026-01-05", "quantity": "100", "unit_price": "30.50"}
    assert api.post("/api/movements", json=body).status_code == 201
    assert upload(api, "n.xlsx", sheet(TRADES, ROW)).json()["counts"] == {"duplicate": 1}


def test_similar_trade_from_another_source_asks_for_review(api):
    body = {"kind": "BUY", "ticker": "PETR4", "date": "2026-01-05", "quantity": "100", "unit_price": "30.51"}
    api.post("/api/movements", json=body)
    assert upload(api, "n.xlsx", sheet(TRADES, ROW)).json()["counts"] == {"review": 1}


def test_review_lines_block_until_resolved(api):
    api.post(
        "/api/movements",
        json={"kind": "BUY", "ticker": "ITSA4", "date": "2026-01-05", "quantity": "100", "unit_price": "10"},
    )
    content = sheet(MOVES, ["Debito", "10/03/2026", "Grupamento", "ITSA4 - ITAUSA", "X", 90, "-", "-"])
    batch = upload(api, "m.xlsx", content).json()
    url = f"/api/imports/{batch['id']}"
    assert api.post(f"{url}/commit", json={}).status_code == 422
    item = api.get(url).json()["items"][0]
    data = {"kind": "SPLIT", "ticker": "ITSA4", "date": "2026-03-10", "factor": "0.1"}
    r = api.patch(f"{url}/items/{item['id']}", json={"accept": True, "data": data})
    assert r.status_code == 204, r.text
    assert api.post(f"{url}/commit", json={}).status_code == 200
    assert D(api.get("/api/portfolio").json()["positions"][0]["quantity"]) == D(10)
    assert upload(api, "m.xlsx", content).json()["counts"] == {"duplicate": 1}


def test_failed_commit_registers_nothing(api):
    sale = ["07/01/2026", "Venda", "Mercado à Vista", "-", "X", "PETR4", 500, 30.5, 15250]
    batch = upload(api, "n.xlsx", sheet(TRADES, ROW, sale)).json()
    r = api.post(f"/api/imports/{batch['id']}/commit", json={})
    assert r.status_code == 422 and "Nada foi registrado" in r.json()["detail"]
    assert api.get("/api/movements").json()["total"] == 0
    assert api.get(f"/api/imports/{batch['id']}").json()["status"] == "pending"


def test_reimport_after_reversal_is_possible(api):
    batch = upload(api, "n.xlsx", sheet(TRADES, ROW)).json()
    api.post(f"/api/imports/{batch['id']}/commit", json={})
    identifier = api.get("/api/movements").json()["items"][0]["id"]
    api.post(f"/api/movements/{identifier}/reverse", json={"reason": "teste"})
    again = upload(api, "n.xlsx", sheet(TRADES, ROW)).json()
    assert again["counts"] == {"new": 1}
    assert api.post(f"/api/imports/{again['id']}/commit", json={}).status_code == 200


def test_upcoming_income_stays_out_of_the_result(api):
    when = f"{TODAY + dt.timedelta(days=3):%d/%m/%Y}"
    header = ["Produto", "Tipo", "Tipo de Evento", "Previsão de pagamento", "Instituição", "Conta", "Quantidade",
              "Preço unitário", "Valor líquido"]  # fmt: skip
    batch = upload(
        api, "p.xlsx", sheet(header, ["PETR4 - P", "PN", "Dividendo", when, "X", "1", 100, 0.5, 50])
    ).json()
    assert api.post(f"/api/imports/{batch['id']}/commit", json={}).json()["upcoming"] == 1
    r = api.get("/api/portfolio/income").json()
    assert r["months"] == [] and D(r["upcoming"][0]["net_amount"]) == D(50)
    assert D(api.get("/api/portfolio").json()["totals"]["income"]) == 0
    empty = upload(
        api, "p.xlsx", sheet(header, ["VALE3 - V", "ON", "Dividendo", when, "X", "1", 1, 1, 1])
    ).json()
    api.post(f"/api/imports/{empty['id']}/commit", json={})
    with db.transaction() as s:
        assert list(s.scalars(select(UpcomingIncome.ticker))) == ["VALE3"]


def test_price_file_is_loaded_only_after_confirmation(api, tmp_path):
    content = cotahist_file(tmp_path / "c.zip", record()).read_bytes()
    batch = upload(api, "COTAHIST_A2026.ZIP", content).json()
    assert batch["summary"]["prices"] == 1
    assert api.post(f"/api/imports/{batch['id']}/commit", json={}).json() == {"queued": True}
    assert [j["task_name"] for j in api.jobs.values()] == ["carregar_cotahist"]
    worker.load_prices.func(batch["id"])
    assert api.get(f"/api/imports/{batch['id']}").json()["status"] == "committed"
    with db.transaction() as s:
        assert s.get(Price, ("PETR4", dt.date(2026, 1, 5), "b3")).close == D("30.5")


@pytest.mark.parametrize(
    ("name", "content"),
    [("x.exe", b"MZ"), ("x.xlsx", b"nada"), ("x.csv", b""), ("x.pdf", b"%PDF-1.4"), ("x.zip", b"PK")],
)
def test_bad_uploads_are_explained(api, name, content):
    r = upload(api, name, content)
    assert r.status_code == 422 and r.json()["detail"]


# --- Alertas, planejamento e consultas -----------------------------------------------------------


def test_price_alert_fires_once_and_carries_the_fact_date(api):
    move(api)
    set_price("PETR4", "8", "8.1")
    assert (
        api.post("/api/alerts", json={"kind": "price_below", "ticker": "PETR4", "threshold": "9"}).status_code
        == 201
    )
    for _ in range(2):
        with db.transaction() as s:
            alerts.evaluate(s)
    with db.transaction() as s:
        found = list(s.scalars(select(Notification).where(Notification.kind == "price_below")))
    assert len(found) == 1 and found[0].reference_date == TODAY
    assert api.get("/api/notifications").json()["unread"] >= 1
    api.post("/api/notifications/read")
    assert api.get("/api/notifications").json()["unread"] == 0


def test_stale_quote_does_not_fire_price_alert(api):
    move(api, days=60)
    set_price("PETR4", "8", days=20)
    api.post("/api/alerts", json={"kind": "price_below", "ticker": "PETR4", "threshold": "9"})
    with db.transaction() as s:
        alerts.evaluate(s)
        assert not list(s.scalars(select(Notification).where(Notification.kind == "price_below")))


def test_alert_rule_validation(api):
    assert api.post("/api/alerts", json={"kind": "price_below", "threshold": "9"}).status_code == 422
    assert api.post("/api/alerts", json={"kind": "inventado"}).status_code == 422


SCENARIO = {"price_return": "0.05", "income_yield": "0.06", "long_run_yield": "0.05", "inflation": "0.04"}


def test_simulation_runs_and_is_saved(api):
    body = {"initial": "10000", "monthly": "1000", "years": 10, "scenarios": {"base": SCENARIO}}
    points = api.post("/api/simulations/run", json=body).json()["base"]["points"]
    assert len(points) == 11 and D(points[-1]["invested"]) == D(130_000)
    saved = api.post("/api/simulations", json={"name": "Plano", "params": body}).json()["id"]
    assert api.get("/api/simulations").json()[0]["id"] == saved
    assert api.delete(f"/api/simulations/{saved}").status_code == 204
    assert api.get("/api/simulations/defaults").json()["inflation_basis"].startswith("Hipótese")


def test_backtest_without_prices_ends_with_an_explanation(api):
    r = api.post("/api/backtests", json={"start": "2020-05-01", "end": "2024-05-01"})
    identifier = r.json()["id"]
    worker.backtest.func(identifier)
    done = api.get(f"/api/simulations/{identifier}").json()
    assert done["status"] == "failed" and "COTAHIST" in done["result"]["error"]


def test_search_escapes_wildcards_and_official_assets_are_read_only(api):
    with db.transaction() as s:
        s.add(Asset(ticker="PETR4", kind="STOCK", name="PETROBRAS", source="CVM", listed_until=TODAY.year))
    assert api.get("/api/assets", params={"q": "petro"}).json()["total"] == 1
    assert api.get("/api/assets", params={"q": "%"}).json()["total"] == 0
    assert api.patch("/api/assets/PETR4", json={"kind": "FII", "name": "x"}).status_code == 409
    assert api.get("/api/assets/ZZZZ3").status_code == 404


def test_sync_is_queued_once(api):
    assert api.post("/api/sources/sync").json() == {"queued": True}
    assert api.post("/api/sources/sync").json() == {"queued": False}


def test_unknown_api_route_is_json_404(api):
    assert api.get("/api/nada").status_code == 404


def test_manual_ledger_write_requires_user_row(api):
    with db.transaction() as s:
        assert s.scalar(select(Movement).limit(1)) is None
        assert s.scalar(select(AuditLog.action).limit(1)) == "auth.setup"
        assert auth.user_of(s, "inexistente") is None


def test_simultaneous_sales_cannot_oversell(api):
    move(api, quantity="100", unit_price="10")
    body = {"kind": "SELL", "ticker": "PETR4", "date": str(TODAY), "quantity": "80", "unit_price": "11"}
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(
            r.status_code for r in pool.map(lambda _: api.post("/api/movements", json=body), range(4))
        )
    assert codes == [201, 422, 422, 422]
