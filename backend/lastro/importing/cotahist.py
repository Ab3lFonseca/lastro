"""Histórico de cotações da B3 (COTAHIST), importado de arquivo baixado pelo próprio usuário."""

import datetime as dt
import io
import re
import zipfile
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import IO

from sqlalchemy import text
from sqlalchemy.orm import Session

from lastro.importing.common import ImportFailure

MAX_UNCOMPRESSED = 2 * 1024**3
_TICKER = re.compile(rb"^[A-Z][A-Z0-9]{3}\d{1,2}$")
_KIND_BY_BDI = {b"12": "FII", b"14": "ETF", b"34": "BDR", b"35": "BDR", b"36": "BDR"}


@dataclass(slots=True)
class Preview:
    records: int = 0
    prices: int = 0
    first: dt.date | None = None
    last: dt.date | None = None
    tickers: set[str] = field(default_factory=set)


@contextmanager
def _open(path: Path) -> Iterator[IO[bytes]]:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1:
                raise ImportFailure("O ZIP deve conter apenas o arquivo COTAHIST.")
            if members[0].file_size > MAX_UNCOMPRESSED:
                raise ImportFailure("O arquivo descompactado excede 2 GB.")
            with z.open(members[0]) as stream:
                yield io.BufferedReader(stream, 1 << 20)  # type: ignore[type-var]
    else:
        with path.open("rb", 1 << 20) as stream:
            yield stream


def _money(field_: bytes, factor: int) -> Decimal | None:
    value = int(field_)
    return Decimal(value) / 100 / factor if value else None


def read(path: Path) -> Iterator[tuple | Preview]:
    """Gera (ticker, data, abertura, máxima, mínima, fechamento, volume, bdi, especificação, nome).

    O último item é o resumo. Arquivo sem o registro final (99) está incompleto e é recusado.
    """
    summary = Preview()
    finished = False
    try:
        with _open(path) as stream:
            header = stream.readline()
            if not header.startswith(b"00COTAHIST"):
                raise ImportFailure("Este não é um arquivo COTAHIST da B3.")
            summary.records = 1
            for line in stream:
                summary.records += 1
                kind = line[:2]
                if kind == b"99":
                    finished = True
                    declared = int(line[31:42] or 0)
                    if declared and declared != summary.records:
                        raise ImportFailure(
                            f"O arquivo declara {declared} registros e contém {summary.records}."
                        )
                    break
                # Mercado à vista, lote padrão. Fracionário (020), opções e termo ficam de fora.
                if kind != b"01" or line[24:27] != b"010":
                    continue
                ticker = line[12:24].strip()
                if not _TICKER.match(ticker):
                    continue
                factor = int(line[210:217]) or 1
                close = _money(line[108:121], factor)
                if close is None:
                    continue
                day = dt.date(int(line[2:6]), int(line[6:8]), int(line[8:10]))
                name = ticker.decode()
                summary.prices += 1
                summary.tickers.add(name)
                summary.first = min(summary.first or day, day)
                summary.last = max(summary.last or day, day)
                yield (
                    name,
                    day,
                    _money(line[56:69], factor),
                    _money(line[69:82], factor),
                    _money(line[82:95], factor),
                    close,
                    Decimal(int(line[170:188])) / 100,
                    line[10:12],
                    line[39:49].decode("latin-1").strip(),
                    line[27:39].decode("latin-1").strip(),
                )
    except ValueError as error:
        if isinstance(error, ImportFailure):
            raise
        raise ImportFailure(f"Registro {summary.records} fora do layout do COTAHIST.") from error
    except (zipfile.BadZipFile, EOFError, OSError) as error:
        raise ImportFailure("O arquivo está corrompido ou incompleto. Baixe-o de novo.") from error
    if not finished:
        raise ImportFailure("O arquivo está incompleto: falta o registro final. Baixe-o de novo.")
    yield summary


def preview(path: Path) -> Preview:
    last = deque(read(path), maxlen=1).pop()
    assert isinstance(last, Preview)
    if not last.prices:
        raise ImportFailure("O arquivo não contém cotações do mercado à vista.")
    return last


def _asset_kind(bdi: bytes, specification: str) -> str:
    if bdi in _KIND_BY_BDI:
        return _KIND_BY_BDI[bdi]
    if specification.startswith("UNT"):
        return "UNIT"
    return "BDR" if specification.startswith("DR") else "STOCK"


def load(s: Session, path: Path) -> Preview:
    """Carrega via COPY para tabela temporária e consolida numa única transação."""
    s.execute(
        text(
            "CREATE TEMP TABLE incoming_price (ticker text, date date, open numeric, high numeric, low numeric, "
            "close numeric, turnover numeric) ON COMMIT DROP"
        )
    )
    assets: dict[str, tuple[str, str]] = {}
    summary = Preview()
    cursor = s.connection().connection.cursor()
    with cursor.copy("COPY incoming_price FROM STDIN") as copy:  # type: ignore[attr-defined]
        for item in read(path):
            if isinstance(item, Preview):
                summary = item
                break
            copy.write_row(item[:7])
            assets[item[0]] = (_asset_kind(item[7], item[8]), item[9])
    # O mesmo papel pode aparecer em mais de um código BDI no dia: vale o de maior volume.
    s.execute(
        text(
            "INSERT INTO price (ticker, date, source, open, high, low, close, turnover) "
            "SELECT DISTINCT ON (ticker, date) ticker, date, 'b3', open, high, low, close, turnover "
            "FROM incoming_price ORDER BY ticker, date, turnover DESC NULLS LAST "
            "ON CONFLICT (ticker, date, source) DO UPDATE SET open = excluded.open, high = excluded.high, "
            "low = excluded.low, close = excluded.close, turnover = excluded.turnover"
        )
    )
    rows = [
        {"t": t, "k": kind, "n": name, "s": "fii" if kind == "FII" else "general"}
        for t, (kind, name) in assets.items()
    ]
    s.execute(
        text(
            "INSERT INTO asset (ticker, kind, name, sector, source) "
            "VALUES (:t, :k, :n, :s, 'B3 COTAHIST') "
            "ON CONFLICT (ticker) DO UPDATE SET kind = excluded.kind, name = excluded.name, "
            "sector = excluded.sector, source = excluded.source WHERE asset.kind = 'OTHER'"
        ),
        rows,
    )
    return summary
