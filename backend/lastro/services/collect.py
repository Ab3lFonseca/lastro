"""Coleta e gravação de dados públicos. Uma falha nunca apaga o que já estava armazenado."""

import datetime as dt
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from itertools import batched
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from lastro.config import get_settings
from lastro.db import transaction
from lastro.domain.methodology import sector_group
from lastro.logs import log
from lastro.models import (
    ApiUsage,
    Asset,
    Base,
    Company,
    Fact,
    Filing,
    FundMonth,
    MacroPoint,
    Notice,
    Price,
    Quote,
    SourceRun,
    Watch,
)
from lastro.sources import brapi, cvm, macro
from lastro.sources.http import HttpClient, SourceError

MARKET_CLOSE = dt.time(18, 30)


def now_local() -> dt.datetime:
    return dt.datetime.now(ZoneInfo(get_settings().timezone))


def today() -> dt.date:
    return now_local().date()


class Run:
    """Registro de uma execução, usado para saúde das fontes e para detectar arquivo truncado."""

    def __init__(self, source: str, scope: str):
        self.source, self.scope = source, scope
        self.status = "ok"
        self.rows = 0
        self.etag: str | None = None
        self.message: str | None = None

    def check_size(self, rows: int) -> None:
        with transaction() as s:
            previous = s.scalar(
                select(SourceRun.rows)
                .where(
                    SourceRun.source == self.source, SourceRun.scope == self.scope, SourceRun.status == "ok"
                )
                .order_by(SourceRun.started_at.desc())
                .limit(1)
            )
        if rows == 0:
            raise SourceError("A fonte não devolveu registros. Dados anteriores mantidos.")
        if previous and rows < previous * 0.7:
            raise SourceError(
                f"A fonte devolveu {rows} registros e antes tinha {previous}. Dados anteriores mantidos."
            )
        self.rows = rows


@contextmanager
def track(source: str, scope: str = "") -> Iterator[Run]:
    run = Run(source, scope)
    started = dt.datetime.now(dt.UTC)
    try:
        yield run
    except Exception as error:
        run.status = "error"
        run.message = (
            str(error) if isinstance(error, SourceError) else f"Erro interno: {type(error).__name__}"
        )
        log.error("coleta_falhou", fonte=source, escopo=scope, erro=str(error))
        raise
    finally:
        with transaction() as s:
            s.add(
                SourceRun(
                    source=source,
                    scope=scope,
                    status=run.status,
                    started_at=started,
                    finished_at=dt.datetime.now(dt.UTC),
                    rows=run.rows,
                    message=run.message,
                    etag=run.etag,
                )
            )


def last_etag(source: str, scope: str) -> str | None:
    with transaction() as s:
        return s.scalar(
            select(SourceRun.etag)
            .where(
                SourceRun.source == source,
                SourceRun.scope == scope,
                SourceRun.status == "ok",
                SourceRun.etag.is_not(None),
            )
            .order_by(SourceRun.started_at.desc())
            .limit(1)
        )


def upsert(
    s: Session, model: type[Base], rows: Iterable[dict[str, Any]], keys: list[str], *, replace: bool = True
) -> None:
    for chunk in batched(rows, 1000):
        statement = insert(model).values(list(chunk))
        if replace:
            changes = {c: statement.excluded[c] for c in chunk[0] if c not in keys}
            statement = statement.on_conflict_do_update(index_elements=keys, set_=changes)
        else:
            statement = statement.on_conflict_do_nothing()
        s.execute(statement)


# --- CVM -----------------------------------------------------------------------------------------


@contextmanager
def cvm_file(
    client: HttpClient, doc: str, year: int | None, force: bool
) -> Iterator[tuple[Run, Path | None]]:
    """Baixa um arquivo só se mudou. Entrega None quando a versão armazenada continua atual."""
    scope = str(year or "")
    folder = get_settings().data_dir / "cvm"
    with track(f"CVM {doc}", scope) as run:
        address = cvm.url(doc, year)
        path = folder / address.rsplit("/", 1)[1]
        etag = client.download(address, path, None if force else last_etag(f"CVM {doc}", scope))
        if etag is None:
            run.status = "unchanged"
            yield run, None
            return
        try:
            yield run, path
            # O ETag só é guardado após a gravação: uma falha no meio força novo download.
            run.etag = etag
        finally:
            path.unlink(missing_ok=True)


