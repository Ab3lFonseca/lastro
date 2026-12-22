"""Normalização das demonstrações da CVM em métricas comparáveis.

As contas são localizadas por código + descrição porque o plano muda por setor: o patrimônio
líquido é a conta 2.03 na indústria, 2.07 ou 2.08 em bancos. O que não é encontrado fica ausente.
"""

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

import polars as pl

BALANCE = {"BPA", "BPP"}

# métrica: (demonstração, regex do código, regex da descrição sem diferenciar maiúsculas)
RULES: dict[str, tuple[str, str, str]] = {
    "revenue": ("DRE", r"^3\.01$", r"."),
    "gross_profit": ("DRE", r"^3\.03$", r"^resultado bruto"),
    "ebit": ("DRE", r"^3\.\d\d$", r"^resultado antes do resultado financeiro e dos tributos"),
    "net_income": ("DRE", r"^3\.\d\d$", r"^lucro.*(consolidado do per[ií]odo|/preju[ií]zo do per[ií]odo|l[ií]quido do per[ií]odo)"),
    "net_income_parent": ("DRE", r"^3\.\d\d\.01$", r"^atribu[ií]do a(os)? s[óo]cios da (empresa )?controladora"),
    "total_assets": ("BPA", r"^1$", r"."),
    "current_assets": ("BPA", r"^1\.01$", r"^ativo circulante"),
    "cash": ("BPA", r"^1\.01(\.01)?$", r"^caixa e equivalentes"),
    "financial_investments": ("BPA", r"^1\.01\.02$", r"^aplica[çc][õo]es financeiras"),
    "current_liabilities": ("BPP", r"^2\.01$", r"^passivo circulante"),
    "debt_short": ("BPP", r"^2\.01\.04$", r"^empr[ée]stimos e financiamentos"),
    "debt_long": ("BPP", r"^2\.02\.01$", r"^empr[ée]stimos e financiamentos"),
    "equity": ("BPP", r"^2\.\d\d$", r"^patrim[ôo]nio l[ií]quido"),
    "minority_equity": ("BPP", r"^2\.\d\d\.\d\d$", r"(participa[çc][ãa]o dos acionistas n[ãa]o controladores|atribu[ií]do aos n[ãa]o controladores)"),
    "depreciation": ("DVA", r"^7\.\d\d\.01$", r"^deprecia[çc][ãa]o, amortiza[çc][ãa]o"),
    "jcp_declared": ("DVA", r"^7\.\d\d\.04\.01$", r"^juros sobre o capital"),
    "dividends_declared": ("DVA", r"^7\.\d\d\.04\.02$", r"^dividendos$"),
    "operating_cash_flow": ("DFC", r"^6\.01$", r"."),
}  # fmt: skip

# Zero aqui significa "não preenchido": companhias lucrativas deixam a linha do controlador zerada.
ZERO_IS_MISSING = {"net_income_parent", "depreciation"}

# Somatórios de linhas livres do fluxo de caixa: a companhia escolhe a descrição.
_CAPEX = r"(imobilizad|intang[ií]ve|infraestrutura|ativos? de contrato|ativos? d[ae] concess|bens de capital|capex)"
_CAPEX_NOT = r"(alien|vend|receb|baixa|deprecia|amortiza|partes relac)"
_PAID = r"(dividend|juros (s/|sobre) ?(o )?capital|jcp|jscp|jsc\b)"
_PAID_NOT = r"(receb|n[ãa]o[ -]?control|minorit|adiant)"


