import datetime as dt
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from lastro.domain import backtest
from lastro.domain.allocation import Candidate, Limits, allocate
from lastro.domain.simulator import Assumptions, simulate


def assume(**kw):
    base = {"initial": D(0), "monthly": D(0), "years": 10, "price_return": D(0), "income_yield": D(0),
            "long_run_yield": D(0), "inflation": D(0)}  # fmt: skip
    return Assumptions(**(base | kw))


def test_deposits_match_the_annuity_due_formula():
    p = simulate(assume(initial=D(10_000), monthly=D(500), price_return=D("0.08")))
    i = 1.08 ** (1 / 12) - 1
    expected = 10_000 * 1.08**10 + 500 * ((1 + i) ** 120 - 1) / i * (1 + i)
    assert float(p.points[-1].value) == pytest.approx(expected, rel=1e-12)


def test_reinvested_income_compounds_monthly():
    p = simulate(assume(initial=D(1000), years=1, income_yield=D("0.12"), long_run_yield=D("0.12")))
    assert float(p.points[-1].value) == pytest.approx(1000 * 1.01**12)


def test_without_reinvestment_income_is_paid_out_and_capital_stays():
    p = simulate(
        assume(initial=D(1000), years=1, income_yield=D("0.12"), long_run_yield=D("0.12"), reinvest=False)
    )
    assert p.points[-1].value == 1000
    assert float(p.points[-1].income_accumulated) == pytest.approx(120)


def test_inflation_only_changes_real_values():
    p = simulate(assume(initial=D(1000), price_return=D("0.05"), inflation=D("0.05")))
    assert float(p.points[-1].value_real) == pytest.approx(1000)


def test_yield_converges_instead_of_staying_at_todays_level():
    p = simulate(
        assume(initial=D(1000), income_yield=D("0.14"), long_run_yield=D("0.06"), convergence_years=5)
    )
    assert p.points[0].income_yield == D("0.14")
    assert p.points[5].income_yield < D("0.063")
    assert p.points[-1].income_yield == D("0.06")


def test_tax_and_costs_reduce_income_and_value():
    free = simulate(assume(initial=D(1000), monthly=D(100), income_yield=D("0.1"), long_run_yield=D("0.1")))
    paid = simulate(
        assume(initial=D(1000), monthly=D(100), income_yield=D("0.1"), long_run_yield=D("0.1"),
               income_tax=D("0.175"), trade_cost=D("0.001"), annual_cost=D("0.002"))
    )  # fmt: skip
    assert paid.points[-1].value < free.points[-1].value
    assert paid.points[0].income_month == free.points[0].income_month * D("0.825")


def test_target_month_uses_real_income():
    kw = {"initial": D(100_000), "income_yield": D("0.06"), "long_run_yield": D("0.06"), "price_return": D("0.05"),
          "target_income": D(600), "years": 40}  # fmt: skip
    nominal, real = simulate(assume(**kw)), simulate(assume(**kw, inflation=D("0.05")))
    assert nominal.target_month < real.target_month


A = Candidate("AAAA3", "bank", D(10), D(80))
B = Candidate("BBBB3", "energy", D(20), D(70))


def test_allocation_buys_whole_units_within_budget_and_limits():
    limits = Limits(fixed_cost=D(1), percent_cost=D("0.001"))
    plan = allocate(D(1000), [A, B], {}, limits)
    assert sum(p.total for p in plan.purchases) + plan.leftover == D(1000)
    assert {p.ticker for p in plan.purchases} == {"AAAA3", "BBBB3"}
    assert all(p.quantity * p.price <= limits.asset * 12_000 for p in plan.purchases)


def test_allocation_avoids_a_concentrated_sector_and_explains():
    held = {"CCCC3": ("bank", D(50_000)), "DDDD3": ("energy", D(20_000))}
    plan = allocate(D(1000), [A], held, Limits())
    assert plan.purchases == [] and plan.leftover == D(1000)
    assert "setor" in plan.skipped["AAAA3"]


def test_allocation_without_affordable_asset_keeps_the_money():
    plan = allocate(D(5), [A, B], {}, Limits())
    assert plan.leftover == D(5) and "unidade" in plan.skipped["AAAA3"]


@given(
    st.decimals("1", "50000", places=2),
    st.lists(st.tuples(st.decimals("0.5", "900", places=2), st.integers(0, 100)), min_size=1, max_size=12),
)
def test_allocation_never_overspends(budget, items):
    names = [Candidate(f"T{i:03d}3", str(i % 3), p, D(s)) for i, (p, s) in enumerate(items)]
    plan = allocate(budget, names, {}, Limits(fixed_cost=D("0.5"), percent_cost=D("0.0003")))
    assert plan.leftover >= 0
    assert sum(p.total for p in plan.purchases) + plan.leftover == budget


def calendar(n=300):
    days, d = [], dt.date(2025, 1, 1)
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)
    return days


def test_backtest_executes_after_the_decision_and_charges_costs():
    days = calendar()
    flat = [(d, 10.0) for d in days]
    seen = []

    def select(day):
        seen.append(day)
        return ["AAAA3"], 1

    r = backtest.run(days, [days[0], days[100]], select, lambda _: flat, flat, 0.01)
    assert seen == [days[0], days[100]]
    assert [x.executed_on for x in r.rebalances] == [days[1], days[101]]
    assert r.strategy[-1] == pytest.approx(0.99)  # só a primeira compra gira a carteira


def test_backtest_price_jump_on_decision_day_is_not_captured():
    days = calendar()
    jump = [(d, 10.0 if i < 50 else 20.0) for i, d in enumerate(days)]
    r = backtest.run(days, [days[50]], lambda _: (["AAAA3"], 1), lambda _: jump, jump, 0)
    assert r.strategy[-1] == pytest.approx(1)


def test_backtest_delisted_asset_becomes_cash_and_is_reported():
    days = calendar()
    gone = [(d, 10.0 - i * 0.05) for i, d in enumerate(days[:100])]
    r = backtest.run(days, [days[0]], lambda _: (["AAAA3"], 1), lambda _: gone, [(d, 1.0) for d in days], 0)
    assert r.lost_quotes[0]["ticker"] == "AAAA3"
    assert r.strategy[-1] == pytest.approx(gone[-1][1] / gone[1][1])


def test_backtest_metrics_are_empty_without_enough_data():
    assert backtest.metrics([dt.date(2025, 1, 1)], [1.0])["annual"] is None
