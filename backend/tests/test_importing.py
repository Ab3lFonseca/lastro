import datetime as dt
import io
import zipfile
from decimal import Decimal as D

import pytest
from openpyxl import Workbook
from reportlab.pdfgen import canvas

from lastro import db
from lastro.importing import cotahist
from lastro.importing.b3 import read_workbook
from lastro.importing.common import ImportFailure, fingerprints, parse_number, parse_ticker
from lastro.importing.sinacor import read_note
from lastro.importing.table import read_csv, template
from lastro.models import Asset, Price


def sheet(*rows) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


TRADES = ["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
          "Código de Negociação", "Quantidade", "Preço", "Valor"]  # fmt: skip
MOVES = ["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário",
         "Valor da Operação"]  # fmt: skip


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1.234,56", D("1234.56")),
        ("R$ 10,00", D(10)),
        ("0.5", D("0.5")),
        ("-", None),
        (28.6, D("28.6")),
        ("", None),
    ],
)
def test_numbers(text, value):
    assert parse_number(text) == value


@pytest.mark.parametrize("text", ["1.000", "12.345.678", "abc", "NaN", "Infinity"])
def test_ambiguous_or_invalid_number_is_refused(text):
    with pytest.raises(ValueError, match="Número"):
        parse_number(text)


def test_ticker_drops_fractional_suffix_and_name():
    assert parse_ticker("PETR4F") == "PETR4"
    assert parse_ticker("BPAC11 - BANCO BTG") == "BPAC11"


def test_trades_sheet_with_title_lines_and_footer():
    parsed = read_workbook(
        sheet(
            ["Extrato de Negociação"], [None],
            TRADES,
            ["05/01/2026", "Compra", "Mercado à Vista", "-", "CORRETORA X", "PETR4", 100, 30.5, 3050],
            ["06/01/2026", "Venda", "Mercado Fracionário", "-", "CORRETORA X", "PETR4F", 7, "31,10", "217,70"],
            ["06/01/2026", "Compra", "Opção de Compra", "16/01/2026", "CORRETORA X", "PETRA300", 100, 1, 100],
            ["Total", None, None, None, None, None, 207, None, 3367.7],
        )
    )  # fmt: skip
    assert parsed.layout == "b3-negociacao"
    assert [r.status for r in parsed.rows] == ["new", "new", "ignored"]
    assert parsed.rows[1].data["ticker"] == "PETR4"
    assert parsed.rows[1].data["unit_price"] == D("31.10")


def test_movement_sheet_covers_each_event():
    d, i = "10/03/2026", "CORRETORA"
    parsed = read_workbook(
        sheet(
            MOVES,
            ["Credito", d, "Transferência - Liquidação", "PETR4 - PETROBRAS", i, 100, 30, 3000],
            ["Credito", d, "Juros Sobre Capital Próprio", "ITUB4 - ITAU", i, 100, 0.25, 21.25],
            ["Credito", d, "Rendimento", "HGLG11 - CSHG", i, 10, 1.1, 11],
            ["Credito", d, "Rendimento", "ITSA4 - ITAUSA", i, 10, 0.01, 0.1],
            ["Credito", d, "Desdobro", "ITSA4 - ITAUSA", i, 100, "-", "-"],
            ["Credito", d, "Bonificação em Ativos", "ITSA4 - ITAUSA", i, 5, 18.89, 94.45],
            ["Debito", d, "Grupamento", "MGLU3 - MAGALU", i, 10, "-", "-"],
            ["Credito", d, "Leilão de Fração", "ITSA4 - ITAUSA", i, 0.5, 10, 5],
            ["Credito", d, "Evento Inédito", "ITSA4 - ITAUSA", i, 1, 1, 1],
            ["Debito", d, "Dividendo", "ITSA4 - ITAUSA", i, 1, 1, 1],
        )
    )
    assert [(r.status, r.data.get("kind")) for r in parsed.rows] == [
        ("ignored", None), ("new", "JCP"), ("new", "FII_INCOME"), ("new", "OTHER_INCOME"), ("new", "SPLIT"),
        ("review", "BONUS"), ("review", "SPLIT"), ("new", "SELL"), ("review", None), ("review", "DIVIDEND"),
    ]  # fmt: skip


def test_income_sheets_received_and_upcoming():
    received = read_workbook(
        sheet(["Produto", "Pagamento", "Tipo de Evento", "Instituição", "Quantidade", "Preço unitário", "Valor líquido"],
              ["PETR4 - PETROBRAS", "20/06/2026", "Dividendo", "X", 100, 0.5, 50])
    )  # fmt: skip
    assert (received.layout, received.rows[0].data["amount"]) == ("b3-proventos", D(50))
    upcoming = read_workbook(
        sheet(["Produto", "Tipo", "Tipo de Evento", "Previsão de pagamento", "Instituição", "Conta", "Quantidade",
               "Preço unitário", "Valor líquido"],
              ["PETR4 - PETROBRAS", "PN", "Dividendo", "-", "X", "1", 100, 0.5, 50])
    )  # fmt: skip
    assert upcoming.layout == "b3-provisionados"
    assert upcoming.rows[0].data["pay_date"] is None and upcoming.rows[0].data["upcoming"]


