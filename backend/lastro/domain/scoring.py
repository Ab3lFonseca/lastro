"""Indicadores, pontuação transparente e sinais de armadilha de dividendos."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from statistics import median, pstdev
from typing import Any

from lastro.domain.fundamentals import ZERO, Fundamentals, cagr
from lastro.domain.methodology import (
    CATALOG,
    DIMENSIONS,
    NOT_APPLICABLE,
    QUALITATIVE,
    SECTOR_LABELS,
    VERSION,
    Curve,
    curves,
)
from lastro.domain.risk import PriceStats

TAX_RATE = Decimal("0.34")
STATEMENT_MAX_AGE = 200
FUND_MAX_AGE = 75
PRICE_MAX_AGE = 4
MIN_COVERAGE = 0.5


@dataclass(slots=True)
class Indicator:
    code: str
    value: float | None
    status: str  # ok, missing, not_applicable
    note: str | None = None
    source: str | None = None
    ref_date: dt.date | None = None
    # Pontos fixos quando o indicador não existe por motivo ruim (ex.: P/L com prejuízo).
    fixed_points: float | None = None


@dataclass(slots=True)
class FundPoint:
    ref_date: dt.date
    nav_per_share: Decimal | None
    dividend_yield: Decimal | None
    nav: Decimal | None
    holders: int | None


@dataclass(slots=True)
class PriceInput:
    price: Decimal
    date: dt.date
    source: str


@dataclass(slots=True)
class Context:
    ticker: str
    sector: str
    as_of: dt.date
    price: PriceInput | None
    stats: PriceStats
    fundamentals: Fundamentals | None = None
    fund: Sequence[FundPoint] = ()
    # Ações ordinárias por ticker em unit; 1 para ação comum.
    shares_per_security: int | None = 1
    warnings: list[str] = field(default_factory=list)


def interpolate(curve: Curve, x: float) -> float:
    if x <= curve[0][0]:
        return curve[0][1]
    for (x0, y0), (x1, y1) in zip(curve, curve[1:], strict=False):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return curve[-1][1]


class _Builder:
    def __init__(self, sector: str):
        self.items: dict[str, Indicator] = {}
        self.blocked = NOT_APPLICABLE.get(sector, {})

    def add(
        self, code: str, value: Any, source: str | None, ref: dt.date | None, note: str | None = None
    ) -> None:
        if code in self.blocked:
            self.items[code] = Indicator(code, None, "not_applicable", self.blocked[code])
        elif value is None:
            self.items[code] = Indicator(code, None, "missing", note or "Dado não disponível nas fontes.")
        else:
            self.items[code] = Indicator(code, float(value), "ok", note, source, ref)

    def undefined(self, code: str, note: str, points: float | None = None) -> None:
        if code in self.blocked:
            self.items[code] = Indicator(code, None, "not_applicable", self.blocked[code])
        else:
            self.items[code] = Indicator(code, None, "not_applicable", note, fixed_points=points)


def _ratio(a: Decimal | None, b: Decimal | None) -> Decimal | None:
    return a / b if a is not None and b else None


def _price_indicators(b: _Builder, c: Context) -> None:
    s = c.stats
    source = "Preços de fechamento armazenados"
    b.add(
        "volatility", s.volatility, source, s.last, None if s.volatility is not None else "Exige 40 pregões."
    )
    b.add(
        "drawdown",
        s.max_drawdown,
        source,
        s.last,
        f"Desde {s.first:%d/%m/%Y}." if s.max_drawdown is not None and s.first else "Exige 120 pregões.",
    )
    b.add("beta", s.beta, source, s.last, None if s.beta is not None else "Exige histórico comum com BOVA11.")
    b.add(
        "fx_beta",
        s.fx_beta,
        source,
        s.last,
        None if s.fx_beta is not None else "Exige histórico comum com o dólar.",
    )
    b.add("turnover", s.turnover_median, source, s.last, None if s.turnover_median else "Exige 20 pregões com volume.")  # fmt: skip


def _company_indicators(b: _Builder, c: Context) -> None:
    f = c.fundamentals
    if f is None or f.latest is None:
        return
    ref = f.latest.ref_date
    source = f"CVM, {f.latest.doc} de {ref:%d/%m/%Y}, versão {f.latest.version}"
    revenue, income = f.ttm("revenue"), f.net_income_ttm()
    consolidated = f.ttm("net_income")
    ebit, depreciation = f.ttm("ebit"), f.ttm("depreciation")
    ebitda = ebit + abs(depreciation) if ebit is not None and depreciation is not None else None
    equity = f.parent_equity(f.latest)
    base = f.base_annual
    previous_equity = f.parent_equity(base) if base else None
    average_equity = (
        (equity + previous_equity) / 2 if equity is not None and previous_equity is not None else equity
    )

    b.add("net_income", income, source, ref)
    b.add("revenue", revenue, source, ref)
    b.add("ebitda", ebitda, source, ref)
    if equity is not None and equity <= 0:
        for code in ("roe", "pvp"):
            b.undefined(code, "Patrimônio líquido negativo.", 0)
    else:
        b.add("roe", _ratio(income, average_equity), source, ref)
    if revenue == 0:
        for code in ("net_margin", "ebitda_margin", "revenue_growth"):
            b.undefined(
                code, "A companhia não registra receita própria (holding ou equivalência patrimonial)."
            )
    else:
        b.add("net_margin", _ratio(consolidated, revenue), source, ref)
        b.add("ebitda_margin", _ratio(ebitda, revenue), source, ref)
        series = [(a.ref_date.year, v) for a in f.annuals if (v := a.get("revenue")) is not None]
        growth = cagr(series)
        b.add("revenue_growth", growth and growth[0], source, ref,
              f"{growth[1]} anos." if growth else "Exige 4 exercícios com receita positiva.")  # fmt: skip

    debts = [f.stock("debt_short"), f.stock("debt_long")]
    cash, investments = f.stock("cash"), f.stock("financial_investments")
    net_debt = None
    if all(d is not None for d in debts) and cash is not None:
        gross = sum((d for d in debts if d is not None), ZERO)
        net_debt = gross - cash - (investments or ZERO)
    if ebitda is not None and ebitda <= 0:
        b.undefined("net_debt_ebitda", "EBITDA negativo.", 0 if net_debt and net_debt > 0 else None)
        b.undefined("ev_ebitda", "EBITDA negativo.", 0)
    else:
        b.add("net_debt_ebitda", _ratio(net_debt, ebitda), source, ref,
              "Negativa: tem mais caixa do que dívida." if net_debt is not None and net_debt < 0 else None)  # fmt: skip
    total_equity = f.stock("equity")
    capital = total_equity + net_debt if total_equity is not None and net_debt is not None else None
    if capital is not None and capital <= 0:
        b.undefined("roic", "Capital investido negativo ou nulo.")
    else:
        b.add("roic", _ratio(ebit * (1 - TAX_RATE) if ebit is not None else None, capital), source, ref)
    b.add("current_ratio", _ratio(f.stock("current_assets"), f.stock("current_liabilities")), source, ref)
    if c.sector == "bank":
        b.add("equity_assets", _ratio(total_equity, f.stock("total_assets")), source, ref)

    operating, capex = f.ttm("operating_cash_flow"), f.ttm("capex", missing_is_zero=True)
    fcf = operating - capex if operating is not None and capex is not None else None
    b.add("fcf", fcf, source, ref, None if fcf is not None else "Linha de investimento não identificada no fluxo de caixa.")  # fmt: skip
    dividends, dividends_basis = f.dividends_ttm()
    if income is not None and income <= 0:
        b.undefined("payout", "Prejuízo no período.", 0 if dividends else None)
    else:
        b.add("payout", _ratio(dividends, income), source, ref, f"Proventos {dividends_basis}." if dividends_basis else None)  # fmt: skip
    if dividends:
        b.add("fcf_cover", _ratio(fcf, dividends), source, ref)
    else:
        b.undefined("fcf_cover", "Sem proventos nos últimos 12 meses.")

    years = f.annuals[-10:]
    incomes = [(a.ref_date.year, v) for a in years if (v := f.net_income(a)) is not None]
    enough = len(incomes) >= 4
    history = f"{len(incomes)} exercícios."
    b.add("profit_years", _share([v > 0 for _, v in incomes]) if enough else None, source, ref,
          history if enough else "Exige 4 exercícios.")  # fmt: skip
    if len(incomes) >= 4 and (incomes[0][1] <= 0 or incomes[-1][1] <= 0):
        b.undefined(
            "income_growth", "Prejuízo em uma das pontas do período.", 0 if incomes[-1][1] <= 0 else None
        )
    else:
        growth = cagr(incomes)
        b.add("income_growth", growth and growth[0], source, ref, f"{growth[1]} anos." if growth else "Exige 4 exercícios.")  # fmt: skip
    roes = [r for a in years[-5:] if (e := f.parent_equity(a)) and e > 0 and (r := _ratio(f.net_income(a), e)) is not None]  # fmt: skip
    b.add("roe_floor", min(roes) if len(roes) >= 4 else None, source, ref, None if len(roes) >= 4 else "Exige 4 exercícios.")  # fmt: skip
    paid = [(a.ref_date.year, v) for a in years if (v := f.dividends(a)) is not None]
    b.add("paying_years", _share([v > 0 for _, v in paid]) if len(paid) >= 4 else None, source, ref,
          f"{len(paid)} exercícios." if len(paid) >= 4 else "Exige 4 exercícios.")  # fmt: skip
    growth = cagr(paid)
    b.add("dividend_growth", growth and growth[0], source, ref,
          f"{growth[1]} anos." if growth else "Exige 4 exercícios com proventos nas pontas.")  # fmt: skip

    shares = f.shares()
    market_cap = None
    why = "Sem cotação armazenada."
    if c.price:
        if not shares:
            why = "Quantidade de ações não confirmada."
        elif not c.shares_per_security:
            why = "Composição da unit não informada à CVM."
        else:
            market_cap = c.price.price / c.shares_per_security * shares
    priced = f"{source}; preço de {c.price.date:%d/%m/%Y} ({c.price.source})" if c.price else source
    if income is not None and income <= 0:
        b.undefined("pl", "Prejuízo nos últimos 12 meses.", 0)
    else:
        b.add("pl", _ratio(market_cap, income), priced, ref, None if market_cap else why)
    if "pvp" not in b.items:
        b.add("pvp", _ratio(market_cap, equity), priced, ref, None if market_cap else why)
    if "ev_ebitda" not in b.items:
        ev = market_cap + net_debt + (f.stock("minority_equity") or ZERO) if market_cap and net_debt is not None else None  # fmt: skip
        b.add("ev_ebitda", _ratio(ev, ebitda), priced, ref, None if market_cap else why)
    b.add("dy", _ratio(dividends, market_cap), priced, ref, None if market_cap else why)


def _share(flags: list[bool]) -> Decimal:
    return Decimal(sum(flags)) / len(flags)


def _fund_indicators(b: _Builder, c: Context) -> None:
    points = [p for p in c.fund if p.ref_date <= c.as_of]
    if not points:
        return
    last = points[-1]
    ref, source = last.ref_date, f"CVM, informe mensal de {last.ref_date:%m/%Y}"
    b.add("nav", last.nav, source, ref)
    b.add("holders", last.holders, source, ref)
    yields = [p.dividend_yield for p in points[-24:] if p.dividend_yield is not None]
    b.add("dy", sum(yields[-12:], ZERO) if len(yields) >= 12 else None, source, ref,
          "Soma dos yields mensais informados pelo administrador." if len(yields) >= 12 else "Exige 12 informes.")  # fmt: skip
    if len(yields) >= 12:
        numbers = [float(y) for y in yields]
        mean = sum(numbers) / len(numbers)
        b.add("paying_months", _share([y > 0 for y in yields]), source, ref, f"{len(yields)} meses.")
        b.add("yield_stability", pstdev(numbers) / mean if mean > 0 else None, source, ref)
    window = [p for p in points[-37:] if p.nav_per_share and p.nav_per_share > 0]
    if len(window) >= 13:
        first, end = window[0], window[-1]
        years = Decimal((end.ref_date - first.ref_date).days) / Decimal("365.25")
        assert first.nav_per_share and end.nav_per_share
        b.add("nav_growth", (end.nav_per_share / first.nav_per_share) ** (1 / years) - 1, source, ref, f"{years:.1f} anos.")  # fmt: skip
    if last.nav_per_share and last.nav_per_share > 0:
        price = c.price.price if c.price else None
        b.add(
            "pvp",
            _ratio(price, last.nav_per_share),
            source,
            ref,
            None if price else "Sem cotação armazenada.",
        )


def dividend_flags(c: Context, items: dict[str, Indicator]) -> list[dict[str, str]]:
    """Sinais objetivos de provento possivelmente insustentável."""
    flags: list[dict[str, str]] = []

    def value(code: str) -> float | None:
        return items[code].value if code in items else None

    def flag(code: str, level: str, text: str) -> None:
        flags.append({"code": code, "level": level, "text": text})

    dy, change = value("dy"), c.stats.change_12m
    if dy and dy > 0.08 and change is not None and change < -0.30:
        flag("price_drop", "alto", f"O preço caiu {-change:.0%} em 12 meses: o yield de {dy:.1%} vem em parte da queda, não de proventos maiores.")  # fmt: skip
    if c.sector == "fii":
        growth = value("nav_growth")
        if dy and dy > 0.12 and growth is not None and growth < -0.05:
            flag("nav_erosion", "alto", "Yield alto com valor patrimonial em queda: parte do rendimento pode estar consumindo patrimônio.")  # fmt: skip
        return flags
    payout, cover, income = value("payout"), value("fcf_cover"), value("net_income")
    if payout is not None and payout > 1:
        flag("payout", "alto", f"A companhia distribuiu {payout:.0%} do lucro dos últimos 12 meses.")
    elif items.get("payout") and items["payout"].fixed_points == 0:
        flag("payout_loss", "alto", "A companhia pagou proventos em período de prejuízo.")
    if cover is not None and cover < 1:
        text = "o caixa livre foi negativo" if cover < 0 else f"o caixa livre cobriu {cover:.0%}"
        flag("cash", "médio", f"Nos últimos 12 meses, {text} dos proventos." if cover >= 0 else f"Nos últimos 12 meses, {text}: os proventos usaram caixa acumulado ou dívida.")  # fmt: skip
    f = c.fundamentals
    if f and len(f.annuals) >= 4:
        paid = [float(v) for a in f.annuals[-6:] if (v := f.dividends(a)) is not None]
        ttm, _ = f.dividends_ttm()
        if len(paid) >= 4 and ttm:
            typical = median(paid)
            if typical > 0 and float(ttm) > 2 * typical:
                flag("extraordinary", "médio", f"Os proventos de 12 meses são {float(ttm) / typical:.1f} vezes a mediana anual: pode haver pagamento extraordinário.")  # fmt: skip
        gaps = sum(1 for v in paid if v == 0)
        if gaps:
            flag(
                "interruption",
                "médio",
                f"Houve {gaps} exercício(s) sem proventos entre os últimos {len(paid)}.",
            )
        last = f.net_income(f.annuals[-1])
        if income is not None and last and last > 0 and income < float(last) * 0.7:
            flag("falling_profit", "médio", f"O lucro de 12 meses está {1 - income / float(last):.0%} abaixo do último exercício.")  # fmt: skip
        parent, ebit = f.net_income_ttm(), f.ttm("ebit")
        if c.sector not in {"bank", "insurance"} and parent and ebit is not None and parent > 0 and parent > ebit * Decimal("1.2"):  # fmt: skip
            flag("non_recurring", "médio", "O lucro supera o resultado operacional: pode depender de ganho financeiro, fiscal ou não recorrente.")  # fmt: skip
    return flags


def _quality(c: Context, coverage: float) -> dict[str, Any]:
    """Qualidade dos dados: completude e idade. Não mede a qualidade do ativo."""
    issues = list(c.warnings)
    stale = False
    if c.sector == "fii":
        if c.fund and (age := (c.as_of - c.fund[-1].ref_date).days) > FUND_MAX_AGE:
            stale = True
            issues.append(f"Último informe mensal tem {age} dias.")
    elif c.fundamentals and c.fundamentals.latest:
        age = (c.as_of - c.fundamentals.latest.ref_date).days
        if age > STATEMENT_MAX_AGE:
            stale = True
            issues.append(f"Último balanço tem {age} dias.")
        issues.extend(c.fundamentals.latest.warnings)
    if not c.price:
        issues.append("Sem cotação: valuation, risco e liquidez não foram avaliados.")
    elif (age := (c.as_of - c.price.date).days) > PRICE_MAX_AGE:
        stale = True
        issues.append(f"Cotação de {c.price.date:%d/%m/%Y}, com {age} dias.")
    if c.stats.suspicious:
        dates = ", ".join(f"{d:%d/%m/%Y}" for d in c.stats.suspicious[-3:])
        issues.append(f"Salto de preço sem evento cadastrado em {dates}. Cadastre o desdobramento ou grupamento; o histórico anterior foi ignorado.")  # fmt: skip
    level = (
        "baixa"
        if coverage < 0.6 or not c.price
        else "média"
        if coverage < 0.85 or stale or issues
        else "alta"
    )
    return {"level": level, "coverage": round(coverage, 4), "stale": stale, "issues": issues}


def _confidence(c: Context) -> dict[str, Any]:
    """Confiança metodológica: quanto o método se adapta ao caso. Regra declarada, não probabilidade."""
    limits = []
    if c.sector == "general":
        limits.append("Setor sem metodologia específica: usa curvas gerais.")
    if c.sector == "bank":
        limits.append("Sem Índice de Basileia e inadimplência, que não estão nesta base.")
    if c.sector == "insurance":
        limits.append("Sem índice combinado e sinistralidade, que não estão nesta base.")
    if c.sector == "commodity":
        limits.append("Resultado cíclico: 12 meses podem representar pico ou vale.")
    if c.sector == "fii":
        limits.append("Sem vacância, prazo dos contratos e risco de crédito, que não estão nesta base.")
    elif c.fundamentals and len(c.fundamentals.annuals) < 5:
        limits.append(f"Só {len(c.fundamentals.annuals)} exercício(s) carregado(s); o ideal são 5 ou mais.")
    if c.stats.observations < 250:
        limits.append("Menos de um ano de preços: as medidas de risco são frágeis ou ausentes.")
    return {"level": "alta" if not limits else "média" if len(limits) == 1 else "baixa", "limits": limits}


def _financial_risk(c: Context, items: dict[str, Indicator], risk_score: float | None) -> dict[str, Any]:
    reasons = []

    def above(code: str, limit: float, text: str) -> None:
        item = items.get(code)
        if item and item.value is not None and item.value > limit:
            reasons.append(text.format(item.value))

    above("volatility", 0.40, "Volatilidade anual de {:.0%}.")
    above("net_debt_ebitda", {"energy": 4.5, "sanitation": 4}.get(c.sector, 3), "Dívida líquida de {:.1f} vezes o EBITDA.")  # fmt: skip
    if (item := items.get("drawdown")) and item.value is not None and item.value < -0.5:
        reasons.append(f"Já caiu {-item.value:.0%} de um pico no período disponível.")
    if (item := items.get("net_income")) and item.value is not None and item.value < 0:
        reasons.append("Prejuízo nos últimos 12 meses.")
    if (item := items.get("turnover")) and item.value is not None and item.value < 1e6:
        reasons.append("Volume diário abaixo de R$ 1 milhão: pode ser difícil vender.")
    if risk_score is None and not reasons:
        level = "não avaliado"
    elif len(reasons) >= 2 or (risk_score is not None and risk_score < 35):
        level = "alto"
    elif reasons or risk_score is None or risk_score < 70:
        level = "médio"
    else:
        level = "baixo"
    rate, currency, regulation, operation = QUALITATIVE[c.sector]
    return {
        "level": level,
        "reasons": reasons,
        "note": "Risco baixo não significa ativo seguro: o histórico não garante o futuro.",
        "qualitative": {"juros": rate, "câmbio": currency, "regulação": regulation, "operação": operation},
    }


def analyze(c: Context) -> dict[str, Any]:
    builder = _Builder(c.sector)
    if c.sector == "fii":
        _fund_indicators(builder, c)
    else:
        _company_indicators(builder, c)
    _price_indicators(builder, c)
    items = builder.items
    rules = curves(c.sector)
    dimensions: list[dict[str, Any]] = []
    applicable_total = available_total = weighted = weight_sum = 0.0
    risk_score = None
    for code, (label, dimension_weight) in DIMENSIONS.items():
        lines = []
        for name, (dimension, weight, curve) in rules.items():
            if dimension != code:
                continue
            item = items.get(name) or Indicator(name, None, "missing", "Dado não disponível nas fontes.")
            items.setdefault(name, item)
            points = interpolate(curve, item.value) if item.value is not None else item.fixed_points
            if points is None and item.status == "not_applicable":
                continue
            lines.append((name, weight, points))
        applicable = sum(w for _, w, _ in lines)
        if not applicable:
            continue
        available = sum(w for _, w, p in lines if p is not None)
        applicable_total += dimension_weight
        available_total += dimension_weight * available / applicable
        score = sum(w * p for _, w, p in lines if p is not None) / available if available else None
        if score is not None:
            weighted += dimension_weight * score
            weight_sum += dimension_weight
        if code == "risk":
            risk_score = score
        dimensions.append(
            {"code": code, "label": label, "weight": dimension_weight, "score": score,
             "lines": [{"code": n, "points": p, "share": w / available if p is not None else 0} for n, w, p in lines]}
        )  # fmt: skip
    coverage = available_total / applicable_total if applicable_total else 0.0
    result = weighted / weight_sum if weight_sum and coverage >= MIN_COVERAGE else None
    # Sem preço não se avaliam valuation, risco e liquidez: a média do resto não é uma nota geral.
    score = result if c.price else None
    partial = result if not c.price else None
    for entry in dimensions:
        effective = entry["weight"] / weight_sum if weight_sum and entry["score"] is not None else 0
        entry["effective_weight"] = effective
        for line in entry["lines"]:
            line["contribution"] = (line["points"] or 0) * line["share"] * effective
    return {
        "ticker": c.ticker,
        "as_of": c.as_of.isoformat(),
        "methodology": VERSION,
        "sector": c.sector,
        "sector_label": SECTOR_LABELS[c.sector],
        "score": score,
        "partial_score": partial,
        "dimensions": dimensions,
        "indicators": [
            asdict(i)
            | {"ref_date": i.ref_date.isoformat() if i.ref_date else None}
            | {k: getattr(CATALOG[i.code], k) for k in ("label", "unit", "formula", "explanation")}
            for i in items.values()
        ],
        "data_quality": _quality(c, coverage),
        "method_confidence": _confidence(c),
        "financial_risk": _financial_risk(c, items, risk_score),
        "dividend_flags": dividend_flags(c, items),
        "disclaimer": "Pontuação por critérios declarados. Não é recomendação nem probabilidade de retorno.",
    }