def collect_companies(client: HttpClient, force: bool = False) -> None:
    with cvm_file(client, "CAD", None, force) as (run, path):
        if path is None:
            return
        rows = cvm.read_companies(path)
        run.check_size(len(rows))
        now = dt.datetime.now(dt.UTC)
        with transaction() as s:
            upsert(
                s,
                Company,
                (
                    {"cnpj": r.cnpj, "cvm_code": r.cvm_code, "name": r.name, "trade_name": r.trade_name,
                     "sector": r.sector, "status": r.status, "updated_at": now}
                    for r in rows
                ),
                ["cnpj"],
            )  # fmt: skip
            _refresh_sectors(s)


def _refresh_sectors(s: Session) -> None:
    pairs = s.execute(
        select(Asset.ticker, Company.sector)
        .join(Company, Company.cnpj == Asset.cnpj)
        .where(Asset.kind != "FII")
    )
    groups: dict[str, list[str]] = {}
    for ticker, sector in pairs:
        groups.setdefault(sector_group(sector), []).append(ticker)
    for group, tickers in groups.items():
        s.execute(update(Asset).where(Asset.ticker.in_(tickers)).values(sector=group))


def _upsert_assets(s: Session, rows: list[dict[str, Any]], year: int) -> None:
    now = dt.datetime.now(dt.UTC)
    for chunk in batched(rows, 1000):
        statement = insert(Asset).values(
            [r | {"listed_from": year, "listed_until": year, "updated_at": now} for r in chunk]
        )
        new = statement.excluded
        changes = {
            c: text(
                f"CASE WHEN excluded.listed_until >= COALESCE(asset.listed_until, 0) THEN excluded.{c} ELSE asset.{c} END"
            )
            for c in chunk[0]
        }
        changes.pop("ticker")
        s.execute(
            statement.on_conflict_do_update(
                index_elements=["ticker"],
                set_=changes
                | {
                    "listed_from": func.least(Asset.listed_from, new.listed_from),
                    "listed_until": func.greatest(Asset.listed_until, new.listed_until),
                    "updated_at": now,
                },
            )
        )


def collect_securities(client: HttpClient, year: int, force: bool = False) -> None:
    with cvm_file(client, "FCA", year, force) as (run, path):
        if path is None:
            return
        rows = cvm.read_securities(path, year)
        if year < today().year or today().month > 6:
            run.check_size(len(rows))
        run.rows = len(rows)
        with transaction() as s:
            _upsert_assets(
                s,
                [
                    {"ticker": r.ticker, "kind": r.kind, "name": r.name, "cnpj": r.cnpj, "isin": None,
                     "sector": "general", "unit_on": r.unit_on, "unit_pn": r.unit_pn, "source": "CVM FCA"}
                    for r in rows
                ],
                year,
            )  # fmt: skip
            _refresh_sectors(s)


def _listed_companies(s: Session) -> set[str]:
    return set(
        s.scalars(select(Asset.cnpj).where(Asset.kind.in_(["STOCK", "UNIT"]), Asset.cnpj.is_not(None)))
    )


def collect_statements(client: HttpClient, doc: str, year: int, force: bool = False) -> None:
    with cvm_file(client, doc, year, force) as (run, path):
        if path is None:
            return
        with transaction() as s:
            cnpjs = _listed_companies(s)
            known = dict(
                s.execute(
                    select(Filing.cnpj, Fact.value)
                    .join(Fact, Fact.filing_id == Filing.id)
                    .where(Fact.metric == "shares", Fact.basis == "cur")
                    .order_by(Filing.ref_date)
                ).all()
            )
        if not cnpjs:
            raise SourceError("Carregue a lista de ativos (FCA) antes das demonstrações.")
        filed = cvm.read_statements(path, doc, year, cnpjs, known)
        run.check_size(len(filed))
        with transaction() as s:
            store_statements(s, doc, filed, replace=force)


