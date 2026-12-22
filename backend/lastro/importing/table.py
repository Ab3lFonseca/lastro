"""CSV próprio do sistema, para quem traz dados de outra planilha."""

import csv
import io

from lastro.importing.common import (
    ImportFailure,
    ParsedFile,
    ParsedRow,
    fold,
    parse_date,
    parse_number,
    parse_ticker,
)

COLUMNS = ("tipo", "ativo", "data", "quantidade", "preco", "valor", "fator", "custos", "imposto", "corretora", "observacoes")  # fmt: skip
KINDS = {
    "compra": "BUY",
    "venda": "SELL",
    "desdobramento": "SPLIT",
    "grupamento": "SPLIT",
    "bonificacao": "BONUS",
    "amortizacao": "AMORTIZATION",
    "dividendo": "DIVIDEND",
    "jcp": "JCP",
    "rendimento": "FII_INCOME",
    "outro": "OTHER_INCOME",
}
MAX_ROWS = 50_000


def template() -> str:
    return (
        ";".join(COLUMNS)
        + "\r\ncompra;PETR4;05/01/2026;100;30,50;;;4,90;;Minha corretora;\r\n"
        + "jcp;PETR4;20/05/2026;100;;85,00;;;14,88;;valor bruto e imposto retido\r\n"
        + "desdobramento;ITSA4;10/06/2026;;;;2;;;;cada ação virou duas\r\n"
    )


def read_csv(content: bytes) -> ParsedFile:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    first = text.split("\n", 1)[0]
    reader = csv.reader(io.StringIO(text), delimiter=";" if first.count(";") >= first.count(",") else ",")
    header = [fold(c) for c in next(reader, [])]
    if not {"tipo", "ativo", "data"} <= set(header):
        raise ImportFailure(
            "O CSV precisa das colunas tipo, ativo e data. Baixe o modelo na tela de importação."
        )
    rows: list[ParsedRow] = []
    for number, cells in enumerate(reader, 2):
        if number > MAX_ROWS:
            raise ImportFailure(f"O CSV tem mais de {MAX_ROWS} linhas.")
        if not any(c.strip() for c in cells):
            continue
        raw = dict(zip(header, cells, strict=False))
        try:
            kind = KINDS.get(fold(raw["tipo"]))
            if not kind:
                raise ValueError(f"Tipo desconhecido: {raw['tipo']}. Use: {', '.join(KINDS)}.")
            data = {
                "kind": kind,
                "ticker": parse_ticker(raw["ativo"]),
                "date": parse_date(raw["data"]),
                "quantity": parse_number(raw.get("quantidade")),
                "unit_price": parse_number(raw.get("preco")),
                "amount": parse_number(raw.get("valor")),
                "factor": parse_number(raw.get("fator")),
                "costs": parse_number(raw.get("custos")) or 0,
                "tax": parse_number(raw.get("imposto")) or 0,
                "broker": raw.get("corretora") or None,
                "notes": raw.get("observacoes") or None,
            }
            rows.append(ParsedRow(number, "new", dict(raw), data))
        except ValueError as error:
            rows.append(ParsedRow(number, "review", dict(raw), {}, str(error)))
    return ParsedFile("csv", rows)
