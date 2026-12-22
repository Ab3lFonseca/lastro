"""Amostras reais da CVM (ODbL), recortadas para poucas companhias."""

import datetime as dt
import zipfile
from decimal import Decimal as D
from pathlib import Path

import pytest

from lastro.domain.fundamentals import FilingData, Fundamentals
from lastro.sources import cvm
from lastro.sources.http import SourceError

F = Path(__file__).parent / "fixtures"
PETR, ITUB, PSSA, SAPR = (
    "33.000.167/0001-01",
    "60.872.504/0001-23",
    "02.149.205/0001-69",
    "76.484.013/0001-45",
)
MI = D(1_000_000)


@pytest.fixture(scope="module")
def filed():
    names = (("dfp2024.zip", "DFP", 2024), ("dfp2025.zip", "DFP", 2025), ("itr2026.zip", "ITR", 2026))
    return [(d, i) for f, d, y in names for i in cvm.read_statements(F / f, d, y, {PETR, ITUB, PSSA, SAPR})]


def series(filed, cnpj, as_of=dt.date(2026, 12, 22)):
    return Fundamentals(
        [
            FilingData(d, i.statement.ref_date, i.received_at, i.statement.version,
                       {k: v[0] for k, v in i.statement.facts.items()}, tuple(i.statement.warnings))
            for d, i in filed if i.statement.cnpj == cnpj
        ],
        as_of,
    )  # fmt: skip


def test_petrobras_last_twelve_months(filed):
    f = series(filed, PETR)
    assert f.latest.ref_date == dt.date(2026, 9, 30)
    assert f.ttm("net_income") == (110_605 + 125_039 - 94_952) * MI


def test_quarterly_income_uses_the_accumulated_period(filed):
    f = series(filed, PETR)
    assert f.latest.get("net_income") == 125_039 * MI
    assert f.latest.get("net_income", "prev") == 94_952 * MI


def test_as_of_date_hides_later_filings(filed):
    f = series(filed, PETR, dt.date(2026, 4, 30))
    assert f.latest.doc == "DFP"
    assert f.ttm("net_income") == 110_605 * MI
    assert all(a.received_at <= dt.date(2026, 4, 30) for a in f.annuals)


def test_equity_account_changes_by_sector(filed):
    assert series(filed, PETR).annuals[-1].get("equity") == 417_587 * MI
    assert series(filed, ITUB).annuals[-1].get("equity") == 215_076 * MI


def test_share_count_reported_in_thousands_is_corrected(filed):
    assert series(filed, PSSA).annuals[-1].get("shares") == D(646_586 - 6_226) * 1000
    assert series(filed, ITUB).annuals[-1].get("shares") == D(11_026_869 - 345) * 1000
    assert series(filed, PETR).annuals[-1].get("shares") == D(12_888_732_761)


def test_paid_dividends_and_capex_from_cash_flow(filed):
    last = series(filed, PETR).annuals[-1]
    assert last.get("dividends_paid") == 45_205 * MI
    assert last.get("capex") == 108_714 * MI


def test_accounts_keep_their_origin(filed):
    statement = next(i.statement for d, i in filed if d == "DFP" and i.statement.cnpj == ITUB)
    assert statement.facts["equity", "cur"][1].startswith("2.08 ")


def test_securities_and_unit_composition():
    rows = {r.ticker: r for r in cvm.read_securities(F / "fca2026.zip", 2026)}
    assert rows["PETR4"].kind == "STOCK"
    assert (rows["SAPR11"].unit_on, rows["SAPR11"].unit_pn) == (1, 4)
    assert (rows["KLBN11"].unit_on, rows["KLBN11"].unit_pn) == (1, 4)
    assert rows["BMGB11"].unit_on is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1 ON / 2 PN", (1, 2)), ("1 ação ordinária e 4 ações preferenciais", (1, 4)), ("1 KLBN3 + 4 KLBN4", (1, 4)),
     ("2 ações preferenciais e 1 ação ordinária", (1, 2)), ("1 ON e 2PNs", (1, 2)), ("1 ON E 2 PNA", (1, 2)),
     ("1 PN + 3 Recibos de Subscrição", None), ("", None), (None, None)],
)  # fmt: skip
def test_unit_text(text, expected):
    assert cvm.parse_unit(text) == expected


def test_funds():
    rows = [r for r in cvm.read_funds(F / "fii2026.zip", 2026) if r.ticker == "HGLG11"]
    assert len(rows) >= 9
    assert all(0 <= r.dividend_yield < D("0.05") and r.nav_per_share > 100 for r in rows)


def test_notices_only_from_relevant_categories():
    rows = list(cvm.read_notices(F / "ipe2026.zip", 2026, {SAPR}))
    assert rows and {r.category for r in rows} <= cvm.NOTICE_CATEGORIES


def test_corrupted_or_changed_archives_are_refused(tmp_path):
    whole = (F / "dfp2025.zip").read_bytes()
    broken = tmp_path / "dfp.zip"
    broken.write_bytes(whole[: len(whole) // 2])
    with pytest.raises(SourceError, match="corrompido"):
        cvm.read_statements(broken, "DFP", 2025, {PETR})
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("dfp_cia_aberta_2025.csv", "A;B\n1;2\n")
    with pytest.raises(SourceError, match="formato da CVM mudou"):
        cvm.read_statements(tmp_path / "x.zip", "DFP", 2025, {PETR})