def store_statements(s: Session, doc: str, filed: Iterable[cvm.Filed], *, replace: bool = False) -> int:
    """Grava documentos novos. Versões antigas ficam: a análise histórica depende delas."""
    existing = {
        (cnpj, ref, version): identifier
        for identifier, cnpj, ref, version in s.execute(
            select(Filing.id, Filing.cnpj, Filing.ref_date, Filing.version).where(Filing.doc == doc)
        )
    }
    facts: list[dict[str, Any]] = []
    created = 0
    for item in filed:
        st = item.statement
        identifier = existing.get((st.cnpj, st.ref_date, st.version))
        if identifier and not replace:
            continue
        if identifier:
            s.execute(delete(Fact).where(Fact.filing_id == identifier))
            s.execute(
                update(Filing).where(Filing.id == identifier).values(scope=st.scope, warnings=st.warnings)
            )
        else:
            filing = Filing(
                cnpj=st.cnpj,
                doc=doc,
                ref_date=st.ref_date,
                version=st.version,
                received_at=item.received_at,
                link=item.link,
                scope=st.scope,
                warnings=st.warnings,
            )
            s.add(filing)
            s.flush()
            identifier = filing.id
            created += 1
        facts.extend(
            {
                "filing_id": identifier,
                "metric": metric,
                "basis": basis,
                "value": value,
                "account": account[:200],
            }
            for (metric, basis), (value, account) in st.facts.items()
        )
    for chunk in batched(facts, 5000):
        s.execute(insert(Fact), list(chunk))
    return created


def collect_funds(client: HttpClient, year: int, force: bool = False) -> None:
    with cvm_file(client, "FII", year, force) as (run, path):
        if path is None:
            return
        rows = cvm.read_funds(path, year)
        run.check_size(len(rows))
        fields = ("cnpj", "ref_date", "version", "received_at", "nav", "nav_per_share", "shares",
                  "dividend_yield", "holders", "segment")  # fmt: skip
        latest: dict[str, cvm.FundRow] = {}
        for r in rows:
            if (ticker := r.ticker) and (ticker not in latest or r.ref_date >= latest[ticker].ref_date):
                latest[ticker] = r
        with transaction() as s:
            upsert(s, FundMonth, ({f: getattr(r, f) for f in fields} for r in rows), ["cnpj", "ref_date"])
            # Units de companhias também terminam em 11: o cadastro da FCA prevalece.
            taken = set(s.scalars(select(Asset.ticker).where(Asset.kind.in_(["STOCK", "UNIT", "BDR"]))))
            _upsert_assets(
                s,
                [
                    {"ticker": t, "kind": "FII", "name": r.name, "cnpj": r.cnpj, "isin": r.isin, "sector": "fii",
                     "unit_on": None, "unit_pn": None, "source": "CVM FII (código derivado do ISIN)"}
                    for t, r in latest.items()
                    if t not in taken
                ],
                year,
            )  # fmt: skip


def collect_notices(client: HttpClient, year: int, force: bool = False) -> None:
    with cvm_file(client, "IPE", year, force) as (run, path):
        if path is None:
            return
        with transaction() as s:
            cnpjs = _listed_companies(s)
        rows = {r.protocol: r for r in cvm.read_notices(path, year, cnpjs)}
        run.rows = len(rows)
        fields = ("protocol", "cnpj", "category", "kind", "subject", "ref_date", "delivered_at", "link")
        with transaction() as s:
            upsert(s, Notice, ({f: getattr(r, f) for f in fields} for r in rows.values()), ["protocol"])


# --- Macroeconomia -------------------------------------------------------------------------------


def collect_macro(client: HttpClient, series: str) -> None:
    with track("Banco Central", series) as run:
        with transaction() as s:
            last = s.scalar(select(func.max(MacroPoint.date)).where(MacroPoint.series == series))
        # Recua um pouco para captar revisões e meses publicados com atraso.
        start = (
            last - dt.timedelta(days=60) if last else dt.date(get_settings().first_statement_year - 1, 1, 1)
        )
        received: dict[dt.date, Decimal] = {}
        for points in macro.fetch_sgs(client, series, start, today()):
            received |= dict(points)
            if series != "IPCA":
                _store_macro(series, points)
        run.rows = len(received)
        if not received:
            raise SourceError(f"O Banco Central não devolveu observações de {series}.")
        if series == "IPCA":
            run.message = _check_ipca(client, received)
            _store_macro(series, sorted(received.items()))


def _store_macro(series: str, points: list[tuple[dt.date, Decimal]]) -> None:
    source = f"SGS {macro.SGS[series]}"
    with transaction() as s:
        upsert(
            s,
            MacroPoint,
            ({"series": series, "date": d, "value": v, "source": source} for d, v in points),
            ["series", "date"],
        )


def _check_ipca(client: HttpClient, points: dict[dt.date, Decimal]) -> str | None:
    """Confere com o IBGE. Indisponibilidade do IBGE não impede o uso do Banco Central."""
    try:
        month, value = macro.fetch_ibge_ipca(client)
    except SourceError as error:
        return f"Conferência com o IBGE não realizada: {error}"
    if month not in points:
        return f"O IBGE já publicou {month:%m/%Y}; o Banco Central ainda não."
    if points[month] != value:
        raise SourceError(f"IPCA de {month:%m/%Y} diverge: Banco Central {points[month]}, IBGE {value}.")
    return f"Conferido com o IBGE ({month:%m/%Y}: {value}%)."


