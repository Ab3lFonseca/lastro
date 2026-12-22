"""Dados abertos da CVM: URLs, leitura dos arquivos e conversão para estruturas do domínio.

Somente arquivos estáticos em /dados; o robots.txt veda /api/ e pede 10 s entre requisições.
"""

import datetime as dt
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import polars as pl

from lastro.domain.facts import Statement, add_shares, extract_facts
from lastro.sources.http import SourceError

BASE = "https://dados.cvm.gov.br/dados"
STATEMENT_TABLES = ("BPA", "BPP", "DRE", "DVA")
# Antes de 2018 o formulário cadastral não trazia o código de negociação.
FIRST_LISTING_YEAR = 2018
MAX_UNCOMPRESSED = 3 * 1024**3
NOTICE_CATEGORIES = {"Fato Relevante", "Aviso aos Acionistas", "Comunicado ao Mercado", "Relatório Proventos"}
TICKER = re.compile(r"^[A-Z][A-Z0-9]{3}\d{1,2}$")
_KINDS = (("unit", "UNIT"), ("ações", "STOCK"), ("bdr", "BDR"), ("certificados de depósito", "BDR"))


def url(doc: str, year: int | None = None) -> str:
    paths = {
        "CAD": "CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv",
        "DFP": f"CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{year}.zip",
        "ITR": f"CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_{year}.zip",
        "FCA": f"CIA_ABERTA/DOC/FCA/DADOS/fca_cia_aberta_{year}.zip",
        "IPE": f"CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip",
        "FII": f"FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{year}.zip",
    }
    return f"{BASE}/{paths[doc]}"


@dataclass(slots=True)
class CompanyRow:
    cnpj: str
    cvm_code: str
    name: str
    trade_name: str | None
    sector: str | None
    status: str | None


@dataclass(slots=True)
class SecurityRow:
    ticker: str
    kind: str
    name: str
    cnpj: str
    unit_on: int | None = None
    unit_pn: int | None = None


@dataclass(slots=True)
class FundRow:
    cnpj: str
    name: str
    isin: str | None
    ref_date: dt.date
    version: int
    received_at: dt.date | None
    nav: Decimal | None
    nav_per_share: Decimal | None
    shares: Decimal | None
    dividend_yield: Decimal | None
    holders: int | None
    segment: str | None

    @property
    def ticker(self) -> str | None:
        """Código de negociação derivado do ISIN (BRHGLGCTF004 -> HGLG11)."""
        if self.isin and re.fullmatch(r"BR[A-Z0-9]{4}[A-Z0-9]{6}", self.isin):
            candidate = self.isin[2:6] + "11"
            return candidate if TICKER.match(candidate) else None
        return None


@dataclass(slots=True)
class NoticeRow:
    protocol: str
    cnpj: str
    category: str
    kind: str | None
    subject: str | None
    ref_date: dt.date | None
    delivered_at: dt.date
    link: str


def _csv(data: bytes) -> pl.DataFrame:
    # Sem aspas: a CVM não escapa aspas dentro dos campos e o ';' nunca aparece no conteúdo.
    return pl.read_csv(
        data.decode("latin-1").encode(),
        separator=";",
        quote_char=None,
        infer_schema=False,
        truncate_ragged_lines=True,
    )


