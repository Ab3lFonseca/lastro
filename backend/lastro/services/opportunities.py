"""Comparação de candidatos para um orçamento mensal. Sugere uma distribuição; não recomenda compra."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from lastro.domain.allocation import ZERO, Candidate, Limits, allocate
from lastro.models import Asset
from lastro.services.analysis import latest_analyses
from lastro.services.collect import today
from lastro.services.portfolio import current_prices, summary


def find(
    s: Session, *, budget: Decimal, limits: Limits, min_score: Decimal, kinds: list[str], max_price_age: int,
    include_flagged: bool, only: list[str] | None = None,
) -> dict[str, Any]:  # fmt: skip
    analyses = latest_analyses(s, only)
    assets = {a.ticker: a for a in s.scalars(select(Asset).where(Asset.ticker.in_(list(analyses))))}
    prices = current_prices(s, analyses)
    excluded = {"score": 0, "price": 0, "quality": 0, "flags": 0, "kind": 0, "same_company": 0}
    best: dict[str, tuple[Decimal, str]] = {}
    for ticker, analysis in analyses.items():
        asset, price, payload = assets.get(ticker), prices.get(ticker), analysis.payload
        if asset is None or asset.kind not in kinds:
            excluded["kind"] += 1
        elif price is None or (today() - price.date).days > max_price_age:
            excluded["price"] += 1
        elif analysis.score is None or analysis.score < min_score:
            excluded["score"] += 1
        elif payload["data_quality"]["level"] == "baixa":
            excluded["quality"] += 1
        elif not include_flagged and any(f["level"] == "alto" for f in payload["dividend_flags"]):
            excluded["flags"] += 1
        else:
            company = asset.cnpj or ticker
            if company in best:
                excluded["same_company"] += 1
            if company not in best or analysis.score > best[company][0]:
                best[company] = (analysis.score, ticker)
    chosen = [t for _, t in sorted(best.values(), reverse=True)][:60]
    held = {
        r["ticker"]: (r["sector"], r["market_value"] if r["market_value"] is not None else r["cost"])
        for r in summary(s)["positions"]
    }
    candidates = [
        Candidate(t, assets[t].sector or "general", prices[t].price, analyses[t].score or ZERO)
        for t in chosen
    ]
    plan = allocate(budget, candidates, held, limits)
    by_ticker = {t: analyses[t].payload for t in chosen}

    def indicator(ticker: str, code: str) -> float | None:
        return next((i["value"] for i in by_ticker[ticker]["indicators"] if i["code"] == code), None)

    purchases = []
    for p in plan.purchases:
        gross, dy = p.price * p.quantity, indicator(p.ticker, "dy")
        income = gross * Decimal(str(dy)) if dy is not None else None
        purchases.append(
            {
                "ticker": p.ticker,
                "name": assets[p.ticker].name,
                "sector": assets[p.ticker].sector,
                "quantity": p.quantity,
                "price": p.price,
                "price_date": prices[p.ticker].date,
                "costs": p.costs,
                "total": p.total,
                "weight_before": p.weight_before,
                "weight_after": p.weight_after,
                "score": analyses[p.ticker].score,
                # Cenários ilustrativos de sensibilidade, não previsões.
                "scenarios": {
                    "price_down_30": gross * Decimal("-0.3"),
                    "income_repeats": income,
                    "income_halves": income / 2 if income is not None else None,
                },
            }
        )
    return {
        "budget": budget,
        "purchases": purchases,
        "leftover": plan.leftover,
        "skipped": plan.skipped,
        "excluded": excluded,
        "compared": [
            {
                "ticker": t,
                "name": assets[t].name,
                "kind": assets[t].kind,
                "sector": assets[t].sector,
                "score": analyses[t].score,
                "price": prices[t].price,
                "price_date": prices[t].date,
                "dy": indicator(t, "dy"),
                "payout": indicator(t, "payout"),
                "pvp": indicator(t, "pvp"),
                "risk": by_ticker[t]["financial_risk"]["level"],
                "quality": by_ticker[t]["data_quality"]["level"],
                "confidence": by_ticker[t]["method_confidence"]["level"],
                "flags": len(by_ticker[t]["dividend_flags"]),
            }
            for t in chosen
        ],
        "notes": [
            "Distribuição calculada pelos critérios que você definiu. Não comprar também é uma opção.",
            "Os limites são medidos sobre a carteira somada a 12 aportes iguais a este.",
        ],
    }
