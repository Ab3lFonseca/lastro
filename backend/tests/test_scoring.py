import datetime as dt
from decimal import Decimal as D

import pytest

from lastro.domain.fundamentals import FilingData, Fundamentals, cagr
from lastro.domain.methodology import BASE, CATALOG, FII, OVERRIDES, curves, sector_group
from lastro.domain.risk import PriceStats, price_stats
from lastro.domain.scoring import Context, FundPoint, PriceInput, analyze, interpolate

NOW = dt.date(2026, 6, 1)
HEALTHY = {
    "revenue": 1000, "net_income": 150, "net_income_parent": 150, "ebit": 220, "depreciation": -30, "equity": 800,
    "minority_equity": 0, "debt_short": 50, "debt_long": 250, "cash": 100, "financial_investments": 0,
    "current_assets": 400, "current_liabilities": 200, "operating_cash_flow": 200, "capex": 50,
    "dividends_paid": 60, "shares": 100, "total_assets": 1500,
}  # fmt: skip


def company(last=None, years=6, **overrides):
    filings = []
    for n in range(years):
        year = 2025 - (years - 1 - n)
        data = HEALTHY | overrides
        if n == years - 1 and last:
            data |= last
        facts = {(k, "cur"): D(str(v)) for k, v in data.items() if v is not None}
        filings.append(FilingData("DFP", dt.date(year, 12, 31), dt.date(year + 1, 3, 1), 1, facts))
    return Fundamentals(filings, NOW)


def stats(**kw):
    base = {"observations": 500, "first": dt.date(2024, 6, 1), "last": NOW, "volatility": 0.25, "max_drawdown": -0.25,
            "beta": 0.9, "turnover_median": D(50_000_000), "change_12m": 0.1, "fx_beta": 0.1}  # fmt: skip
    return PriceStats(**(base | kw))


def run(f=None, sector="general", price="20", st=None, **kw):
    p = PriceInput(D(price), NOW, "teste") if price else None
    return analyze(Context("AAAA3", sector, NOW, p, st or stats(), f or company(), **kw))


def value(result, code):
    return next(i for i in result["indicators"] if i["code"] == code)


def test_indicator_values_by_hand():
    r = run()
    assert value(r, "pl")["value"] == pytest.approx(2000 / 150)
    assert value(r, "pvp")["value"] == pytest.approx(2.5)
    assert value(r, "ev_ebitda")["value"] == pytest.approx((2000 + 200) / 250)
    assert value(r, "roe")["value"] == pytest.approx(150 / 800)
    assert value(r, "roic")["value"] == pytest.approx(220 * 0.66 / 1000)
    assert value(r, "net_debt_ebitda")["value"] == pytest.approx(200 / 250)
    assert value(r, "payout")["value"] == pytest.approx(0.4)
    assert value(r, "dy")["value"] == pytest.approx(0.03)
    assert value(r, "fcf_cover")["value"] == pytest.approx(150 / 60)
    assert value(r, "pl")["ref_date"] == "2025-12-31"


def test_contributions_add_up_to_the_score():
    r = run()
    total = sum(line["contribution"] for d in r["dimensions"] for line in d["lines"])
    assert total == pytest.approx(r["score"])
    assert sum(d["effective_weight"] for d in r["dimensions"]) == pytest.approx(1)


def test_missing_data_lowers_coverage_and_is_not_zero():
    full, partial = run(), run(company(capex=None, debt_long=None))
    assert value(partial, "net_debt_ebitda")["status"] == "missing"
    assert value(partial, "net_debt_ebitda")["value"] is None
    assert partial["data_quality"]["coverage"] < full["data_quality"]["coverage"]


def test_no_overall_score_without_minimum_coverage():
    r = run(company(years=1), price=None, st=PriceStats())
    assert r["score"] is None and r["data_quality"]["level"] == "baixa"


def test_without_price_there_is_only_a_labelled_partial_score():
    r = run(price=None, st=PriceStats())
    assert r["score"] is None and r["partial_score"] > 0
    assert run()["partial_score"] is None


def test_bank_marks_debt_indicators_as_not_applicable():
    r = run(sector="bank")
    assert value(r, "net_debt_ebitda")["status"] == "not_applicable"
    assert "fcf_cover" not in curves("bank")


def test_loss_scores_zero_on_price_to_earnings_instead_of_disappearing():
    r = run(company(last={"net_income": -10, "net_income_parent": -10}))
    line = next(x for d in r["dimensions"] for x in d["lines"] if x["code"] == "pl")
    assert line["points"] == 0
    assert "payout_loss" in {f["code"] for f in r["dividend_flags"]}


