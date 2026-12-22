"""Reconstrução da carteira a partir do livro de movimentações. Sem banco e sem rede."""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

ZERO = Decimal(0)
INCOME_KINDS = frozenset({"DIVIDEND", "JCP", "FII_INCOME", "OTHER_INCOME"})
# Eventos valem na abertura do dia; compras antes de vendas para aceitar operações no mesmo dia.
_ORDER = {"SPLIT": 0, "BONUS": 1, "BUY": 2, "SELL": 3, "AMORTIZATION": 4}


class LedgerError(ValueError):
    """Sequência de movimentações impossível (ex.: venda maior que a posição)."""


@dataclass(frozen=True, slots=True)
class Entry:
    id: int
    kind: str
    ticker: str
    date: dt.date
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    factor: Decimal | None = None
    amount: Decimal | None = None
    costs: Decimal = ZERO
    tax: Decimal = ZERO
    reverses_id: int | None = None

    @property
    def gross(self) -> Decimal:
        if self.amount is not None:
            return self.amount
        return (self.quantity or ZERO) * (self.unit_price or ZERO)


@dataclass(slots=True)
class Position:
    ticker: str
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    realized: Decimal = ZERO
    income: Decimal = ZERO
    bought: Decimal = ZERO
    first_date: dt.date | None = None
    # (data, fator) de cada mudança de quantidade sem dinheiro, para levar preços antigos à base nova.
    factors: list[tuple[dt.date, Decimal]] = field(default_factory=list)

    @property
    def average(self) -> Decimal | None:
        return self.cost / self.quantity if self.quantity else None


@dataclass(frozen=True, slots=True)
class CashFlow:
    """Dinheiro do ponto de vista do investidor: negativo = saiu do bolso."""

    date: dt.date
    amount: Decimal
    kind: str
    ticker: str


def effective(entries: Iterable[Entry]) -> list[Entry]:
    """Remove estornos e os lançamentos estornados e ordena para aplicação."""
    entries = list(entries)
    reversed_ids = {e.reverses_id for e in entries if e.reverses_id is not None}
    kept = [e for e in entries if e.kind != "REVERSAL" and e.id not in reversed_ids]
    return sorted(kept, key=lambda e: (e.date, _ORDER.get(e.kind, 5), e.id))


def apply(position: Position, e: Entry) -> CashFlow | None:
    """Aplica um lançamento à posição e devolve o fluxo de caixa correspondente, se houver."""
    where = f"{e.ticker} em {e.date:%d/%m/%Y}"
    position.first_date = position.first_date or e.date
    if e.kind == "BUY":
        total = e.gross + e.costs
        position.quantity += e.quantity or ZERO
        position.cost += total
        position.bought += total
        return CashFlow(e.date, -total, e.kind, e.ticker)
    if e.kind == "SELL":
        quantity = e.quantity or ZERO
        if quantity > position.quantity:
            raise LedgerError(
                f"Venda de {quantity.normalize():f} {where} é maior que a posição de "
                f"{position.quantity.normalize():f}. Falta uma compra anterior ou um evento corporativo."
            )
        released = position.cost * quantity / position.quantity
        proceeds = e.gross - e.costs - e.tax
        position.quantity -= quantity
        position.cost = position.cost - released if position.quantity else ZERO
        position.realized += proceeds - released
        return CashFlow(e.date, proceeds, e.kind, e.ticker)
    if e.kind == "SPLIT":
        if not position.quantity:
            raise LedgerError(f"Desdobramento ou grupamento de {where} sem posição na data.")
        new = position.quantity * e.factor if e.factor else position.quantity + (e.quantity or ZERO)
        if new <= 0:
            raise LedgerError(f"O evento de {where} deixaria a posição zerada ou negativa.")
        position.factors.append((e.date, new / position.quantity))
        position.quantity = new
        return None
    if e.kind == "BONUS":
        added = e.quantity or ZERO
        if position.quantity:
            position.factors.append((e.date, (position.quantity + added) / position.quantity))
        position.quantity += added
        # O custo atribuído pela companhia entra no custo, mas não é dinheiro investido.
        position.cost += e.gross
        return None
    if e.kind == "AMORTIZATION":
        if not position.quantity:
            raise LedgerError(f"Amortização de {where} sem posição na data.")
        net = e.gross - e.tax
        reduction = min(e.gross, position.cost)
        position.cost -= reduction
        # O que exceder o custo já é ganho.
        position.realized += net - reduction
        return CashFlow(e.date, net, e.kind, e.ticker)
    if e.kind in INCOME_KINDS:
        net = e.gross - e.costs - e.tax
        position.income += net
        return CashFlow(e.date, net, e.kind, e.ticker)
    raise LedgerError(f"Tipo de movimentação desconhecido: {e.kind}")


def replay(entries: Iterable[Entry]) -> tuple[dict[str, Position], list[CashFlow]]:
    positions: dict[str, Position] = {}
    flows: list[CashFlow] = []
    for entry in effective(entries):
        position = positions.setdefault(entry.ticker, Position(entry.ticker))
        if flow := apply(position, entry):
            flows.append(flow)
    return positions, flows
