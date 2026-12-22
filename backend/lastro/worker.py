"""Tarefas em segundo plano, com fila e agenda no próprio PostgreSQL (Procrastinate)."""

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager

import procrastinate
import psycopg
from procrastinate.exceptions import AlreadyEnqueued
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import distinct_on

from lastro.config import get_settings
from lastro.db import transaction
from lastro.logs import log
from lastro.models import ApiUsage, ImportBatch, Simulation, SourceRun
from lastro.services import alerts, analysis, collect, imports, sync
from lastro.services.portfolio import BENCHMARK
from lastro.sources.http import HttpClient, SourceError

ZONE = get_settings().timezone
queue = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=get_settings().psycopg_dsn))


def enqueue(task: procrastinate.tasks.Task, **kwargs: object) -> bool:
    """Coloca na fila; devolve False se a mesma tarefa já está esperando."""
    try:
        task.configure(queueing_lock=f"{task.name}:{sorted(kwargs.items())}").defer(**kwargs)  # type: ignore[arg-type]
    except AlreadyEnqueued:
        return False
    return True


def _after_update(tickers: list[str] | None = None) -> None:
    analysis.infer_price_events()
    analysis.refresh(tickers)
    with transaction() as s:
        alerts.evaluate(s)


@queue.task(name="sincronizar", lock="cvm")
def synchronize(full: bool = False) -> None:
    sync.synchronize(full=full)
    _after_update()


def _business_days_left(day: dt.date) -> int:
    end = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return sum(1 for n in range((end - day).days) if (day + dt.timedelta(days=n)).weekday() < 5)


def quote_tickers() -> list[str]:
    with transaction() as s:
        tracked = collect.tracked_tickers(s)
    # O BOVA11 é a referência de mercado nas comparações.
    return list(dict.fromkeys([*tracked, BENCHMARK])) if get_settings().brapi_token else tracked


def intraday_allowed(size: int, day: dt.date) -> bool:
    """Só consulta durante o pregão se sobrar cota para o fechamento de todos os dias úteis restantes."""
    with transaction() as s:
        used = s.scalar(
            select(ApiUsage.calls).where(ApiUsage.provider == "brapi", ApiUsage.month == f"{day:%Y-%m}")
        )
    return get_settings().brapi_monthly_limit - (used or 0) - size * _business_days_left(day) >= size


@queue.task(name="cotacoes", lock="brapi")
def quotes(closing: bool = True, tickers: list[str] | None = None) -> None:
    names = tickers or quote_tickers()
    if not names or (not closing and not intraday_allowed(len(names), collect.today())):
        return
    with HttpClient(min_interval=1) as client:
        collect.collect_quotes(client, names)
    if closing:
        _after_update(names)
    else:
        with transaction() as s:
            alerts.evaluate(s)


@queue.task(name="indicadores", lock="macro")
def macro() -> None:
    with HttpClient(min_interval=1) as client:
        for series in ("CDI", "IPCA", "USD"):
            try:
                collect.collect_macro(client, series)
            except SourceError as error:
                log.warning("indicador_indisponivel", serie=series, erro=str(error))


@queue.task(name="carregar_cotahist", lock="precos")
def load_prices(batch_id: int) -> None:
    try:
        with transaction() as s:
            imports.load_price_batch(s, batch_id)
    except Exception as error:
        with transaction() as s:
            batch = s.get(ImportBatch, batch_id)
            if batch:
                batch.status = "failed"
                batch.summary = batch.summary | {"error": str(error)[:300]}
        raise
    _after_update()


@queue.task(name="backtest")
def backtest(simulation_id: int) -> None:
    with transaction() as s:
        item = s.get(Simulation, simulation_id)
        if item is None or item.status != "queued":
            return
        params = item.params
    status, result = "done", {}
    try:
        result = analysis.run_backtest(
            dt.date.fromisoformat(params["start"]),
            dt.date.fromisoformat(params["end"]),
            params["top"],
            params["months"],
            params["cost"],
        )
    except Exception as error:
        log.exception("backtest_falhou")
        status = "failed"
        result = {
            "error": str(error) if isinstance(error, ValueError) else "Erro interno. Veja os registros."
        }
    with transaction() as s:
        item = s.get(Simulation, simulation_id)
        if item:
            item.status, item.result = status, result


# --- Agenda (horário de São Paulo) -----------------------------------------------------------------


@queue.periodic(cron="20 7 * * *", tzinfo=ZONE)
@queue.task(name="agenda_diaria", queueing_lock="agenda_diaria", pass_context=False)
def daily(timestamp: int) -> None:
    enqueue(synchronize, full=history_incomplete())


