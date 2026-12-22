"""Modelo relacional. Valores monetários usam NUMERIC; nunca ponto flutuante."""

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

MONEY = Numeric(24, 8)
FACT = Numeric(30, 6)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_N_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        Decimal: MONEY,
        dt.datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        dict[str, Any] | None: JSONB,
        str: Text,
    }


def _now() -> Mapped[dt.datetime]:
    return mapped_column(server_default=func.now())


# --- Usuário e segurança -------------------------------------------------------------------------


class User(Base):
    __tablename__ = "app_user"
    id: Mapped[int] = mapped_column(primary_key=True)
    # Unicidade em constante: o sistema é de um único titular.
    singleton: Mapped[bool] = mapped_column(Boolean, default=True, unique=True)
    name: Mapped[str]
    password_hash: Mapped[str]
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[dt.datetime] = _now()


class LoginSession(Base):
    __tablename__ = "login_session"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"))
    created_at: Mapped[dt.datetime] = _now()
    expires_at: Mapped[dt.datetime]


class LoginFailure(Base):
    __tablename__ = "login_failure"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(server_default=func.now(), index=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[dt.datetime] = _now()
    user_id: Mapped[int | None]
    action: Mapped[str]
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)


# --- Cadastro e dados públicos -------------------------------------------------------------------


class Company(Base):
    __tablename__ = "company"
    cnpj: Mapped[str] = mapped_column(String(18), primary_key=True)
    cvm_code: Mapped[str | None]
    name: Mapped[str]
    trade_name: Mapped[str | None]
    sector: Mapped[str | None]
    status: Mapped[str | None]
    updated_at: Mapped[dt.datetime] = _now()


class Asset(Base):
    __tablename__ = "asset"
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    name: Mapped[str]
    cnpj: Mapped[str | None] = mapped_column(String(18), index=True)
    isin: Mapped[str | None] = mapped_column(String(12))
    sector: Mapped[str | None]
    # Quantidade de ON/PN em cada unit, quando a companhia informa à CVM.
    unit_on: Mapped[int | None]
    unit_pn: Mapped[int | None]
    # Primeiro e último ano em que apareceu como listado: permite montar o universo de cada época.
    listed_from: Mapped[int | None]
    listed_until: Mapped[int | None]
    source: Mapped[str]
    updated_at: Mapped[dt.datetime] = _now()
    __table_args__ = (CheckConstraint("kind in ('STOCK','UNIT','FII','ETF','BDR','OTHER')", name="kind"),)


class Filing(Base):
    __tablename__ = "filing"
    id: Mapped[int] = mapped_column(primary_key=True)
    cnpj: Mapped[str] = mapped_column(String(18))
    doc: Mapped[str] = mapped_column(String(3))
    ref_date: Mapped[dt.date]
    version: Mapped[int]
    received_at: Mapped[dt.date]
    link: Mapped[str | None]
    scope: Mapped[str] = mapped_column(String(3))
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list)
    __table_args__ = (UniqueConstraint("cnpj", "doc", "ref_date", "version"),)


class Fact(Base):
    """Valor contábil normalizado, com a conta de origem para auditoria."""

    __tablename__ = "fact"
    filing_id: Mapped[int] = mapped_column(ForeignKey("filing.id", ondelete="CASCADE"), primary_key=True)
    metric: Mapped[str] = mapped_column(String(32), primary_key=True)
    # cur = período do documento; prev = mesmo período do ano anterior, reapresentado no documento.
    basis: Mapped[str] = mapped_column(String(4), primary_key=True)
    value: Mapped[Decimal] = mapped_column(FACT)
    account: Mapped[str]


class FundMonth(Base):
    __tablename__ = "fund_month"
    cnpj: Mapped[str] = mapped_column(String(18), primary_key=True)
    ref_date: Mapped[dt.date] = mapped_column(primary_key=True)
    version: Mapped[int]
    received_at: Mapped[dt.date | None]
    nav: Mapped[Decimal | None]
    nav_per_share: Mapped[Decimal | None]
    shares: Mapped[Decimal | None]
    dividend_yield: Mapped[Decimal | None]
    holders: Mapped[int | None]
    segment: Mapped[str | None]


class Notice(Base):
    __tablename__ = "notice"
    protocol: Mapped[str] = mapped_column(primary_key=True)
    cnpj: Mapped[str] = mapped_column(String(18), index=True)
    category: Mapped[str]
    kind: Mapped[str | None]
    subject: Mapped[str | None]
    ref_date: Mapped[dt.date | None]
    delivered_at: Mapped[dt.date] = mapped_column(index=True)
    link: Mapped[str]


class MacroPoint(Base):
    __tablename__ = "macro_point"
    series: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[dt.date] = mapped_column(primary_key=True)
    value: Mapped[Decimal]
    source: Mapped[str]


class Price(Base):
    """Preço de fechamento bruto (sem ajuste), por fonte."""

    __tablename__ = "price"
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    date: Mapped[dt.date] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(12), primary_key=True)
    open: Mapped[Decimal | None]
    high: Mapped[Decimal | None]
    low: Mapped[Decimal | None]
    close: Mapped[Decimal]
    # Volume financeiro em reais. A brapi informa quantidade; nesse caso é quantidade x fechamento.
    turnover: Mapped[Decimal | None]
    __table_args__ = (CheckConstraint("close > 0", name="close_positive"), Index("ix_price_date", "date"))


class PriceEvent(Base):
    """Evento que muda a base do preço. fator = ações depois / ações antes."""

    __tablename__ = "price_event"
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    ex_date: Mapped[dt.date] = mapped_column(primary_key=True)
    factor: Mapped[Decimal]
    source: Mapped[str]
    __table_args__ = (CheckConstraint("factor > 0", name="factor_positive"),)


