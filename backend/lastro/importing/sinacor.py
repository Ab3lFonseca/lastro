"""Nota de corretagem em PDF no padrão SINACOR.

A nota traz o nome do papel, não o código de negociação; por isso toda linha passa por revisão.
Os custos são obtidos pela diferença entre as operações e o valor líquido da nota, o que dispensa
interpretar cada taxa, e são rateados pelo volume.
"""

import io
import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pdfplumber

from lastro.importing.common import ImportFailure, ParsedFile, ParsedRow, parse_date, parse_number

MAX_PAGES = 60
_NUMBER = r"[\d.]+,\d{2,}"
_TRADE = re.compile(
    rf"^\S*(?:1-)?B(?:3|OVESPA)\S*(?:\s+RV LISTADO)?\s+(?P<side>[CV])\s+(?P<market>VISTA|FRACION[ÁA]RIO)\s+"
    rf"(?P<name>.+?)\s+(?P<quantity>\d[\d.]*)\s+(?P<price>{_NUMBER})\s+(?P<total>{_NUMBER})\s+(?P<dc>[DC])\s*$",
    re.IGNORECASE,
)
_OTHER_MARKET = re.compile(
    r"^\S*(?:1-)?B(?:3|OVESPA)\S*(?:\s+RV LISTADO)?\s+[CV]\s+(OP|TERMO|EXERC|LEIL)", re.IGNORECASE
)
_NET = re.compile(rf"L[íi]quido para\s+\d{{2}}/\d{{2}}/\d{{4}}\s+({_NUMBER})\s*([DC])", re.IGNORECASE)
_DATE = re.compile(r"Data\s+preg[ãa]o.{0,200}?(\d{2}/\d{2}/\d{4})", re.IGNORECASE | re.DOTALL)
_MARKS = re.compile(r"\s+(?:[#@&*]+|N1|N2|NM|MA|EJ|ED|EX|ERJ?|EB|EDJ|ES|ATZ|D)(?=\s|$)")


def read_note(content: bytes, resolve: Callable[[str], str | None] = lambda _: None) -> ParsedFile:
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise ImportFailure(f"O PDF tem mais de {MAX_PAGES} páginas.")
            pages = [p.extract_text() or "" for p in pdf.pages]
    except ImportFailure:
        raise
    except Exception as error:
        raise ImportFailure(
            "Não foi possível ler o PDF. Se ele tem senha, salve uma cópia sem senha."
        ) from error
    return parse_text(pages, resolve)


def parse_text(pages: list[str], resolve: Callable[[str], str | None]) -> ParsedFile:
    if not any(p.strip() for p in pages):
        raise ImportFailure("O PDF não contém texto (parece digitalizado). Lance a nota manualmente.")
    rows: list[ParsedRow] = []
    pending: list[ParsedRow] = []
    line_number = 0
    for page in pages:
        found = _DATE.search(page)
        date = parse_date(found.group(1)) if found else None
        for line in page.splitlines():
            line_number += 1
            text = line.strip()
            if match := _TRADE.match(text):
                pending.append(_trade_row(line_number, text, match, date, resolve))
            elif _OTHER_MARKET.match(text):
                rows.append(
                    ParsedRow(
                        line_number, "review", {"linha": text}, {}, "Mercado não tratado: lance manualmente."
                    )
                )
        if net := _NET.search(page):
            _allocate_costs(pending, net)
            rows.extend(pending)
            pending = []
    for row in pending:
        row.reason = f"Valor líquido da nota não encontrado: informe os custos. {row.reason}"
    rows.extend(pending)
    if not any(r.data for r in rows):
        raise ImportFailure("Nenhuma operação no padrão SINACOR foi reconhecida nesta nota.")
    return ParsedFile("nota-corretagem", sorted(rows, key=lambda r: r.line))


def _trade_row(
    number: int, text: str, m: re.Match[str], date: Any, resolve: Callable[[str], str | None]
) -> ParsedRow:
    name = _MARKS.sub("", " " + m["name"]).strip()
    quantity = Decimal(m["quantity"].replace(".", ""))
    price, total = parse_number(m["price"]), parse_number(m["total"])
    assert price is not None and total is not None
    ticker = resolve(name)
    data = {
        "kind": "BUY" if m["side"].upper() == "C" else "SELL",
        "ticker": ticker,
        "date": date,
        "quantity": quantity,
        "unit_price": price,
        "costs": Decimal(0),
    }
    reason = f"Confirme o código de '{name}'" + (f" (sugestão: {ticker})." if ticker else ".")
    if abs(quantity * price - total) > Decimal("0.05"):
        reason = f"Quantidade x preço não confere com o total de {m['total']}. {reason}"
    return ParsedRow(number, "review", {"linha": text}, data, reason)


def _allocate_costs(rows: list[ParsedRow], net: re.Match[str]) -> None:
    amount = parse_number(net.group(1))
    if amount is None or not rows:
        return
    signed = amount if net.group(2).upper() == "C" else -amount
    totals = [r.data["quantity"] * r.data["unit_price"] for r in rows]
    volume = sum(totals)
    operations = sum(t if r.data["kind"] == "SELL" else -t for r, t in zip(rows, totals, strict=True))
    costs = operations - signed
    if not 0 <= costs <= volume * Decimal("0.03") + 50:
        for r in rows:
            r.reason = f"Os custos calculados (R$ {costs:.2f}) não são plausíveis: informe-os. {r.reason}"
        return
    left = round(costs, 2)
    for position, (r, total) in enumerate(zip(rows, totals, strict=True)):
        # A última linha recebe o resto, para a soma bater com a nota.
        share = left if position == len(rows) - 1 else round(costs * total / volume, 2)
        r.data["costs"] = share
        left -= share
