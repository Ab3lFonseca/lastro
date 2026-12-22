"""Distribui um orçamento mensal em quantidades inteiras, respeitando limites de concentração."""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class Candidate:
    ticker: str
    sector: str
    price: Decimal
    score: Decimal


@dataclass(frozen=True, slots=True)
class Limits:
    asset: Decimal = Decimal("0.15")
    sector: Decimal = Decimal("0.35")
    max_assets: int = 5
    fixed_cost: Decimal = ZERO
    percent_cost: Decimal = ZERO


@dataclass(slots=True)
class Purchase:
    ticker: str
    quantity: int
    price: Decimal
    costs: Decimal
    total: Decimal
    weight_before: Decimal
    weight_after: Decimal


@dataclass(slots=True)
class Plan:
    purchases: list[Purchase]
    leftover: Decimal
    skipped: dict[str, str] = field(default_factory=dict)


def allocate(
    budget: Decimal, candidates: list[Candidate], held: dict[str, tuple[str, Decimal]], limits: Limits
) -> Plan:
    """Compra gradual do candidato de maior prioridade: nota menos o quanto do limite já foi usado.

    Os limites são medidos sobre a carteira somada a 12 aportes iguais. Sem isso, uma carteira
    nova nunca poderia começar: qualquer primeira compra passaria do limite.
    """
    base = sum((v for _, v in held.values()), ZERO) + budget * 12
    by_asset = {t: v for t, (_, v) in held.items()}
    by_sector: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for sector, value in held.values():
        by_sector[sector] += value
    before = dict(by_asset)
    quantity: dict[str, int] = defaultdict(int)
    remaining = budget
    skipped: dict[str, str] = {}

    def cost(c: Candidate, units: int) -> Decimal:
        fixed = ZERO if quantity[c.ticker] else limits.fixed_cost
        return c.price * units * (1 + limits.percent_cost) + fixed

    def blocked(c: Candidate) -> str | None:
        if not quantity[c.ticker] and sum(1 for q in quantity.values() if q) >= limits.max_assets:
            return f"Limite de {limits.max_assets} ativos por aporte."
        if cost(c, 1) > remaining:
            return "O preço de uma unidade, com custos, passa do valor disponível."
        if by_asset.get(c.ticker, ZERO) + c.price > limits.asset * base:
            return f"Passaria do limite de {limits.asset:.0%} por ativo."
        if by_sector[c.sector] + c.price > limits.sector * base:
            return f"Passaria do limite de {limits.sector:.0%} por setor."
        return None

    def priority(c: Candidate) -> Decimal:
        used_asset = by_asset.get(c.ticker, ZERO) / (limits.asset * base)
        used_sector = by_sector[c.sector] / (limits.sector * base)
        return c.score - 25 * used_asset - 15 * used_sector

    while base > 0:
        reasons = {c.ticker: blocked(c) for c in candidates}
        eligible = [c for c in candidates if reasons[c.ticker] is None]
        if not eligible:
            skipped = {t: r for t, r in reasons.items() if r and not quantity[t]}
            break
        chosen = max(eligible, key=lambda c: (priority(c), c.ticker))
        # Lotes de até 2% do orçamento mantêm o laço curto sem perder a distribuição.
        units = max(1, int(budget / 50 / chosen.price))
        while units > 1 and (
            cost(chosen, units) > remaining
            or by_asset.get(chosen.ticker, ZERO) + chosen.price * units > limits.asset * base
            or by_sector[chosen.sector] + chosen.price * units > limits.sector * base
        ):
            units //= 2
        remaining -= cost(chosen, units)
        quantity[chosen.ticker] += units
        by_asset[chosen.ticker] = by_asset.get(chosen.ticker, ZERO) + chosen.price * units
        by_sector[chosen.sector] += chosen.price * units
    old_total = sum(before.values(), ZERO)
    new_total = sum(by_asset.values(), ZERO)
    prices = {c.ticker: c.price for c in candidates}
    purchases = []
    for ticker, units in sorted(quantity.items(), key=lambda i: i[1] * prices.get(i[0], ZERO), reverse=True):
        if not units:
            continue
        gross = prices[ticker] * units
        costs = gross * limits.percent_cost + limits.fixed_cost
        purchases.append(
            Purchase(
                ticker, units, prices[ticker], costs, gross + costs,
                before.get(ticker, ZERO) / old_total if old_total else ZERO,
                by_asset[ticker] / new_total,
            )
        )  # fmt: skip
    return Plan(purchases, remaining, skipped)
