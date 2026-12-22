"""Rotas da API. Regras de negócio ficam nos serviços; aqui só entrada, saída e códigos HTTP."""

import csv
import datetime as dt
import io
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Path, Query, Response, UploadFile
from sqlalchemy import cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import JSONPATH, distinct_on, insert

from lastro import worker
from lastro.api import schemas as x
from lastro.api.security import COOKIE, Db, Me, current_user
from lastro.config import get_settings
from lastro.db import transaction
from lastro.domain import methodology
from lastro.domain.allocation import Limits
from lastro.domain.simulator import Assumptions, simulate
from lastro.importing.common import ImportFailure
from lastro.importing.table import template
from lastro.models import (
    AlertRule,
    Analysis,
    ApiUsage,
    Asset,
    AuditLog,
    Company,
    Filing,
    FundMonth,
    ImportBatch,
    ImportItem,
    MacroPoint,
    Movement,
    Notice,
    Notification,
    Price,
    PriceEvent,
    Simulation,
    SourceRun,
    User,
    Watch,
)
from lastro.services import alerts, analysis, auth, collect, imports, opportunities, portfolio

open_routes = APIRouter(prefix="/api")
routes = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
Json = dict[str, Any]
TickerPath = Annotated[str, Path(pattern=x.TICKER_PATTERN)]
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]


# --- Acesso --------------------------------------------------------------------------------------


@open_routes.get("/health")
def health(s: Db) -> Json:
    s.execute(select(1))
    return {"status": "ok"}


@open_routes.get("/auth/status")
def auth_status(s: Db, lastro_session: Annotated[str | None, Cookie()] = None) -> Json:
    user = auth.user_of(s, lastro_session)
    configured = user is not None or bool(s.scalar(select(func.count(User.id))))
    return {
        "configured": configured,
        "authenticated": user is not None,
        "name": user.name if user else None,
        "settings": user.settings if user else None,
    }


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        path="/api",
    )


@open_routes.post("/auth/setup", status_code=201)
def auth_setup(s: Db, body: x.Setup, response: Response) -> Json:
    user = auth.setup(s, body.name, body.password)
    _set_cookie(response, auth.open_session(s, user))
    return {"name": user.name}


@open_routes.post("/auth/login")
def auth_login(body: x.Login, response: Response) -> Json:
    # Transações próprias: a falha precisa ser registrada mesmo respondendo com erro.
    with transaction() as s:
        if auth.blocked(s):
            raise auth.AuthError("Muitas tentativas. Aguarde 15 minutos.", 429)
        user = auth.verify(s, body.password)
        if user is None:
            auth.register_failure(s)
        else:
            auth.clear_failures(s)
            s.add(AuditLog(user_id=user.id, action="auth.login", detail={}))
            _set_cookie(response, auth.open_session(s, user))
    if user is None:
        raise auth.AuthError("Senha incorreta.")
    return {"name": user.name}


@open_routes.post("/auth/logout", status_code=204)
def auth_logout(s: Db, response: Response, lastro_session: Annotated[str | None, Cookie()] = None) -> None:
    auth.close_session(s, lastro_session)
    response.delete_cookie(COOKIE, path="/api")


@routes.post("/auth/password", status_code=204)
def auth_password(s: Db, me: Me, body: x.PasswordChange, response: Response) -> None:
    if auth.blocked(s):
        raise auth.AuthError("Muitas tentativas. Aguarde 15 minutos.", 429)
    if auth.verify(s, body.current) is None:
        with transaction() as other:
            auth.register_failure(other)
        raise auth.AuthError("A senha atual não confere.", 422)
    auth.change_password(s, me, body.new)
    _set_cookie(response, auth.open_session(s, me))


@routes.put("/settings")
def save_settings(s: Db, me: Me, body: x.PreferencesIn) -> Json:
    me.settings = body.model_dump(mode="json")
    s.add(AuditLog(user_id=me.id, action="settings.update", detail={}))
    return me.settings


# --- Carteira ------------------------------------------------------------------------------------


@routes.get("/portfolio")
def get_portfolio(s: Db) -> Json:
    return portfolio.summary(s)