class Quote(Base):
    __tablename__ = "quote"
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)
    price: Mapped[Decimal]
    previous_close: Mapped[Decimal | None]
    quoted_at: Mapped[dt.datetime]
    fetched_at: Mapped[dt.datetime]
    source: Mapped[str]


class SourceRun(Base):
    __tablename__ = "source_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    scope: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[dt.datetime] = _now()
    finished_at: Mapped[dt.datetime | None]
    rows: Mapped[int | None]
    message: Mapped[str | None]
    etag: Mapped[str | None]
    __table_args__ = (Index("ix_source_run_lookup", "source", "scope", "started_at"),)


class ApiUsage(Base):
    __tablename__ = "api_usage"
    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    calls: Mapped[int] = mapped_column(Integer, default=0)


# --- Carteira ------------------------------------------------------------------------------------


class ImportBatch(Base):
    __tablename__ = "import_batch"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    filename: Mapped[str]
    file_hash: Mapped[str] = mapped_column(String(64))
    layout: Mapped[str]
    # pending, processing, committed, discarded, failed
    status: Mapped[str] = mapped_column(String(12), default="pending")
    summary: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[dt.datetime] = _now()
    committed_at: Mapped[dt.datetime | None]


class ImportItem(Base):
    __tablename__ = "import_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batch.id", ondelete="CASCADE"), index=True)
    line: Mapped[int]
    # new, duplicate, review, ignored, committed, discarded
    status: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str | None]
    fingerprint: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict[str, Any]]
    raw: Mapped[dict[str, Any]]


class Movement(Base):
    """Livro de movimentações: só aceita inclusão (gatilho no banco). Correção = estorno."""

    __tablename__ = "movement"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    kind: Mapped[str] = mapped_column(String(16))
    ticker: Mapped[str] = mapped_column(String(12), index=True)
    date: Mapped[dt.date]
    quantity: Mapped[Decimal | None]
    unit_price: Mapped[Decimal | None]
    factor: Mapped[Decimal | None]
    # Valor em dinheiro antes de custos e impostos.
    amount: Mapped[Decimal | None]
    costs: Mapped[Decimal] = mapped_column(default=Decimal(0))
    tax: Mapped[Decimal] = mapped_column(default=Decimal(0))
    broker: Mapped[str | None]
    notes: Mapped[str | None]
    source: Mapped[str]
    fingerprint: Mapped[str | None] = mapped_column(String(80))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("movement.id"), unique=True)
    created_at: Mapped[dt.datetime] = _now()
    __table_args__ = (
        CheckConstraint(
            "kind in ('BUY','SELL','SPLIT','BONUS','AMORTIZATION','DIVIDEND','JCP','FII_INCOME',"
            "'OTHER_INCOME','REVERSAL')",
            name="kind",
        ),
        CheckConstraint("costs >= 0 and tax >= 0", name="costs_non_negative"),
        CheckConstraint("(kind = 'REVERSAL') = (reverses_id is not null)", name="reversal"),
        Index("ix_movement_user_date", "user_id", "date"),
        Index(
            "uq_movement_fingerprint",
            "user_id",
            "fingerprint",
            unique=True,
            postgresql_where=text("fingerprint is not null"),
        ),
    )


class UpcomingIncome(Base):
    """Provento anunciado e ainda não recebido. Nunca entra no resultado."""

    __tablename__ = "upcoming_income"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    ticker: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(16))
    pay_date: Mapped[dt.date | None]
    quantity: Mapped[Decimal | None]
    net_amount: Mapped[Decimal]
    source: Mapped[str]
    fingerprint: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[dt.datetime] = _now()
    __table_args__ = (UniqueConstraint("user_id", "fingerprint"),)


class Watch(Base):
    __tablename__ = "watch"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), primary_key=True)
    ticker: Mapped[str] = mapped_column(String(12), primary_key=True)


# --- Análise, simulações e alertas ---------------------------------------------------------------


class Analysis(Base):
    __tablename__ = "analysis"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(12))
    as_of: Mapped[dt.date]
    methodology: Mapped[str]
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    payload: Mapped[dict[str, Any]]
    created_at: Mapped[dt.datetime] = _now()
    __table_args__ = (UniqueConstraint("ticker", "as_of", "methodology"),)


class Simulation(Base):
    __tablename__ = "simulation"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    # income (projeção de renda) ou backtest
    kind: Mapped[str] = mapped_column(String(12))
    name: Mapped[str]
    params: Mapped[dict[str, Any]]
    # queued, done, failed
    status: Mapped[str] = mapped_column(String(12), default="done")
    result: Mapped[dict[str, Any] | None]
    created_at: Mapped[dt.datetime] = _now()


class AlertRule(Base):
    __tablename__ = "alert_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    kind: Mapped[str] = mapped_column(String(24))
    ticker: Mapped[str | None] = mapped_column(String(12))
    threshold: Mapped[Decimal | None]
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[dt.datetime] = _now()


class Notification(Base):
    __tablename__ = "notification"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"))
    kind: Mapped[str] = mapped_column(String(24))
    ticker: Mapped[str | None] = mapped_column(String(12))
    title: Mapped[str]
    body: Mapped[str]
    link: Mapped[str | None]
    # Data do fato, não da notificação: o usuário precisa distinguir as duas.
    reference_date: Mapped[dt.date]
    dedupe_key: Mapped[str]
    created_at: Mapped[dt.datetime] = _now()
    read_at: Mapped[dt.datetime | None]
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)