def test_company_that_never_paid_has_no_cover_and_no_alarm():
    r = run(company(dividends_paid=0))
    assert value(r, "fcf_cover")["status"] == "not_applicable"
    assert value(r, "dy")["value"] == 0
    assert "cash" not in {f["code"] for f in r["dividend_flags"]}


@pytest.mark.parametrize(
    ("last", "st", "code"),
    [
        ({"dividends_paid": 300}, stats(change_12m=-0.5), "price_drop"),
        ({"dividends_paid": 200}, None, "payout"),
        ({"dividends_paid": 140, "capex": 150}, None, "cash"),
        ({"dividends_paid": 149}, None, "extraordinary"),
        ({"net_income": 400, "net_income_parent": 400}, None, "non_recurring"),
    ],
)
def test_dividend_traps(last, st, code):
    assert code in {f["code"] for f in run(company(last=last), st=st)["dividend_flags"]}


def test_healthy_company_has_no_trap():
    assert run()["dividend_flags"] == []


def test_stale_price_is_declared():
    f = company()
    old = PriceInput(D(20), NOW - dt.timedelta(days=30), "teste")
    r = analyze(Context("AAAA3", "general", NOW, old, stats(), f))
    assert r["data_quality"]["stale"] and any("30 dias" in i for i in r["data_quality"]["issues"])


def test_unit_price_is_divided_by_its_shares_and_unknown_composition_is_not_guessed():
    assert value(run(price="100", shares_per_security=5), "pl")["value"] == pytest.approx(2000 / 150)
    unknown = value(run(shares_per_security=None), "pl")
    assert unknown["status"] == "missing" and "unit" in unknown["note"]


def fund(yields, nav=lambda n: 100):
    months = [dt.date(2023 + (n + 4) // 12, (n + 4) % 12 + 1, 1) for n in range(36)]
    return [FundPoint(m, D(str(nav(n))), D(str(yields(n))), D(10**9), 50_000) for n, m in enumerate(months)]


def test_fund_uses_monthly_report():
    c = Context("AAAA11", "fii", NOW, PriceInput(D(90), NOW, "t"), stats(), fund=fund(lambda n: 0.008))
    r = analyze(c)
    assert value(r, "dy")["value"] == pytest.approx(0.096)
    assert value(r, "pvp")["value"] == pytest.approx(0.9)
    assert r["score"] is not None


def test_fund_consuming_its_equity_is_flagged():
    points = fund(lambda n: 0.013, lambda n: 100 * 0.99**n)
    r = analyze(Context("AAAA11", "fii", NOW, PriceInput(D(70), NOW, "t"), stats(), fund=points))
    assert "nav_erosion" in {f["code"] for f in r["dividend_flags"]}


def test_every_curve_is_valid_and_documented():
    for rules in (BASE, FII, *OVERRIDES.values()):
        for code, (_, weight, curve) in rules.items():
            assert code in CATALOG and weight > 0
            assert [x for x, _ in curve] == sorted({x for x, _ in curve}), code
            assert all(0 <= y <= 100 for _, y in curve)


def test_interpolation():
    curve = ((0, 0), (10, 100))
    assert [interpolate(curve, x) for x in (-5, 5, 20)] == [0, 50, 100]


def test_sector_includes_holdings():
    assert sector_group("Emp. Adm. Part. - Energia Elétrica") == "energy"
    assert sector_group(None) == "general"


def test_growth_needs_positive_ends():
    assert cagr([(2020, D(-1)), (2021, D(1)), (2022, D(1)), (2023, D(1))]) is None
    rate, years = cagr([(2020, D(100)), (2021, D(1)), (2022, D(1)), (2023, D("133.1"))])
    assert years == 3 and float(rate) == pytest.approx(0.1)


def days(n):
    return [dt.date(2025, 1, 1) + dt.timedelta(days=i) for i in range(n)]


def test_registered_split_removes_the_fake_crash():
    d = days(200)
    prices = [(x, D(100) if i < 150 else D(50)) for i, x in enumerate(d)]
    adjusted = price_stats(prices, [(d[150], D(2))])
    assert adjusted.max_drawdown == 0 and not adjusted.suspicious


def test_unregistered_split_is_flagged_and_history_before_it_is_dropped():
    d = days(200)
    raw = price_stats([(x, D(100) if i < 150 else D(50)) for i, x in enumerate(d)])
    assert raw.suspicious == [d[150]]
    assert raw.max_drawdown is None and raw.volatility == 0