def test_same_fact_in_two_layouts_has_the_same_fingerprint():
    a = read_workbook(
        sheet(MOVES, ["Credito", "20/06/2026", "Dividendo", "PETR4 - P", "X", 100, 0.5000001, 50])
    )
    b = read_workbook(
        sheet(["Produto", "Pagamento", "Tipo de Evento", "Instituição", "Quantidade", "Preço unitário", "Valor líquido"],
              ["PETR4 - PETROBRAS", "20/06/2026", "Dividendo", "OUTRO NOME", 100, 0.5, 50])
    )  # fmt: skip
    assert fingerprints(a.rows) == fingerprints(b.rows)


def test_identical_trades_on_the_same_day_are_distinct():
    row = ["05/01/2026", "Compra", "Mercado à Vista", "-", "X", "PETR4", 100, 30.5, 3050]
    prints = fingerprints(read_workbook(sheet(TRADES, row, row)).rows)
    assert len(set(prints)) == 2


def test_unknown_or_broken_workbook_is_explained():
    with pytest.raises(ImportFailure, match="Cabeçalho não reconhecido"):
        read_workbook(sheet(["a", "b"], [1, 2]))
    with pytest.raises(ImportFailure, match="xlsx válido"):
        read_workbook(b"PK\x03\x04lixo")


def test_csv_template_is_valid_and_errors_point_to_the_line():
    rows = read_csv(template().encode()).rows
    assert [r.data["kind"] for r in rows] == ["BUY", "JCP", "SPLIT"]
    bad = read_csv(b"tipo;ativo;data;quantidade;preco\ncompra;PETR4;31/02/2026;1;1\npix;PETR4;01/02/2026;1;1")
    assert [(r.line, r.status) for r in bad.rows] == [(2, "review"), (3, "review")]
    assert "Data inválida" in bad.rows[0].reason


def pdf(lines) -> bytes:
    out = io.BytesIO()
    c = canvas.Canvas(out)
    for n, line in enumerate(lines):
        c.drawString(20, 800 - 14 * n, line)
    c.save()
    return out.getvalue()


NOTE = [
    "Nr. nota Folha Data pregão", "12345 1 05/03/2026", "Negócios realizados",
    "1-BOVESPA C VISTA PETROBRAS PN N2 100 30,00 3.000,00 D",
    "1-BOVESPA C FRACIONARIO ITAUSA PN EJ N1 # 10 10,00 100,00 D",
    "1-BOVESPA V VISTA VALE ON NM 10 60,00 600,00 C",
    "Líquido para 07/03/2026 2.503,70 D",
]  # fmt: skip


def test_brokerage_note_allocates_costs_from_the_net_value():
    parsed = read_note(pdf(NOTE), {"PETROBRAS PN": "PETR4"}.get)
    assert all(r.status == "review" for r in parsed.rows)
    assert [r.data["ticker"] for r in parsed.rows] == ["PETR4", None, None]
    assert sum(r.data["costs"] for r in parsed.rows) == D("3.70")
    assert parsed.rows[0].data["date"] == dt.date(2026, 3, 5)
    assert "ITAUSA PN" in parsed.rows[1].reason


def test_brokerage_note_with_implausible_costs_is_flagged():
    parsed = read_note(pdf([*NOTE[:-1], "Líquido para 07/03/2026 9.999,00 D"]))
    assert all("não são plausíveis" in r.reason and r.data["costs"] == 0 for r in parsed.rows)


def record(
    ticker="PETR4", day="20260105", close=3050, bdi="02", market="010", factor=1, volume=1000000
) -> str:
    price = f"{close:013d}"
    line = ("01" + day + bdi + ticker.ljust(12) + market + "PETROBRAS".ljust(12) + "PN      N2".ljust(10) + "   " + "R$  "
            + price * 7 + f"{10:05d}" + f"{100:018d}" + f"{volume * 100:018d}" + "0" * 13 + "0" + "99991231"
            + f"{factor:07d}" + "0" * 13 + "BRPETRACNPR6" + "100")  # fmt: skip
    assert len(line) == 245
    return line


def cotahist_file(path, *lines, trailer=True, compress=True):
    body = ["00COTAHIST.2026BOVESPA 20260105".ljust(245), *lines]
    if trailer:
        body.append(("99COTAHIST.2026BOVESPA 20260105" + f"{len(body) + 1:011d}").ljust(245))
    data = ("\r\n".join(body) + "\r\n").encode("latin-1")
    if compress:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("COTAHIST_A2026.TXT", data)
    else:
        path.write_bytes(data)
    return path


def test_cotahist_load_is_idempotent_and_normalizes_quote_factor(clean, tmp_path):
    path = cotahist_file(
        tmp_path / "c.zip",
        record(),
        record(day="20260106", close=3100),
        record(ticker="PETR4F", market="020"),
        record(ticker="HGLG11", bdi="12", close=15000),
        record(ticker="CENT3", close=150000, factor=1000),
    )
    assert cotahist.preview(path).prices == 4
    for _ in range(2):
        with db.transaction() as s:
            summary = cotahist.load(s, path)
    assert summary.tickers == {"PETR4", "HGLG11", "CENT3"}
    with db.transaction() as s:
        assert s.query(Price).count() == 4
        assert s.get(Price, ("CENT3", dt.date(2026, 1, 5), "b3")).close == D("1.5")
        assert s.get(Asset, "HGLG11").kind == "FII"


def test_truncated_cotahist_is_refused_without_partial_load(clean, tmp_path):
    path = cotahist_file(tmp_path / "c.txt", record(), trailer=False, compress=False)
    with pytest.raises(ImportFailure, match="incompleto"), db.transaction() as s:
        cotahist.load(s, path)
    with db.transaction() as s:
        assert s.query(Price).count() == 0