@dataclass(slots=True)
class Statement:
    cnpj: str
    ref_date: dt.date
    version: int
    scope: str
    # (métrica, basis) -> (valor em reais, conta de origem)
    facts: dict[tuple[str, str], tuple[Decimal, str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _prepare(frame: pl.DataFrame, statement: str) -> pl.DataFrame:
    """Aplica escala, identifica o período e mantém só o acumulado do exercício."""
    frame = frame.with_columns(
        (
            pl.col("VL_CONTA").cast(pl.Decimal(38, 10), strict=False)
            * pl.when(pl.col("ESCALA_MOEDA") == "MIL").then(1000).otherwise(1)
        ).alias("value"),
        pl.when(pl.col("ORDEM_EXERC") == "ÚLTIMO")
        .then(pl.lit("cur"))
        .otherwise(pl.lit("prev"))
        .alias("basis"),
        pl.col("DS_CONTA").str.strip_chars().str.to_lowercase().alias("ds"),
    ).filter(pl.col("value").is_not_null())
    if statement in BALANCE:
        # A coluna de comparação do balanço é o fim do exercício anterior, não o mesmo trimestre.
        return frame.filter(pl.col("basis") == "cur")
    keys = ["CNPJ_CIA", "DT_REFER", "VERSAO", "basis"]
    # O ITR traz trimestre isolado e acumulado; o acumulado é o que começa antes.
    return frame.filter(pl.col("DT_INI_EXERC") == pl.col("DT_INI_EXERC").min().over(keys))


def _pick(frame: pl.DataFrame, metric: str) -> pl.DataFrame:
    _, code, description = RULES[metric]
    if metric in ZERO_IS_MISSING:
        frame = frame.filter(pl.col("value") != 0)
    return (
        frame.filter(pl.col("CD_CONTA").str.contains(code) & pl.col("ds").str.contains(description))
        .sort("CD_CONTA")
        .group_by("CNPJ_CIA", "DT_REFER", "VERSAO", "basis", maintain_order=True)
        .agg(
            pl.col("value").first(),
            (pl.col("CD_CONTA") + " " + pl.col("DS_CONTA")).first().alias("account"),
        )
        .with_columns(pl.lit(metric).alias("metric"))
    )


def _sum_lines(frame: pl.DataFrame, metric: str, group: str, include: str, exclude: str) -> pl.DataFrame:
    """Soma saídas de caixa de 3º nível (6.02.xx), sem descer aos filhos para não contar em dobro."""
    return (
        frame.filter(
            pl.col("CD_CONTA").str.contains(rf"^{group}\.\d\d$")
            & pl.col("ds").str.contains(include)
            & ~pl.col("ds").str.contains(exclude)
            & (pl.col("value") < 0)
        )
        .group_by("CNPJ_CIA", "DT_REFER", "VERSAO", "basis", maintain_order=True)
        .agg((-pl.col("value")).sum().alias("value"), pl.col("CD_CONTA").str.join(" + ").alias("account"))
        .with_columns(pl.lit(metric).alias("metric"))
    )


def extract_facts(tables: dict[tuple[str, str], pl.DataFrame], cnpjs: set[str]) -> list[Statement]:
    """`tables` mapeia (demonstração, 'con'|'ind') para as linhas cruas do CSV da CVM.

    Usa o consolidado quando existe; companhias sem controladas só publicam o individual.
    """
    statements: dict[tuple[str, str, str], Statement] = {}
    consolidated: set[tuple[str, str]] = set()
    if ("DRE", "con") in tables:
        rows = tables["DRE", "con"].select("CNPJ_CIA", "DT_REFER").unique().iter_rows()
        consolidated = {(c, d) for c, d in rows}
    for (statement, scope), table in tables.items():
        frame = table.filter(pl.col("CNPJ_CIA").is_in(list(cnpjs)))
        if scope == "ind" and consolidated:
            known = pl.DataFrame(list(consolidated), schema=["CNPJ_CIA", "DT_REFER"], orient="row")
            frame = frame.join(known, on=["CNPJ_CIA", "DT_REFER"], how="anti")
        if frame.is_empty():
            continue
        frame = _prepare(frame, statement)
        parts = [_pick(frame, m) for m, rule in RULES.items() if rule[0] == statement]
        if statement == "DFC":
            parts.append(_sum_lines(frame, "capex", r"6\.02", _CAPEX, _CAPEX_NOT))
            parts.append(_sum_lines(frame, "dividends_paid", r"6\.03", _PAID, _PAID_NOT))
        if statement == "DRE":
            parts.append(_eps(frame))
        for part in parts:
            for cnpj, ref, version, basis, value, account, metric in part.select(
                "CNPJ_CIA", "DT_REFER", "VERSAO", "basis", "value", "account", "metric"
            ).iter_rows():
                item = statements.setdefault(
                    (cnpj, ref, version),
                    Statement(cnpj, dt.date.fromisoformat(ref), int(version), scope),
                )
                item.facts[metric, basis] = (value, account)
    if ("DRE", "ind") in tables:
        _fill_eps_from_individual(statements, tables["DRE", "ind"], cnpjs)
    return list(statements.values())


def _eps(frame: pl.DataFrame) -> pl.DataFrame:
    """Lucro básico por ação, sem escala: serve para validar a quantidade de ações informada."""
    return (
        frame.filter(pl.col("CD_CONTA").str.contains(r"^3\.99(\.\d\d){0,2}$"))
        .with_columns(pl.col("VL_CONTA").cast(pl.Decimal(38, 10), strict=False).alias("value"))
        .filter(pl.col("value") != 0)
        # Preferência: básico de ON, outra classe, e por último linhas de cabeçalho preenchidas.
        .sort(
            ~pl.col("ds").str.contains(r"^on"),
            -pl.col("CD_CONTA").str.len_chars().cast(pl.Int64),
            "CD_CONTA",
        )
        .group_by("CNPJ_CIA", "DT_REFER", "VERSAO", "basis", maintain_order=True)
        .agg(
            pl.col("value").first(), (pl.col("CD_CONTA") + " " + pl.col("DS_CONTA")).first().alias("account")
        )
        .with_columns(pl.lit("eps").alias("metric"))
    )


def _fill_eps_from_individual(statements: dict, table: pl.DataFrame, cnpjs: set[str]) -> None:
    """O lucro por ação é o mesmo nas duas visões; algumas companhias só o preenchem na individual."""
    frame = _prepare(table.filter(pl.col("CNPJ_CIA").is_in(list(cnpjs))), "DRE")
    if frame.is_empty():
        return
    for row in _eps(frame).filter(pl.col("basis") == "cur").iter_rows(named=True):
        item = statements.get((row["CNPJ_CIA"], row["DT_REFER"], row["VERSAO"]))
        if item and ("eps", "cur") not in item.facts:
            item.facts["eps", "cur"] = (row["value"], row["account"] + " (individual)")


def _scale(ratio: Decimal) -> int | None:
    # Faixas largas: média ponderada, classes com direitos diferentes e emissões no período.
    if Decimal("0.2") < ratio < 5:
        return 1
    if 200 < ratio < 5000:
        return 1000
    return None


def add_shares(
    statement: Statement,
    common: Decimal,
    preferred: Decimal,
    treasury: Decimal,
    known: Decimal | None = None,
) -> None:
    """Registra as ações em circulação, corrigindo a escala.

    O arquivo de composição do capital não diz se os números estão em unidades ou milhares, e
    companhias usam as duas formas. O lucro por ação publicado decide; sem ele, vale a comparação
    com outro documento já conferido da mesma companhia (`known`).
    """
    outstanding = common + preferred - treasury
    if outstanding <= 0:
        statement.warnings.append("Quantidade de ações ausente ou zerada na CVM.")
        return
    income = statement.facts.get(("net_income_parent", "cur")) or statement.facts.get(("net_income", "cur"))
    eps = statement.facts.get(("eps", "cur"))
    scale = _scale(abs(income[0] / eps[0]) / outstanding) if income and eps and income[0] and eps[0] else None
    evidence = f"conferida com {eps[1]}" if eps else ""
    if scale is None and known:
        scale = _scale(known / outstanding)
        evidence = "conferida com outro documento da companhia"
    if scale is None:
        statement.warnings.append(
            "Quantidade de ações não confirmada pelo lucro por ação; indicadores por ação omitidos."
        )
        return
    unit = "em unidades" if scale == 1 else "informada em milhares, corrigida"
    source = f"composição do capital ({unit}; {evidence})"
    for metric, value in (
        ("shares", outstanding),
        ("shares_common", common),
        ("shares_preferred", preferred),
    ):
        statement.facts[metric, "cur"] = (value * scale, source)
