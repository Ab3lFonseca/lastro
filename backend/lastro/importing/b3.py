"""Planilhas da Área do Investidor da B3 (Negociação, Movimentação, Proventos).

O tipo é detectado pelos cabeçalhos, não pelo nome do arquivo.
"""

import io
import zipfile
from collections.abc import Callable
from itertools import islice
from typing import Any

from openpyxl import load_workbook

from lastro.importing.common import (
    ImportFailure,
    ParsedFile,
    ParsedRow,
    fold,
    parse_date,
    parse_number,
    parse_ticker,
)

MAX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_ROWS = 50_000
INCOME = {
    "dividendo": "DIVIDEND",
    "dividendos": "DIVIDEND",
    "juros sobre capital proprio": "JCP",
    "rendimento": "FII_INCOME",
    "rendimentos": "FII_INCOME",
}


def _income_kind(event: object, ticker: str) -> str | None:
    kind = INCOME.get(fold(event))
    return "OTHER_INCOME" if kind == "FII_INCOME" and not ticker.endswith("11") else kind


def _trade(r: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    market = fold(r.get("mercado"))
    if market and "vista" not in market and "fracion" not in market:
        return "ignored", {}, f"Mercado fora do escopo: {r.get('mercado')}."
    side = {"compra": "BUY", "venda": "SELL"}.get(fold(r["tipo de movimentacao"]))
    if not side:
        raise ValueError(f"Tipo desconhecido: {r['tipo de movimentacao']}.")
    data = {
        "kind": side,
        "ticker": parse_ticker(r["codigo de negociacao"]),
        "date": parse_date(r["data do negocio"]),
        "quantity": parse_number(r["quantidade"]),
        "unit_price": parse_number(r["preco"]),
        "broker": r.get("instituicao"),
    }
    return "new", data, None


def _movement(r: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    event = fold(r["movimentacao"])
    credit = fold(r["entrada/saida"]).startswith("credito")
    product = str(r["produto"] or "")
    if event.startswith("transferencia - liquidacao") or event in {"compra", "venda", "compra / venda"}:
        return "ignored", {}, "Liquidação de negócio: importe também a planilha de Negociação."
    if "emprestimo" in event or "tesouro" in fold(product):
        return "ignored", {}, "Empréstimo de ativos e Tesouro Direto estão fora do escopo."
    if "direito" in event or "fracao em ativos" in event:
        return "ignored", {}, "Não altera a posição por si só."
    ticker = parse_ticker(product)
    quantity, price = parse_number(r["quantidade"]), parse_number(r["preco unitario"])
    amount = parse_number(r["valor da operacao"])
    data: dict[str, Any] = {"ticker": ticker, "date": parse_date(r["data"]), "broker": r.get("instituicao")}
    if kind := _income_kind(event, ticker):
        data |= {"kind": kind, "quantity": quantity, "amount": amount}
        return (
            ("new", data, None) if credit else ("review", data, "Provento debitado: confirme se é estorno.")
        )
    if event == "desdobro":
        return "new", data | {"kind": "SPLIT", "quantity": quantity}, None
    if event == "grupamento":
        return "review", data | {"kind": "SPLIT"}, "Informe o fator (ex.: 0,1 para grupamento de 10 para 1)."
    if event == "bonificacao em ativos":
        text = "Confirme o custo atribuído por ação no aviso da companhia."
        return "review", data | {"kind": "BONUS", "quantity": quantity, "unit_price": price or 0}, text
    if event == "leilao de fracao" and amount and quantity:
        return "new", data | {"kind": "SELL", "quantity": quantity, "unit_price": amount / quantity}, None
    if event in {"amortizacao", "restituicao de capital"}:
        return "new", data | {"kind": "AMORTIZATION", "amount": amount}, None
    data |= {"quantity": quantity, "unit_price": price, "amount": amount}
    return "review", data, f"Evento '{r['movimentacao']}' exige sua classificação."


def _received(r: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    ticker = parse_ticker(r["produto"])
    kind = _income_kind(r["tipo de evento"], ticker)
    data = {
        "ticker": ticker,
        "date": parse_date(r["pagamento"]),
        "quantity": parse_number(r["quantidade"]),
        # O valor já vem líquido de imposto; por isso o imposto fica zerado e não estimado.
        "amount": parse_number(r["valor liquido"]),
        "broker": r.get("instituicao"),
    }
    if kind:
        return "new", data | {"kind": kind}, None
    if fold(r["tipo de evento"]) in {"amortizacao", "restituicao de capital"}:
        return "new", data | {"kind": "AMORTIZATION"}, None
    return "review", data | {"kind": "OTHER_INCOME"}, f"Confirme o tipo: {r['tipo de evento']}."


def _upcoming(r: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    ticker = parse_ticker(r["produto"])
    data = {
        "upcoming": True,
        "kind": _income_kind(r["tipo de evento"], ticker) or "OTHER_INCOME",
        "ticker": ticker,
        "pay_date": parse_date(r["previsao de pagamento"]),
        "quantity": parse_number(r["quantidade"]),
        "amount": parse_number(r["valor liquido"]),
    }
    return "new", data, None


Handler = Callable[[dict[str, Any]], tuple[str, dict[str, Any], str | None]]
LAYOUTS: list[tuple[str, set[str], Handler]] = [
    ("b3-negociacao", {"data do negocio", "tipo de movimentacao", "codigo de negociacao", "quantidade", "preco"}, _trade),
    ("b3-movimentacao", {"entrada/saida", "data", "movimentacao", "produto", "quantidade", "preco unitario", "valor da operacao"}, _movement),
    ("b3-provisionados", {"produto", "tipo de evento", "previsao de pagamento", "quantidade", "valor liquido"}, _upcoming),
    ("b3-proventos", {"produto", "pagamento", "tipo de evento", "quantidade", "valor liquido"}, _received),
]  # fmt: skip


def _printable(value: object) -> object:
    return value if isinstance(value, int | float | str) or value is None else str(value)


def read_workbook(content: bytes) -> ParsedFile:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNCOMPRESSED:
                raise ImportFailure("A planilha descompactada excede o limite de 200 MB.")
        # read_only fica desligado: os arquivos da B3 declaram dimensões erradas e perderiam linhas.
        book = load_workbook(io.BytesIO(content), data_only=True)
    except ImportFailure:
        raise
    except Exception as error:
        raise ImportFailure("Não foi possível abrir a planilha. Ela precisa ser um .xlsx válido.") from error
    for sheet in book.worksheets:
        lines = list(islice(sheet.iter_rows(values_only=True), MAX_ROWS + 1))
        for position, cells in enumerate(lines[:15]):
            labels = [fold(c) for c in cells]
            for layout, required, handler in LAYOUTS:
                if required <= set(labels):
                    if len(lines) > MAX_ROWS:
                        raise ImportFailure(f"A planilha tem mais de {MAX_ROWS} linhas.")
                    return ParsedFile(layout, _rows(lines, position, labels, handler))
    raise ImportFailure(
        "Cabeçalho não reconhecido. São aceitas as planilhas Negociação, Movimentação, Proventos recebidos "
        "e Proventos provisionados da Área do Investidor da B3."
    )


def _rows(lines: list[tuple], header: int, labels: list[str], handler: Handler) -> list[ParsedRow]:
    rows = []
    for number, cells in enumerate(lines[header + 1 :], header + 2):
        record = {label: value for label, value in zip(labels, cells, strict=False) if label}
        filled = [v for v in record.values() if v not in (None, "")]
        # Rodapé: linhas vazias ou só com o total.
        if len(filled) < 3 or fold(cells[0]).startswith("total"):
            continue
        raw = {k: _printable(v) for k, v in record.items()}
        try:
            status, data, reason = handler(record)
            if status == "new" and (missing := _missing(data)):
                status, reason = "review", f"Falta {missing}."
            rows.append(ParsedRow(number, status, raw, data, reason))
        except ValueError as error:
            rows.append(ParsedRow(number, "review", raw, {}, str(error)))
    return rows


def _missing(data: dict[str, Any]) -> str | None:
    if not data.get("upcoming") and not data.get("date"):
        return "a data"
    if data["kind"] in {"BUY", "SELL"} and not (data.get("quantity") and data.get("unit_price")):
        return "quantidade ou preço"
    if data["kind"] == "SPLIT" and not data.get("quantity"):
        return "a quantidade creditada"
    if data["kind"] in {"DIVIDEND", "JCP", "FII_INCOME", "OTHER_INCOME", "AMORTIZATION"} and not data.get(
        "amount"
    ):
        return "o valor"
    return None
