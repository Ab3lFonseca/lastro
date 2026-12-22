"""Estruturas e conversões comuns aos leitores de arquivo."""

import datetime as dt
import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from lastro.domain.ledger import INCOME_KINDS


class ImportFailure(ValueError):
    """Arquivo que não pode ser lido, com explicação para o usuário."""


@dataclass(slots=True)
class ParsedRow:
    line: int
    # new = pronto; review = depende do usuário; ignored = não vira movimentação.
    status: str
    raw: dict[str, Any]
    data: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None


@dataclass(slots=True)
class ParsedFile:
    layout: str
    rows: list[ParsedRow]


def fold(value: object) -> str:
    """Minúsculas, sem acento e com espaços simples, para comparar rótulos."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).lower().split())


def parse_number(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float | Decimal):
        return round(Decimal(str(value)), 8)
    text = str(value).replace("R$", "").replace("\u00a0", "").replace(" ", "").strip()
    if text in {"", "-"}:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", text):
        raise ValueError(f"Número ambíguo: {value}. Use vírgula para decimais (1000,00).")
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"Número inválido: {value}.") from error
    if not number.is_finite():
        raise ValueError(f"Número inválido: {value}.")
    return round(number, 8)


def parse_date(value: object) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value or "").strip()
    if text in {"", "-"}:
        return None
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text[:10], pattern).date()
        except ValueError:
            continue
    raise ValueError(f"Data inválida: {value}. Use dd/mm/aaaa.")


def parse_ticker(value: object) -> str:
    """Aceita 'PETR4', 'PETR4F' (fracionário) e 'PETR4 - PETROBRAS'."""
    text = str(value or "").strip().upper().split(" ")[0]
    if re.fullmatch(r"[A-Z][A-Z0-9]{3}\d{1,2}F", text):
        text = text[:-1]
    if not re.fullmatch(r"[A-Z][A-Z0-9]{3}\d{1,2}", text):
        raise ValueError(f"Código de negociação não reconhecido: {value}.")
    return text


def _plain(value: Decimal | None) -> str:
    return f"{value.normalize():f}" if value is not None else ""


def content_key(data: dict[str, Any]) -> str:
    """Conteúdo econômico da linha. Não usa corretora nem layout, que variam para o mesmo fato."""
    kind = data.get("kind") or ""
    amount = data.get("amount")
    if kind in INCOME_KINDS and amount is not None:
        # Líquido: a B3 informa o valor já descontado e o lançamento manual pode trazer bruto e imposto.
        net = amount - (data.get("tax") or 0) - (data.get("costs") or 0)
        detail = [_plain(data.get("quantity")), _plain(round(net, 2))]
    else:
        detail = [_plain(data.get(k)) for k in ("quantity", "unit_price", "factor", "amount")]
    base = [kind, data.get("ticker") or "", str(data.get("date") or data.get("pay_date") or ""), *detail]
    return hashlib.sha256("|".join(base).encode()).hexdigest()


def fingerprints(rows: list[ParsedRow]) -> list[str]:
    """Hash + ordem de ocorrência: duas compras idênticas no mesmo dia são fatos distintos."""
    seen: Counter[str] = Counter()
    result = []
    for row in rows:
        if row.status == "ignored" or not row.data:
            result.append("")
            continue
        key = content_key(row.data)
        result.append(f"{key}:{seen[key]}")
        seen[key] += 1
    return result