class Archive:
    """ZIP da CVM com verificação de integridade antes de qualquer leitura."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self._zip = zipfile.ZipFile(path)
            damaged = self._zip.testzip()
        except (zipfile.BadZipFile, OSError) as error:
            raise SourceError(f"{path.name} está corrompido ou incompleto.") from error
        if damaged:
            raise SourceError(f"{path.name}: {damaged} está corrompido.")
        if sum(i.file_size for i in self._zip.infolist()) > MAX_UNCOMPRESSED:
            raise SourceError(f"{path.name} excede o tamanho esperado.")
        self._names = set(self._zip.namelist())

    def __enter__(self) -> "Archive":
        return self

    def __exit__(self, *_: object) -> None:
        self._zip.close()

    def table(self, name: str, required: tuple[str, ...] = ()) -> pl.DataFrame | None:
        if name not in self._names:
            if required:
                raise SourceError(f"{self.path.name} não contém {name}: o formato da CVM mudou.")
            return None
        frame = _csv(self._zip.read(name))
        if missing := [c for c in required if c not in frame.columns]:
            raise SourceError(f"{name} sem as colunas {', '.join(missing)}: o formato da CVM mudou.")
        return frame


def _date(value: str | None) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def _decimal(value: str | None) -> Decimal | None:
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


def read_companies(path: Path) -> list[CompanyRow]:
    frame = _csv(path.read_bytes())
    if missing := {"CNPJ_CIA", "DENOM_SOCIAL", "SETOR_ATIV", "SIT"} - set(frame.columns):
        raise SourceError(f"Cadastro sem as colunas {', '.join(sorted(missing))}: o formato da CVM mudou.")
    # Um CNPJ pode ter registros cancelados e um ativo; o ativo prevalece.
    frame = frame.sort(pl.col("SIT") != "ATIVO", pl.col("DT_REG"), descending=[False, True], nulls_last=True)
    return [
        CompanyRow(
            r["CNPJ_CIA"], r["CD_CVM"], r["DENOM_SOCIAL"], r["DENOM_COMERC"], r["SETOR_ATIV"], r["SIT"]
        )
        for r in frame.unique("CNPJ_CIA", keep="first", maintain_order=True).iter_rows(named=True)
        if r["CNPJ_CIA"] and r["DENOM_SOCIAL"]
    ]


def parse_unit(text: str | None) -> tuple[int, int] | None:
    """Lê composições livres: '1 ON / 2 PN', '1 KLBN3 + 4 KLBN4', '1 ação ordinária e 4 ações...'."""
    if not text or re.search(r"recibo|b[ôo]nus", text, re.IGNORECASE):
        return None
    common = preferred = 0
    pattern = (
        r"(\d+)\s*(?:aç(?:ão|ões)\s+)?(ON|PN[A-H]?S?|ordin[áa]rias?|preferencia(?:l|is)|[A-Z]{4}(\d{1,2}))\b"
    )
    for count, word, suffix in re.findall(pattern, text, re.IGNORECASE):
        if word.upper() == "ON" or word.lower().startswith("ordin") or suffix == "3":
            common += int(count)
        else:
            preferred += int(count)
    return (common, preferred) if common + preferred > 1 else None


def read_securities(path: Path, year: int) -> list[SecurityRow]:
    with Archive(path) as archive:
        frame = archive.table(
            f"fca_cia_aberta_valor_mobiliario_{year}.csv",
            (
                "CNPJ_Companhia",
                "Nome_Empresarial",
                "Valor_Mobiliario",
                "Codigo_Negociacao",
                "Mercado",
                "Versao",
            ),
        )
    assert frame is not None
    result: dict[str, SecurityRow] = {}
    frame = frame.with_columns(pl.col("Versao").cast(pl.Int32, strict=False)).sort("Versao", nulls_last=False)
    for r in frame.filter(pl.col("Mercado") == "Bolsa").iter_rows(named=True):
        ticker = (r["Codigo_Negociacao"] or "").strip().upper()
        paper = (r["Valor_Mobiliario"] or "").lower()
        kind = next((k for word, k in _KINDS if word in paper), None)
        if not kind or not TICKER.match(ticker):
            continue
        unit = parse_unit(r.get("Composicao_BDR_Unit")) if kind == "UNIT" else None
        result[ticker] = SecurityRow(ticker, kind, r["Nome_Empresarial"], r["CNPJ_Companhia"], *(unit or ()))
    return list(result.values())


@dataclass(slots=True)
class Filed:
    statement: Statement
    received_at: dt.date
    link: str | None


def read_statements(
    path: Path, doc: str, year: int, cnpjs: set[str], known_shares: dict[str, Decimal] | None = None
) -> list[Filed]:
    prefix = f"{doc.lower()}_cia_aberta"
    required = (
        "CNPJ_CIA",
        "DT_REFER",
        "VERSAO",
        "ESCALA_MOEDA",
        "ORDEM_EXERC",
        "CD_CONTA",
        "DS_CONTA",
        "VL_CONTA",
    )
    with Archive(path) as archive:
        index = archive.table(
            f"{prefix}_{year}.csv", ("CNPJ_CIA", "DT_REFER", "VERSAO", "DT_RECEB", "LINK_DOC")
        )
        assert index is not None
        tables: dict[tuple[str, str], pl.DataFrame] = {}
        for scope in ("con", "ind"):
            for name in STATEMENT_TABLES:
                table = archive.table(f"{prefix}_{name}_{scope}_{year}.csv", required)
                assert table is not None
                tables[name, scope] = table
            flows = [archive.table(f"{prefix}_DFC_{m}_{scope}_{year}.csv") for m in ("MI", "MD")]
            tables["DFC", scope] = pl.concat([f for f in flows if f is not None])
        capital = archive.table(f"{prefix}_composicao_capital_{year}.csv")
    received = {
        (r["CNPJ_CIA"], r["DT_REFER"], int(r["VERSAO"])): (_date(r["DT_RECEB"]), r["LINK_DOC"])
        for r in index.iter_rows(named=True)
    }
    shares = {}
    if capital is not None:
        shares = {
            (r["CNPJ_CIA"], r["DT_REFER"]): r
            for r in capital.filter(pl.col("CNPJ_CIA").is_in(list(cnpjs))).iter_rows(named=True)
        }
    result = []
    for statement in extract_facts(tables, cnpjs):
        reference = statement.ref_date.isoformat()
        when, link = received.get((statement.cnpj, reference, statement.version), (None, None))
        if when is None:
            # Sem data de recebimento o documento não pode entrar em análise histórica.
            continue
        row = shares.get((statement.cnpj, reference))
        amounts = [
            _decimal(row[c]) or Decimal(0) if row else Decimal(0)
            for c in ("QT_ACAO_ORDIN_CAP_INTEGR", "QT_ACAO_PREF_CAP_INTEGR", "QT_ACAO_TOTAL_TESOURO")
        ]
        common, preferred, treasury = amounts
        add_shares(statement, common, preferred, treasury, (known_shares or {}).get(statement.cnpj))
        result.append(Filed(statement, when, link))
    return result


def read_funds(path: Path, year: int) -> list[FundRow]:
    key = ["cnpj", "Data_Referencia", "Versao"]
    with Archive(path) as archive:
        general = archive.table(
            f"inf_mensal_fii_geral_{year}.csv", ("Data_Referencia", "Versao", "Codigo_ISIN")
        )
        extra = archive.table(
            f"inf_mensal_fii_complemento_{year}.csv",
            ("Data_Referencia", "Versao", "Patrimonio_Liquido", "Valor_Patrimonial_Cotas"),
        )
    assert general is not None and extra is not None
    # A coluna mudou de nome com a Resolução CVM 175 (fundo -> classe).
    renames = {
        "CNPJ_Fundo_Classe": "cnpj",
        "CNPJ_Fundo": "cnpj",
        "Nome_Fundo_Classe": "name",
        "Nome_Fundo": "name",
    }
    general, extra = (
        f.rename({k: v for k, v in renames.items() if k in f.columns}) for f in (general, extra)
    )
    joined = (
        general.join(extra, on=key, how="inner", suffix="_x")
        .with_columns(pl.col("Versao").cast(pl.Int32))
        .sort("Versao")
        .unique(["cnpj", "Data_Referencia"], keep="last", maintain_order=True)
    )
    rows = []
    for r in joined.iter_rows(named=True):
        ref_date = _date(r["Data_Referencia"])
        if not ref_date:
            continue
        holders = _decimal(r["Total_Numero_Cotistas"])
        monthly = _decimal(r["Percentual_Dividend_Yield_Mes"])
        # O campo é fração; valores absurdos são erro de preenchimento do administrador.
        if monthly is not None and not Decimal(0) <= monthly <= Decimal("0.5"):
            monthly = None
        rows.append(
            FundRow(
                cnpj=r["cnpj"],
                name=r["name"],
                isin=(r["Codigo_ISIN"] or "").strip().upper() or None,
                ref_date=ref_date,
                version=r["Versao"],
                received_at=_date(r.get("Data_Entrega")),
                nav=_decimal(r["Patrimonio_Liquido"]),
                nav_per_share=_decimal(r["Valor_Patrimonial_Cotas"]),
                shares=_decimal(r["Cotas_Emitidas"]),
                dividend_yield=monthly,
                holders=int(holders) if holders is not None else None,
                segment=r["Segmento_Atuacao"],
            )
        )
    return rows


def read_notices(path: Path, year: int, cnpjs: set[str]) -> Iterator[NoticeRow]:
    with Archive(path) as archive:
        frame = archive.table(
            f"ipe_cia_aberta_{year}.csv",
            ("CNPJ_Companhia", "Categoria", "Assunto", "Data_Entrega", "Protocolo_Entrega", "Link_Download"),
        )
    assert frame is not None
    frame = frame.filter(
        pl.col("CNPJ_Companhia").is_in(list(cnpjs)) & pl.col("Categoria").is_in(list(NOTICE_CATEGORIES))
    )
    for r in frame.iter_rows(named=True):
        delivered = _date(r["Data_Entrega"])
        link = r["Link_Download"] or ""
        if delivered and r["Protocolo_Entrega"] and link.startswith(("https://", "http://")):
            yield NoticeRow(
                r["Protocolo_Entrega"], r["CNPJ_Companhia"], r["Categoria"], r["Tipo"], r["Assunto"],
                _date(r["Data_Referencia"]), delivered, link,
            )  # fmt: skip