@routes.get("/portfolio/history")
def get_history(s: Db, points: Annotated[int, Query(ge=10, le=2000)] = 400) -> Json:
    series = portfolio.history(s)
    step = max(1, len(series) // points)
    # O último dia sempre aparece, mesmo fora do passo.
    chosen = series[::-1][::step][::-1]
    dates = [p.date for p in chosen]
    return {
        "dates": dates,
        "value": [p.value for p in chosen],
        "invested": [p.invested for p in chosen],
        "income": [p.income for p in chosen],
        "twr": [p.twr for p in chosen],
        "estimated": [list(p.estimated) for p in chosen],
        "benchmarks": {
            n: portfolio.benchmark_index(s, n, dates) for n in ("CDI", "IPCA", portfolio.BENCHMARK)
        },
    }


@routes.get("/portfolio/income")
def get_income(s: Db) -> Json:
    return portfolio.income_report(s)


def _movement(m: Movement, reversed_by: int | None = None) -> Json:
    fields = ("id", "kind", "ticker", "date", "quantity", "unit_price", "factor", "amount", "costs", "tax",
              "broker", "notes", "source", "reverses_id", "created_at")  # fmt: skip
    return {f: getattr(m, f) for f in fields} | {"reversed_by": reversed_by}


@routes.get("/movements")
def list_movements(
    s: Db,
    ticker: Annotated[str | None, Query(pattern=x.TICKER_PATTERN)] = None,
    kind: Annotated[str | None, Query(max_length=16, pattern="^[A-Z_]+$")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Json:
    query = select(Movement)
    if ticker:
        query = query.where(Movement.ticker == ticker)
    if kind:
        query = query.where(Movement.kind == kind)
    total = s.scalar(select(func.count()).select_from(query.subquery()))
    rows = list(
        s.scalars(
            query.order_by(Movement.date.desc(), Movement.id.desc()).offset((page - 1) * size).limit(size)
        )
    )
    reversals = select(Movement.reverses_id, Movement.id).where(
        Movement.reverses_id.in_([m.id for m in rows])
    )
    by = dict(s.execute(reversals).all())
    return {"total": total, "items": [_movement(m, by.get(m.id)) for m in rows]}


@routes.post("/movements", status_code=201)
def create_movement(s: Db, me: Me, body: x.MovementIn) -> Json:
    created = portfolio.add_movements(s, me, [body.model_dump() | {"source": "manual"}])
    return _movement(created[0])


@routes.post("/movements/{movement_id}/reverse", status_code=201)
def reverse_movement(s: Db, me: Me, movement_id: Id, body: x.ReverseIn) -> Json:
    return _movement(portfolio.reverse_movement(s, me, movement_id, body.reason))


def _safe_cell(value: object) -> str:
    """Evita que uma planilha interprete texto livre como fórmula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


@routes.get("/movements/export")
def export_movements(s: Db, me: Me) -> Response:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    fields = ("id", "kind", "ticker", "date", "quantity", "unit_price", "factor", "amount", "costs", "tax",
              "broker", "notes", "source", "reverses_id")  # fmt: skip
    writer.writerow(fields)
    for m in s.scalars(select(Movement).order_by(Movement.id)):
        writer.writerow([_safe_cell(getattr(m, f)) for f in fields])
    s.add(AuditLog(user_id=me.id, action="movement.export", detail={}))
    headers = {"content-disposition": 'attachment; filename="lastro-movimentacoes.csv"'}
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers=headers)


# --- Importação ----------------------------------------------------------------------------------


def _batch(s: Db, b: ImportBatch) -> Json:
    return {
        "id": b.id, "filename": b.filename, "layout": b.layout, "layout_label": imports.LABELS.get(b.layout, b.layout),
        "status": b.status, "summary": b.summary, "created_at": b.created_at, "committed_at": b.committed_at,
        "counts": imports.counts(s, b.id),
    }  # fmt: skip


@routes.get("/imports")
def list_imports(s: Db) -> list[Json]:
    return [_batch(s, b) for b in s.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(50))]


@routes.get("/imports/template")
def import_template() -> Response:
    headers = {"content-disposition": 'attachment; filename="modelo-lastro.csv"'}
    return Response("\ufeff" + template(), media_type="text/csv; charset=utf-8", headers=headers)


@routes.post("/imports", status_code=201)
def upload(s: Db, me: Me, file: UploadFile) -> Json:
    batch = imports.create_batch(s, me, file.filename or "", file.file.read())
    s.add(
        AuditLog(user_id=me.id, action="import.preview", detail={"batch": batch.id, "layout": batch.layout})
    )
    s.flush()
    return _batch(s, batch)


def _own_batch(s: Db, batch_id: int) -> ImportBatch:
    batch = s.get(ImportBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "Importação não encontrada.")
    return batch


@routes.get("/imports/{batch_id}")
def get_import(s: Db, batch_id: Id) -> Json:
    batch = _own_batch(s, batch_id)
    items = s.scalars(select(ImportItem).where(ImportItem.batch_id == batch_id).order_by(ImportItem.line))
    return _batch(s, batch) | {
        "items": [
            {"id": i.id, "line": i.line, "status": i.status, "reason": i.reason, "data": i.data, "raw": i.raw}
            for i in items
        ]
    }


@routes.patch("/imports/{batch_id}/items/{item_id}", status_code=204)
def edit_import_item(s: Db, me: Me, batch_id: Id, item_id: Id, body: x.ItemEdit) -> None:
    imports.edit_item(s, me, batch_id, item_id, body.data.model_dump() if body.data else None, body.accept)


@routes.post("/imports/{batch_id}/commit")
def commit_import(me: Me, batch_id: Id, body: x.CommitIn) -> Json:
    with transaction() as s:
        batch = _own_batch(s, batch_id)
        if batch.layout == "cotahist":
            if batch.status not in {"pending", "failed"}:
                raise ImportFailure("Esta importação já foi concluída.")
            batch.status = "processing"
            s.add(AuditLog(user_id=me.id, action="import.commit", detail={"batch": batch_id}))
        else:
            result = imports.commit_batch(s, me, batch_id, ignore_review=body.ignore_review)
            s.add(AuditLog(user_id=me.id, action="import.commit", detail={"batch": batch_id} | result))
            return result
    # Só entra na fila depois do commit; antes disso o worker não veria a mudança.
    worker.enqueue(worker.load_prices, batch_id=batch_id)
    return {"queued": True}


@routes.post("/imports/{batch_id}/discard", status_code=204)
def discard_import(s: Db, me: Me, batch_id: Id) -> None:
    batch = _own_batch(s, batch_id)
    if batch.status not in {"pending", "failed"}:
        raise ImportFailure("Esta importação já foi concluída.")
    batch.status = "discarded"
    s.add(AuditLog(user_id=me.id, action="import.discard", detail={"batch": batch_id}))


# --- Ativos --------------------------------------------------------------------------------------


def _quote(p: portfolio.CurrentPrice | None) -> Json | None:
    if p is None:
        return None
    change = p.price / p.previous - 1 if p.previous else None
    return {"price": p.price, "date": p.date, "quoted_at": p.quoted_at, "source": p.source, "stale": p.stale, "change": change}  # fmt: skip


def _headline(a: Analysis | None) -> Json:
    if a is None:
        return {"score": None}
    values = {i["code"]: i["value"] for i in a.payload["indicators"]}
    return {
        "score": a.score,
        "partial_score": a.payload["partial_score"],
        "as_of": a.as_of,
        "dy": values.get("dy"),
        "pl": values.get("pl"),
        "pvp": values.get("pvp"),
        "roe": values.get("roe"),
        "risk": a.payload["financial_risk"]["level"],
        "quality": a.payload["data_quality"]["level"],
        "flags": len(a.payload["dividend_flags"]),
    }


Sort = Literal["score", "ticker", "dy"]


@routes.get("/assets")
def search_assets(
    s: Db,
    q: Annotated[str, Query(max_length=60, pattern=r"^[^\x00]*$")] = "",
    kind: Annotated[list[x.AssetKind] | None, Query(max_length=6)] = None,
    sector: Annotated[str | None, Query(max_length=16, pattern="^[a-z]+$")] = None,
    sort: Sort = "score",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Json:
    latest = (
        select(Analysis.ticker, Analysis.id, Analysis.score)
        .ext(distinct_on(Analysis.ticker))
        .order_by(Analysis.ticker, Analysis.as_of.desc())
        .subquery()
    )
    query = select(Asset, Analysis).outerjoin(latest, latest.c.ticker == Asset.ticker)
    query = query.outerjoin(Analysis, Analysis.id == latest.c.id)
    if q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
        query = query.where(or_(Asset.ticker.ilike(f"{term}%"), Asset.name.ilike(f"%{term}%")))
    else:
        query = query.where(or_(Asset.listed_until >= collect.today().year - 1, Asset.listed_until.is_(None)))
    if kind:
        query = query.where(Asset.kind.in_(kind))
    if sector:
        query = query.where(Asset.sector == sector)
    total = s.scalar(select(func.count()).select_from(query.with_only_columns(Asset.ticker).subquery()))
    dy = func.jsonb_path_query_first(
        Analysis.payload, cast('$.indicators[*] ? (@.code == "dy" && @.value != null).value', JSONPATH)
    )
    partial = func.jsonb_path_query_first(Analysis.payload, cast("$.partial_score ? (@ != null)", JSONPATH))
    order = {
        "score": latest.c.score.desc().nulls_last(),
        "ticker": Asset.ticker,
        "dy": dy.desc().nulls_last(),
    }[sort]
    rows = s.execute(
        query.order_by(order, partial.desc().nulls_last(), Asset.ticker).offset((page - 1) * size).limit(size)
    ).all()
    prices = portfolio.current_prices(s, [a.ticker for a, _ in rows])
    return {
        "total": total,
        "items": [
            {"ticker": a.ticker, "name": a.name, "kind": a.kind, "sector": a.sector, "quote": _quote(prices.get(a.ticker))}
            | _headline(n)
            for a, n in rows
        ],
    }  # fmt: skip


def _asset(s: Db, ticker: str) -> Asset:
    asset = s.get(Asset, ticker)
    if asset is None:
        raise HTTPException(404, f"{ticker} não está na base.")
    return asset


@routes.get("/assets/{ticker}")
def get_asset(s: Db, me: Me, ticker: TickerPath) -> Json:
    asset = _asset(s, ticker)
    company = s.get(Company, asset.cnpj) if asset.cnpj else None
    latest = analysis.latest_analyses(s, [ticker]).get(ticker)
    positions, _ = portfolio.holdings(s)
    position = positions.get(ticker)
    notices = select(Notice).where(Notice.cnpj == asset.cnpj).order_by(Notice.delivered_at.desc()).limit(15)
    filings = select(Filing).where(Filing.cnpj == asset.cnpj).order_by(Filing.ref_date.desc()).limit(8)
    history = select(Analysis.as_of, Analysis.score, Analysis.methodology).where(Analysis.ticker == ticker)
    return {
        "ticker": ticker,
        "name": asset.name,
        "kind": asset.kind,
        "sector": asset.sector,
        "sector_label": methodology.SECTOR_LABELS.get(asset.sector or "", "Não classificado"),
        "cvm_sector": company.sector if company else None,
        "cnpj": asset.cnpj,
        "source": asset.source,
        "unit": {"on": asset.unit_on, "pn": asset.unit_pn} if asset.kind == "UNIT" else None,
        "quote": _quote(portfolio.current_prices(s, [ticker]).get(ticker)),
        "watched": s.get(Watch, (me.id, ticker)) is not None,
        "position": {"quantity": position.quantity, "average": position.average, "income": position.income}
        if position and position.quantity
        else None,
        "analysis": latest.payload if latest else None,
        "analysis_history": [
            {"as_of": d, "score": v, "methodology": m}
            for d, v, m in s.execute(history.order_by(Analysis.as_of))
        ],
        "events": [
            {"ex_date": e.ex_date, "factor": e.factor, "source": e.source}
            for e in s.scalars(
                select(PriceEvent).where(PriceEvent.ticker == ticker).order_by(PriceEvent.ex_date)
            )
        ],
        "notices": [
            {"category": n.category, "subject": n.subject, "date": n.delivered_at, "link": n.link}
            for n in s.scalars(notices)
        ]
        if asset.kind != "FII"
        else [],
        "filings": [
            {
                "doc": f.doc,
                "ref_date": f.ref_date,
                "version": f.version,
                "received_at": f.received_at,
                "link": f.link,
            }
            for f in s.scalars(filings)
        ],
    }


@routes.get("/assets/{ticker}/prices")
def asset_prices(s: Db, ticker: TickerPath, years: Annotated[int, Query(ge=1, le=20)] = 5) -> Json:
    from lastro.domain.risk import adjust

    _asset(s, ticker)
    rows = portfolio.load_prices(s, [ticker], collect.today() - dt.timedelta(days=366 * years)).get(
        ticker, []
    )
    adjusted = adjust(rows, portfolio.events_of(s, [ticker])[ticker])
    step = max(1, len(adjusted) // 800)
    chosen = adjusted[::-1][::step][::-1]
    return {"dates": [d for d, _ in chosen], "close": [round(v, 6) for _, v in chosen]}


@routes.get("/assets/{ticker}/fundamentals")
def asset_fundamentals(s: Db, ticker: TickerPath) -> Json:
    """Séries anuais (companhias) ou mensais (FIIs) para os gráficos."""
    asset = _asset(s, ticker)
    if asset.kind == "FII":
        months = (
            select(FundMonth)
            .where(FundMonth.cnpj == asset.cnpj)
            .order_by(FundMonth.ref_date.desc())
            .limit(60)
        )
        rows = list(s.scalars(months))[::-1]
        return {
            "type": "fund",
            "rows": [
                {
                    "date": r.ref_date,
                    "yield": r.dividend_yield,
                    "nav_per_share": r.nav_per_share,
                    "holders": r.holders,
                }
                for r in rows
            ],
        }
    from lastro.domain.fundamentals import Fundamentals

    filings = analysis.load_filings(s, [asset.cnpj] if asset.cnpj else [], collect.today())
    f = Fundamentals(filings.get(asset.cnpj or "", []), collect.today())
    return {
        "type": "company",
        "rows": [
            {"year": a.ref_date.year, "revenue": a.get("revenue"), "net_income": f.net_income(a),
             "dividends": f.dividends(a), "equity": f.parent_equity(a), "operating_cash_flow": a.get("operating_cash_flow")}
            for a in f.annuals
        ],
    }  # fmt: skip


@routes.patch("/assets/{ticker}")
def edit_asset(s: Db, me: Me, ticker: TickerPath, body: x.AssetEdit) -> Json:
    asset = _asset(s, ticker)
    if asset.source != "usuário":
        raise HTTPException(409, "Este ativo vem de fonte oficial e não pode ser editado.")
    asset.kind, asset.name = body.kind, body.name
    asset.sector = "fii" if body.kind == "FII" else "general"
    s.add(AuditLog(user_id=me.id, action="asset.edit", detail={"ticker": ticker}))
    return {"ticker": ticker, "kind": asset.kind, "name": asset.name}


@routes.post("/assets/{ticker}/events", status_code=201)
def add_event(s: Db, me: Me, ticker: TickerPath, body: x.EventIn) -> Json:
    _asset(s, ticker)
    statement = insert(PriceEvent).values(ticker=ticker, source="usuário", **body.model_dump())
    changes = {"factor": body.factor, "source": "usuário"}
    s.execute(statement.on_conflict_do_update(index_elements=["ticker", "ex_date"], set_=changes))
    s.add(
        AuditLog(
            user_id=me.id, action="event.create", detail={"ticker": ticker} | body.model_dump(mode="json")
        )
    )
    return {"ticker": ticker} | body.model_dump()


@routes.delete("/assets/{ticker}/events/{ex_date}", status_code=204)
def delete_event(s: Db, me: Me, ticker: TickerPath, ex_date: dt.date) -> None:
    event = s.get(PriceEvent, (ticker, ex_date))
    if event is None:
        raise HTTPException(404, "Evento não encontrado.")
    if event.source.startswith("movimentação"):
        raise HTTPException(409, "Este evento veio de uma movimentação. Estorne a movimentação.")
    s.add(
        AuditLog(
            user_id=me.id, action="event.delete", detail={"ticker": ticker, "ex_date": ex_date.isoformat()}
        )
    )
    s.delete(event)


@routes.post("/assets/{ticker}/price", status_code=201)
def add_price(s: Db, me: Me, ticker: TickerPath, body: x.ManualPrice) -> Json:
    _asset(s, ticker)
    if body.date > collect.today():
        raise HTTPException(422, "A data não pode estar no futuro.")
    collect.upsert(
        s, Price, [{"ticker": ticker, "date": body.date, "source": "manual", "close": body.price}], ["ticker", "date", "source"]
    )  # fmt: skip
    s.add(
        AuditLog(
            user_id=me.id, action="price.manual", detail={"ticker": ticker} | body.model_dump(mode="json")
        )
    )
    return {"ticker": ticker} | body.model_dump()


@routes.post("/assets/{ticker}/refresh", status_code=202)
def refresh_asset(s: Db, ticker: TickerPath) -> Json:
    _asset(s, ticker)
    return {"queued": worker.enqueue(worker.quotes, closing=True, tickers=[ticker])}


@routes.get("/compare")
def compare(s: Db, tickers: Annotated[str, Query(max_length=60, pattern=r"^[A-Z0-9,]+$")]) -> list[Json]:
    names = list(dict.fromkeys(t for t in tickers.split(",") if t))[:6]
    found = analysis.latest_analyses(s, names)
    prices = portfolio.current_prices(s, names)
    assets = {a.ticker: a for a in s.scalars(select(Asset).where(Asset.ticker.in_(names)))}
    return [
        {"ticker": t, "name": assets[t].name, "kind": assets[t].kind, "quote": _quote(prices.get(t)),
         "analysis": found[t].payload if t in found else None}
        for t in names if t in assets
    ]  # fmt: skip


@routes.get("/watch")
def list_watch(s: Db, me: Me) -> list[Json]:
    names = list(s.scalars(select(Watch.ticker).where(Watch.user_id == me.id).order_by(Watch.ticker)))
    prices, found = portfolio.current_prices(s, names), analysis.latest_analyses(s, names)
    return [{"ticker": t, "quote": _quote(prices.get(t))} | _headline(found.get(t)) for t in names]


@routes.put("/watch/{ticker}", status_code=204)
def add_watch(s: Db, me: Me, ticker: TickerPath) -> None:
    _asset(s, ticker)
    s.execute(insert(Watch).values(user_id=me.id, ticker=ticker).on_conflict_do_nothing())


@routes.delete("/watch/{ticker}", status_code=204)
def remove_watch(s: Db, me: Me, ticker: TickerPath) -> None:
    if item := s.get(Watch, (me.id, ticker)):
        s.delete(item)


@routes.get("/analyses")
def analysis_history(s: Db, days: Annotated[int, Query(ge=30, le=1100)] = 365) -> list[Json]:
    """Notas guardadas dos ativos acompanhados e da carteira, com a mudança desde a anterior."""
    since = collect.today() - dt.timedelta(days=days)
    query = select(Analysis).where(Analysis.ticker.in_(collect.tracked_tickers(s)), Analysis.as_of >= since)
    previous: dict[str, Analysis] = {}
    rows: list[Json] = []
    for a in s.scalars(query.order_by(Analysis.ticker, Analysis.as_of)):
        before = previous.get(a.ticker)
        # Notas de metodologias diferentes não são comparáveis.
        same = before is not None and before.methodology == a.methodology
        delta = (
            a.score - before.score
            if before and same and a.score is not None and before.score is not None
            else None
        )
        rows.append(
            {
                "ticker": a.ticker,
                "as_of": a.as_of,
                "score": a.score,
                "delta": delta,
                "methodology": a.methodology,
                "risk": a.payload["financial_risk"]["level"],
                "quality": a.payload["data_quality"]["level"],
                "dimensions": {d["code"]: d["score"] for d in a.payload["dimensions"]},
            }
        )
        previous[a.ticker] = a
    return rows[::-1]


@routes.get("/methodology")
def get_methodology() -> Json:
    return {
        "version": methodology.VERSION,
        "dimensions": [{"code": c, "label": n, "weight": w} for c, (n, w) in methodology.DIMENSIONS.items()],
        "indicators": [
            {"code": c, "label": m.label, "unit": m.unit, "formula": m.formula, "explanation": m.explanation}
            for c, m in methodology.CATALOG.items()
        ],
        "sectors": [
            {
                "code": code,
                "label": label,
                "rules": [
                    {"code": c, "dimension": d, "weight": w, "curve": curve}
                    for c, (d, w, curve) in methodology.curves(code).items()
                ],
                "not_applicable": methodology.NOT_APPLICABLE.get(code, {}),
            }
            for code, label in methodology.SECTOR_LABELS.items()
        ],
    }


# --- Planejamento --------------------------------------------------------------------------------


@routes.post("/opportunities")
def get_opportunities(s: Db, body: x.OpportunityIn) -> Json:
    limits = Limits(body.max_asset, body.max_sector, body.max_assets, body.fixed_cost, body.percent_cost)
    return opportunities.find(
        s, budget=body.budget, limits=limits, min_score=body.min_score, kinds=list(body.kinds),
        max_price_age=body.max_price_age, include_flagged=body.include_flagged, only=body.only,
    )  # fmt: skip


def _simulate(body: x.SimulationIn) -> Json:
    shared = body.model_dump(exclude={"scenarios"})
    result: Json = {}
    for name, scenario in body.scenarios.items():
        projection = simulate(Assumptions(**shared, **scenario.model_dump()))
        points = [
            {k: round(getattr(p, k), 2) for k in ("invested", "value", "value_real", "income_month", "income_month_real", "income_accumulated")}
            | {"year": p.year, "income_yield": round(p.income_yield, 6)}
            for p in projection.points
        ]  # fmt: skip
        result[name] = {"points": points, "target_month": projection.target_month}
    return result


@routes.get("/simulations/defaults")
def simulation_defaults(s: Db) -> Json:
    """Ponto de partida: inflação observada e rendimento da carteira com desconto. Tudo é editável."""
    recent = select(MacroPoint.date, MacroPoint.value).where(MacroPoint.series == "IPCA")
    months = s.execute(recent.order_by(MacroPoint.date.desc()).limit(12)).all()
    inflation, basis = Decimal("0.045"), "Hipótese padrão de 4,5%: o IPCA ainda não foi carregado."
    if len(months) == 12:
        accumulated = Decimal(1)
        for _, value in months:
            accumulated *= 1 + value / 100
        inflation = round(accumulated - 1, 4)
        basis = f"IPCA de 12 meses até {months[0][0]:%m/%Y}."
    view = portfolio.summary(s)
    totals = view["totals"]
    current = None
    first = s.scalar(select(func.min(Movement.date)))
    # Com menos de um ano de carteira, os proventos de "12 meses" estão incompletos.
    if totals["market_value"] and first and (collect.today() - first).days >= 365 and totals["income_12m"]:
        current = totals["income_12m"] / totals["market_value"]
    base = (
        min(max(current * Decimal("0.8"), Decimal("0.03")), Decimal("0.08")) if current else Decimal("0.05")
    )
    base = round(base, 4)

    def scenario(real: str, factor: str, extra: str) -> Json:
        final = round(base * Decimal(factor), 4)
        prices = inflation + Decimal(extra)
        return {"price_return": round(prices + Decimal(real), 4), "income_yield": base, "long_run_yield": final, "inflation": prices}  # fmt: skip

    return {
        "initial": round(totals["market_value"] or Decimal(0), 2),
        "inflation_basis": basis,
        "yield_basis": "80% do rendimento que sua carteira pagou em 12 meses, entre 3% e 8%."
        if current
        else "Hipótese padrão de 5%: sua carteira ainda não tem 12 meses de proventos.",
        "scenarios": {
            "conservative": scenario("-0.02", "0.7", "0.01"),
            "base": scenario("0", "0.9", "0"),
            "optimistic": scenario("0.02", "1.1", "0"),
        },
    }


@routes.post("/simulations/run")
def run_simulation(body: x.SimulationIn) -> Json:
    return _simulate(body)


@routes.get("/simulations")
def list_simulations(s: Db, kind: Literal["income", "backtest"] = "income") -> list[Json]:
    rows = s.scalars(
        select(Simulation).where(Simulation.kind == kind).order_by(Simulation.id.desc()).limit(50)
    )
    return [
        {"id": r.id, "name": r.name, "params": r.params, "status": r.status, "created_at": r.created_at}
        for r in rows
    ]


@routes.post("/simulations", status_code=201)
def save_simulation(s: Db, me: Me, body: x.SaveSimulation) -> Json:
    params = body.params.model_dump(mode="json")
    item = Simulation(user_id=me.id, kind="income", name=body.name, params=params, status="done")
    s.add(item)
    s.flush()
    return {"id": item.id}


@routes.delete("/simulations/{simulation_id}", status_code=204)
def delete_simulation(s: Db, simulation_id: Id) -> None:
    item = s.get(Simulation, simulation_id)
    if item is None:
        raise HTTPException(404, "Simulação não encontrada.")
    s.delete(item)


@routes.get("/simulations/{simulation_id}")
def get_simulation(s: Db, simulation_id: Id) -> Json:
    item = s.get(Simulation, simulation_id)
    if item is None:
        raise HTTPException(404, "Simulação não encontrada.")
    return {"id": item.id, "kind": item.kind, "name": item.name, "params": item.params, "status": item.status, "result": item.result, "created_at": item.created_at}  # fmt: skip


@routes.post("/backtests", status_code=202)
def queue_backtest(me: Me, body: x.BacktestIn) -> Json:
    if body.start.year < 2018 or body.end > collect.today() or (body.end - body.start).days < 365:
        raise HTTPException(422, "Use um período de pelo menos um ano, a partir de 2018 e até hoje.")
    name = (
        f"{body.top} maiores notas, {body.start:%m/%Y} a {body.end:%m/%Y}, troca a cada {body.months} meses"
    )
    with transaction() as s:
        item = Simulation(
            user_id=me.id, kind="backtest", name=name, params=body.model_dump(mode="json"), status="queued"
        )
        s.add(item)
        s.flush()
        identifier = item.id
    worker.enqueue(worker.backtest, simulation_id=identifier)
    return {"id": identifier}


# --- Alertas -------------------------------------------------------------------------------------


@routes.get("/alerts")
def list_rules(s: Db) -> Json:
    rules = s.scalars(select(AlertRule).order_by(AlertRule.id))
    return {
        "kinds": [{"code": k, "label": v[0], "unit": v[1], "needs_ticker": v[3]} for k, v in alerts.KINDS.items()],
        "rules": [
            {"id": r.id, "kind": r.kind, "ticker": r.ticker, "threshold": r.threshold, "enabled": r.enabled} for r in rules
        ],
    }  # fmt: skip


@routes.post("/alerts", status_code=201)
def create_rule(s: Db, me: Me, body: x.RuleIn) -> Json:
    if body.kind not in alerts.KINDS:
        raise HTTPException(422, "Tipo de alerta desconhecido.")
    _, unit, _, needs_ticker = alerts.KINDS[body.kind]
    if needs_ticker and not body.ticker:
        raise HTTPException(422, "Escolha o ativo.")
    if unit and not body.threshold:
        raise HTTPException(422, "Informe o limite.")
    if body.ticker:
        _asset(s, body.ticker)
    rule = AlertRule(user_id=me.id, **body.model_dump())
    s.add(rule)
    s.flush()
    return {"id": rule.id}


def _rule(s: Db, rule_id: int) -> AlertRule:
    rule = s.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Alerta não encontrado.")
    return rule


@routes.patch("/alerts/{rule_id}", status_code=204)
def edit_rule(s: Db, rule_id: Id, body: x.RuleEdit) -> None:
    rule = _rule(s, rule_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(rule, key, value)


@routes.delete("/alerts/{rule_id}", status_code=204)
def delete_rule(s: Db, rule_id: Id) -> None:
    s.delete(_rule(s, rule_id))


@routes.get("/notifications")
def list_notifications(s: Db, unread: bool = False) -> Json:
    query = select(Notification).order_by(Notification.id.desc()).limit(100)
    if unread:
        query = query.where(Notification.read_at.is_(None))
    fields = ("id", "kind", "ticker", "title", "body", "link", "reference_date", "created_at", "read_at")
    return {
        "unread": s.scalar(select(func.count(Notification.id)).where(Notification.read_at.is_(None))),
        "items": [{f: getattr(n, f) for f in fields} for n in s.scalars(query)],
    }


@routes.post("/notifications/read", status_code=204)
def mark_read(s: Db) -> None:
    s.execute(update(Notification).where(Notification.read_at.is_(None)).values(read_at=func.now()))


# --- Fontes e auditoria --------------------------------------------------------------------------


@routes.get("/sources")
def list_sources(s: Db) -> Json:
    latest = (
        select(SourceRun)
        .ext(distinct_on(SourceRun.source, SourceRun.scope))
        .order_by(SourceRun.source, SourceRun.scope.desc(), SourceRun.started_at.desc())
    )
    good = dict(
        s.execute(
            select(SourceRun.source, func.max(SourceRun.finished_at))
            .where(SourceRun.status.in_(["ok", "unchanged", "partial"]))
            .group_by(SourceRun.source)
        ).all()
    )
    month = f"{collect.today():%Y-%m}"
    price_range = s.execute(
        select(func.min(Price.date), func.max(Price.date), func.count(func.distinct(Price.ticker))).where(Price.source == "b3")
    ).one()  # fmt: skip
    macro = select(MacroPoint.series, func.max(MacroPoint.date)).group_by(MacroPoint.series)
    return {
        "runs": [
            {"source": r.source, "scope": r.scope, "status": r.status, "finished_at": r.finished_at, "rows": r.rows,
             "message": r.message}
            for r in s.scalars(latest)
        ],
        "last_success": good,
        "brapi": {
            "configured": get_settings().brapi_token is not None,
            "calls": s.scalar(select(ApiUsage.calls).where(ApiUsage.provider == "brapi", ApiUsage.month == month)) or 0,
            "limit": get_settings().brapi_monthly_limit,
        },
        "b3_prices": {"first": price_range[0], "last": price_range[1], "tickers": price_range[2]},
        "macro": dict(s.execute(macro).all()),
        "coverage": {
            "assets": s.scalar(select(func.count(Asset.ticker))),
            "filings": s.scalar(select(func.count(Filing.id))),
            "analyses": s.scalar(select(func.count(func.distinct(Analysis.ticker)))),
        },
    }  # fmt: skip


@routes.post("/sources/sync", status_code=202)
def request_sync(target: Literal["public", "quotes", "macro"] = "public") -> Json:
    if target == "quotes":
        return {"queued": worker.enqueue(worker.quotes, closing=True)}
    if target == "macro":
        return {"queued": worker.enqueue(worker.macro)}
    return {"queued": worker.enqueue(worker.synchronize)}


@routes.get("/audit")
def list_audit(s: Db, page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> list[Json]:
    rows = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).offset((page - 1) * 50).limit(50))
    return [{"id": r.id, "at": r.at, "action": r.action, "detail": r.detail} for r in rows]
