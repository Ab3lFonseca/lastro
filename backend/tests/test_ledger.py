import datetime as dt
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from lastro.domain.ledger import Entry, LedgerError, replay
from lastro.domain.returns import PriceBook, daily_values, xirr


def day(n: int) -> dt.date:
    return dt.date(2026, 1, 5) + dt.timedelta(days=n)


def buy(i, n, q, p, c="0", t="AAAA3"):
    return Entry(i, "BUY", t, day(n), D(q), D(p), costs=D(c))


def sell(i, n, q, p, c="0", t="AAAA3"):
    return Entry(i, "SELL", t, day(n), D(q), D(p), costs=D(c))


def test_average_price_includes_costs_and_sale_keeps_average():
    positions, _ = replay(
        [buy(1, 0, "100", "10", "5"), buy(2, 1, "100", "12", "5"), sell(3, 2, "50", "15", "5")]
    )
    p = positions["AAAA3"]
    assert p.average == D("11.05")
    assert p.quantity == D(150)
    assert p.realized == D("192.50")


def test_sale_above_position_is_rejected():
    with pytest.raises(LedgerError, match="maior que a posição"):
        replay([buy(1, 0, "10", "10"), sell(2, 1, "11", "10")])


def test_buy_and_sell_same_day_do_not_depend_on_insertion_order():
    positions, _ = replay([sell(1, 0, "10", "12"), buy(2, 0, "10", "10")])
    assert positions["AAAA3"].realized == D(20)


def test_full_sale_resets_cost_and_next_buy_starts_clean():
    positions, _ = replay([buy(1, 0, "3", "10"), sell(2, 1, "3", "11"), buy(3, 2, "7", "20")])
    assert positions["AAAA3"].average == D(20)


@pytest.mark.parametrize(("factor", "quantity", "average"), [("2", 200, "5"), ("0.1", 10, "100")])
def test_split_and_reverse_split_preserve_cost(factor, quantity, average):
    positions, flows = replay([buy(1, 0, "100", "10"), Entry(2, "SPLIT", "AAAA3", day(1), factor=D(factor))])
    p = positions["AAAA3"]
    assert (p.quantity, p.cost, p.average) == (D(quantity), D(1000), D(average))
    assert len(flows) == 1


def test_bonus_adds_declared_cost_without_cash_flow():
    positions, flows = replay([buy(1, 0, "100", "10"), Entry(2, "BONUS", "AAAA3", day(1), D(10), D(5))])
    assert positions["AAAA3"].cost == D(1050)
    assert positions["AAAA3"].quantity == D(110)
    assert len(flows) == 1


def test_amortization_reduces_cost_and_excess_is_gain():
    base = [buy(1, 0, "10", "10")]
    p, _ = replay([*base, Entry(2, "AMORTIZATION", "AAAA3", day(1), amount=D(30))])
    assert (p["AAAA3"].cost, p["AAAA3"].realized) == (D(70), D(0))
    p, _ = replay([*base, Entry(2, "AMORTIZATION", "AAAA3", day(1), amount=D(130))])
    assert (p["AAAA3"].cost, p["AAAA3"].realized) == (D(0), D(30))


def test_income_is_net_and_separate_from_result():
    positions, _ = replay(
        [buy(1, 0, "10", "10"), Entry(2, "JCP", "AAAA3", day(1), amount=D(100), tax=D("17.5"))]
    )
    assert positions["AAAA3"].income == D("82.5")
    assert positions["AAAA3"].realized == 0


def test_reversal_removes_the_original_entry():
    entries = [
        buy(1, 0, "10", "10"),
        buy(2, 0, "90", "10"),
        Entry(3, "REVERSAL", "AAAA3", day(5), reverses_id=2),
    ]
    positions, _ = replay(entries)
    assert positions["AAAA3"].quantity == D(10)


@given(
    st.lists(st.tuples(st.integers(1, 1000), st.decimals("0.01", "999", places=2)), min_size=1, max_size=25)
)
def test_selling_everything_returns_total_profit(trades):
    entries = [buy(i, i, str(q), str(p)) for i, (q, p) in enumerate(trades)]
    total = sum(q for q, _ in trades)
    paid = sum(D(q) * p for q, p in trades)
    positions, _ = replay([*entries, sell(999, 99, str(total), "50")])
    position = positions["AAAA3"]
    assert position.quantity == 0 and position.cost == 0
    assert abs(position.realized - (D(total) * 50 - paid)) < D("1e-15")


def test_xirr_matches_known_annual_rate():
    assert xirr([(dt.date(2025, 1, 1), D(-1000)), (dt.date(2026, 1, 1), D(1100))]) == pytest.approx(
        0.10, abs=1e-8
    )


def test_xirr_matches_spreadsheet_reference():
    # Exemplo da documentação do XIRR do Excel: resultado publicado 0,373362535.
    flows = [
        ("2008-01-01", -10000),
        ("2008-03-01", 2750),
        ("2008-10-30", 4250),
        ("2009-02-15", 3250),
        ("2009-04-01", 2750),
    ]
    assert xirr([(dt.date.fromisoformat(d), D(v)) for d, v in flows]) == pytest.approx(0.373362535, abs=1e-6)


def test_xirr_without_sign_change_is_undefined():
    assert xirr([(day(0), D(-10)), (day(30), D(-10))]) is None


def test_twr_ignores_the_timing_of_deposits():
    prices = PriceBook({"AAAA3": [(day(0), D(10)), (day(1), D(20)), (day(2), D(10))]})
    series = daily_values([buy(1, 0, "1", "10"), buy(2, 1, "100", "20")], prices, day(2))
    # O ativo subiu 100% e caiu 50%: TWR zero, embora o investidor tenha perdido dinheiro.
    assert series[-1].twr == 0
    assert series[-1].value == D(1010)
    assert series[-1].invested == D(2010)


def test_twr_counts_income_as_return():
    prices = PriceBook({"AAAA3": [(day(0), D(10)), (day(1), D(9))]})
    entries = [buy(1, 0, "100", "10"), Entry(2, "DIVIDEND", "AAAA3", day(1), amount=D(100))]
    assert abs(daily_values(entries, prices, day(1))[-1].twr) < D("1e-20")


def test_split_does_not_create_fake_loss_or_gain():
    prices = PriceBook({"AAAA3": [(day(0), D(10)), (day(3), D(5))]})
    entries = [buy(1, 0, "100", "10"), Entry(2, "SPLIT", "AAAA3", day(1), factor=D(2))]
    assert [v.value for v in daily_values(entries, prices, day(3))] == [D(1000)] * 4


def test_missing_price_is_flagged_and_never_zero():
    series = daily_values([buy(1, 0, "10", "10", "1")], PriceBook({}), day(1))
    assert series[-1].value == D(101)
    assert series[-1].estimated == ("AAAA3",)