# --- Cotações ------------------------------------------------------------------------------------


def tracked_tickers(s: Session) -> list[str]:
    """Ativos em carteira e acompanhados; são os únicos que consomem a cota da brapi."""
    from lastro.services.portfolio import holdings

    held = [t for t, p in holdings(s)[0].items() if p.quantity]
    watched = list(s.scalars(select(Watch.ticker).order_by(Watch.ticker)))
    return list(dict.fromkeys([*held, *watched]))


def reserve_calls(provider: str, limit: int) -> bool:
    """Reserva uma chamada de forma atômica antes de fazê-la. Falso quando a cota acabou."""
    month = f"{today():%Y-%m}"
    with transaction() as s:
        s.execute(insert(ApiUsage).values(provider=provider, month=month, calls=0).on_conflict_do_nothing())
        changed = s.execute(
            update(ApiUsage)
            .where(ApiUsage.provider == provider, ApiUsage.month == month, ApiUsage.calls < limit)
            .values(calls=ApiUsage.calls + 1)
            .returning(ApiUsage.calls)
        ).scalar()
    return changed is not None


def store_quote(s: Session, quote: brapi.BrapiQuote, moment: dt.datetime) -> str | None:
    """Grava cotação e fechamentos. Devolve aviso se a base de preços mudou (possível evento)."""
    upsert(
        s,
        Quote,
        [{"ticker": quote.ticker, "price": quote.price, "previous_close": quote.previous_close,
          "quoted_at": quote.quoted_at, "fetched_at": moment.astimezone(dt.UTC), "source": "brapi"}],
        ["ticker"],
    )  # fmt: skip
    closed_until = moment.date() if moment.time() >= MARKET_CLOSE else moment.date() - dt.timedelta(days=1)
    bars = [b for b in quote.bars if b.date <= closed_until]
    if not bars:
        return None
    stored = dict(
        s.execute(
            select(Price.date, Price.close).where(Price.ticker == quote.ticker, Price.source == "brapi")
        ).all()
    )
    ratios = [stored[b.date] / b.close for b in bars if b.date in stored]
    # Fechamentos gravados não são sobrescritos: a brapi reajusta o passado após desdobramentos.
    upsert(
        s,
        Price,
        [{"ticker": quote.ticker, "date": b.date, "source": "brapi", "open": b.open, "high": b.high,
          "low": b.low, "close": b.close, "turnover": b.turnover} for b in bars],
        ["ticker", "date", "source"],
        replace=False,
    )  # fmt: skip
    if (
        ratios
        and max(ratios) / min(ratios) < Decimal("1.02")
        and not Decimal("0.95") < ratios[0] < Decimal("1.05")
    ):
        return f"{ratios[0]:.4f}"
    return None


def collect_quotes(client: HttpClient, tickers: list[str] | None = None, span: str = "5d") -> dict[str, str]:
    """Atualiza cotações. Devolve os ativos que falharam, com o motivo."""
    settings = get_settings()
    token = settings.brapi_token.get_secret_value() if settings.brapi_token else None
    failures: dict[str, str] = {}
    with track("brapi") as run:
        with transaction() as s:
            names = tickers if tickers is not None else tracked_tickers(s)
        for ticker in names:
            if not token and ticker not in brapi.OPEN_TICKERS:
                failures[ticker] = "Exige token gratuito da brapi ou importação do histórico da B3."
                continue
            if not reserve_calls("brapi", settings.brapi_monthly_limit):
                failures[ticker] = f"Limite de {settings.brapi_monthly_limit} chamadas no mês atingido."
                continue
            try:
                quote = brapi.fetch_quote(client, ticker, token, span)
            except SourceError as error:
                failures[ticker] = str(error)
                continue
            with transaction() as s:
                factor = store_quote(s, quote, now_local())
            if factor:
                failures[ticker] = (
                    f"A base de preços mudou (fator {factor}). Verifique desdobramento ou grupamento."
                )
            run.rows += 1
        if failures:
            run.status = "partial" if run.rows else "error"
            run.message = "; ".join(f"{t}: {m}" for t, m in failures.items())[:2000]
    return failures
