"""Prepara o banco descartável dos testes de interface, sem rede.

Demonstrações: recortes reais da CVM. Cotações e operações: sintéticas, geradas aqui.
"""

import datetime as dt
import math
import os
import sys
from pathlib import Path

import psycopg

URL = os.environ["LASTRO_DATABASE_URL"]
server, name = URL.replace("+psycopg", "").rsplit("/", 1)
if "e2e" not in name:
    sys.exit("O banco dos testes de interface precisa ter 'e2e' no nome.")
with psycopg.connect(f"{server}/postgres", autocommit=True) as c:
    c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    c.execute(f'CREATE DATABASE "{name}"')

sys.path.insert(0, str(Path(__file__).parent))
from sqlalchemy import update  # noqa: E402
from test_importing import TRADES, cotahist_file, record, sheet  # noqa: E402
from test_sources import client, cvm_server  # noqa: E402

from lastro import db  # noqa: E402
from lastro.cli import migrate  # noqa: E402
from lastro.models import Asset  # noqa: E402
from lastro.services import analysis, collect  # noqa: E402

migrate()
with client(cvm_server()) as c:
    collect.collect_securities(c, 2026)
    for doc, year in (("DFP", 2025), ("ITR", 2026)):
        collect.collect_statements(c, doc, year)
    collect.collect_funds(c, 2026)
    collect.collect_notices(c, 2026)
# O cadastro geral da CVM, de onde vem o setor, não está nos recortes.
with db.transaction() as s:
    for ticker, sector in (
        ("PETR4", "commodity"),
        ("PETR3", "commodity"),
        ("ITUB4", "bank"),
        ("ITUB3", "bank"),
        ("SAPR4", "sanitation"),
    ):
        s.execute(update(Asset).where(Asset.ticker == ticker).values(sector=sector))
print(analysis.refresh(), "análises")

files = Path(sys.argv[1])
files.mkdir(parents=True, exist_ok=True)
today = collect.today()
days = [d for n in range(420, 0, -1) if (d := today - dt.timedelta(days=n)).weekday() < 5]
lines = []
for i, day in enumerate(days):
    for ticker, base, market in (
        ("PETR4", 3500, "02"),
        ("ITUB4", 3800, "02"),
        ("SAPR4", 600, "02"),
        ("BOVA11", 15000, "14"),
    ):
        close = round(base * (1 + i / 1500 + 0.05 * math.sin(i / 9 + base)))
        lines.append(record(ticker, f"{day:%Y%m%d}", close, bdi=market))
cotahist_file(files / "COTAHIST_TESTE.ZIP", *lines)
bought = days[20]
(files / "negociacao.xlsx").write_bytes(
    sheet(
        TRADES,
        [f"{bought:%d/%m/%Y}", "Compra", "Mercado à Vista", "-", "CORRETORA TESTE", "PETR4", 100, 34.5, 3450],
        [f"{bought:%d/%m/%Y}", "Compra", "Mercado à Vista", "-", "CORRETORA TESTE", "ITUB4F", 7, 37.9, 265.3],
        [
            f"{days[60]:%d/%m/%Y}",
            "Compra",
            "Mercado à Vista",
            "-",
            "CORRETORA TESTE",
            "SAPR4",
            200,
            6.1,
            1220,
        ],
    )
)