@queue.periodic(cron="50 18 * * 1-5", tzinfo=ZONE)
@queue.task(name="agenda_fechamento", queueing_lock="agenda_fechamento")
def closing(timestamp: int) -> None:
    enqueue(quotes, closing=True)


@queue.periodic(cron="35 10-17 * * 1-5", tzinfo=ZONE)
@queue.task(name="agenda_pregao", queueing_lock="agenda_pregao")
def intraday(timestamp: int) -> None:
    enqueue(quotes, closing=False)


@queue.periodic(cron="10 */2 * * *", tzinfo=ZONE)
@queue.task(name="agenda_indicadores", queueing_lock="agenda_indicadores")
def retry_macro(timestamp: int) -> None:
    """O Banco Central oscila: repete a cada duas horas até a última tentativa dar certo."""
    if _last_ok("Banco Central") < dt.datetime.now(dt.UTC) - dt.timedelta(hours=20) or _macro_failing():
        enqueue(macro)


def _macro_failing() -> bool:
    with transaction() as s:
        last = select(SourceRun.status).where(SourceRun.source == "Banco Central")
        last = last.ext(distinct_on(SourceRun.scope)).order_by(SourceRun.scope, SourceRun.started_at.desc())
        return "error" in set(s.scalars(last))


def _last_ok(prefix: str) -> dt.datetime:
    with transaction() as s:
        found = s.scalar(
            select(func.max(SourceRun.started_at)).where(
                SourceRun.source.startswith(prefix), SourceRun.status.in_(["ok", "unchanged"])
            )
        )
    return found or dt.datetime(1970, 1, 1, tzinfo=dt.UTC)


# Número qualquer, fixo: identifica a trava "existe um worker neste banco".
_SINGLE_WORKER = 7240119
_MAX_INTERRUPTIONS = 5


def recover_interrupted() -> int:
    """Devolve à fila o que estava em execução quando o computador desligou.

    Sem isso, a tarefa interrompida ficaria "em execução" e a trava dela barraria as próximas para sempre.
    Só pode ser chamada pelo worker que tem a trava única, antes de começar a trabalhar.
    """
    with transaction() as s:
        s.execute(
            text(
                "UPDATE procrastinate_jobs j SET status = 'failed' WHERE status = 'doing' AND (attempts >= :max "
                "OR EXISTS (SELECT 1 FROM procrastinate_jobs o WHERE o.status = 'todo' "
                "AND o.queueing_lock = j.queueing_lock))"
            ),
            {"max": _MAX_INTERRUPTIONS},
        )
        resumed = s.execute(
            text(
                "UPDATE procrastinate_jobs SET status = 'todo', attempts = attempts + 1, worker_id = NULL "
                "WHERE status = 'doing' RETURNING id"
            )
        ).all()
    if resumed:
        log.warning("tarefas_retomadas", quantidade=len(resumed))
    return len(resumed)


@contextmanager
def only_worker() -> Iterator[None]:
    """Garante um worker por banco. A trava cai sozinha se o processo morrer."""
    with psycopg.connect(get_settings().psycopg_dsn, autocommit=True) as c:
        row = c.execute("SELECT pg_try_advisory_lock(%s)", [_SINGLE_WORKER]).fetchone()
        if not row or not row[0]:
            raise SystemExit("Já existe um worker neste banco.")
        yield


def history_incomplete() -> bool:
    """Verdadeiro enquanto algum arquivo anual da CVM nunca tiver sido carregado com sucesso."""
    year, first = collect.today().year, get_settings().first_statement_year
    expected = {("CVM DFP", str(y)) for y in range(first, year)}
    expected |= {(f"CVM {kind}", str(y)) for kind in ("ITR", "FII") for y in range(first, year)}
    with transaction() as s:
        done = s.execute(
            select(SourceRun.source, SourceRun.scope)
            .where(SourceRun.status.in_(["ok", "unchanged"]), SourceRun.source.like("CVM %"))
            .distinct()
        ).all()
    # Em janeiro a DFP do ano recém-encerrado ainda não existe; por isso o último ano não conta.
    return bool({(k, y) for k, y in expected if y != str(year - 1)} - {tuple(r) for r in done})


def catch_up() -> None:
    """Ao ligar o computador, faz o que a agenda perdeu enquanto ele estava desligado."""
    now = dt.datetime.now(dt.UTC)
    if history_incomplete():
        enqueue(synchronize, full=True)
    elif _last_ok("CVM") < now - dt.timedelta(hours=20):
        enqueue(synchronize)
    if _last_ok("brapi") < now - dt.timedelta(hours=12):
        enqueue(quotes, closing=True)
