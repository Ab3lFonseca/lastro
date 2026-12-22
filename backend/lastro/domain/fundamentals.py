"""Séries contábeis de uma companhia, vistas a partir de uma data (sem informação futura)."""

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class FilingData:
    doc: str
    ref_date: dt.date
    received_at: dt.date
    version: int
    facts: Mapping[tuple[str, str], Decimal]
    warnings: tuple[str, ...] = ()
    link: str | None = None

    def get(self, metric: str, basis: str = "cur") -> Decimal | None:
        return self.facts.get((metric, basis))


class Fundamentals:
    def __init__(self, filings: Iterable[FilingData], as_of: dt.date):
        best: dict[tuple[str, dt.date], FilingData] = {}
        for filing in filings:
            # Regra central do backtest: só existe o que a CVM já tinha recebido.
            if filing.received_at > as_of:
                continue
            key = (filing.doc, filing.ref_date)
            if key not in best or filing.version > best[key].version:
                best[key] = filing
        self.as_of = as_of
        self.annuals = sorted((f for f in best.values() if f.doc == "DFP"), key=lambda f: f.ref_date)
        everything = sorted(best.values(), key=lambda f: (f.ref_date, f.doc == "DFP"))
        self.latest = everything[-1] if everything else None

    @property
    def base_annual(self) -> FilingData | None:
        """Último exercício completo anterior ao documento mais recente."""
        if not self.latest:
            return None
        previous = [f for f in self.annuals if f.ref_date < self.latest.ref_date]
        if previous and (self.latest.ref_date - previous[-1].ref_date).days < 366:
            return previous[-1]
        return None

    def stock(self, metric: str) -> Decimal | None:
        return self.latest.get(metric) if self.latest else None

    def ttm(self, metric: str, *, missing_is_zero: bool = False) -> Decimal | None:
        """Últimos 12 meses = exercício completo + acumulado atual - mesmo acumulado do ano anterior."""
        if not self.latest:
            return None
        if self.latest.doc == "DFP":
            return self.latest.get(metric)
        base = self.base_annual
        if not base:
            return None
        parts = [base.get(metric), self.latest.get(metric), self.latest.get(metric, "prev")]
        if missing_is_zero and any(p is not None for p in parts):
            parts = [p or ZERO for p in parts]
        annual, current, before = parts
        if annual is None or current is None or before is None:
            return None
        return annual + current - before

    def net_income(self, filing: FilingData, basis: str = "cur") -> Decimal | None:
        value = filing.get("net_income_parent", basis)
        return value if value is not None else filing.get("net_income", basis)

    def net_income_ttm(self) -> Decimal | None:
        value = self.ttm("net_income_parent")
        return value if value is not None else self.ttm("net_income")

    def dividends(self, filing: FilingData) -> Decimal | None:
        """Proventos do exercício: pagos (fluxo de caixa) ou, na falta, declarados (valor adicionado)."""
        paid = filing.get("dividends_paid")
        if paid is not None:
            return paid
        declared = [filing.get("dividends_declared"), filing.get("jcp_declared")]
        return sum((d for d in declared if d), ZERO) if any(d is not None for d in declared) else None

    def dividends_ttm(self) -> tuple[Decimal | None, str]:
        paid = self.ttm("dividends_paid", missing_is_zero=True)
        if paid is not None:
            return paid, "pagos, fluxo de caixa dos últimos 12 meses"
        if self.annuals:
            return self.dividends(self.annuals[-1]), "declarados no último exercício (valor adicionado)"
        return None, ""

    def parent_equity(self, filing: FilingData | None) -> Decimal | None:
        if not filing or (equity := filing.get("equity")) is None:
            return None
        return equity - (filing.get("minority_equity") or ZERO)

    def shares(self) -> Decimal | None:
        """Ações do documento mais recente que as tenha conferidas."""
        for filing in [self.latest, *reversed(self.annuals)]:
            if filing and (value := filing.get("shares")):
                return value
        return None


def cagr(series: list[tuple[int, Decimal]], max_years: int = 5) -> tuple[Decimal, int] | None:
    """Crescimento anual composto. Indefinido quando as pontas não são positivas."""
    if len(series) < 4:
        return None
    window = series[-(max_years + 1) :]
    (first_year, first), (last_year, last) = window[0], window[-1]
    years = last_year - first_year
    if first <= 0 or last <= 0 or years < 3:
        return None
    return (last / first) ** (Decimal(1) / Decimal(years)) - 1, years
