"""Metodologia 2026.1: o que se aplica a cada setor, pesos e curvas de pontuação.

As curvas são premissas declaradas do sistema. Não foram estimadas estatisticamente e não medem
probabilidade de retorno. Qualquer mudança exige nova versão, para preservar o histórico.
"""

from dataclasses import dataclass

VERSION = "2026.1"
Curve = tuple[tuple[float, float], ...]

DIMENSIONS = {
    "quality": ("Qualidade financeira", 25),
    "consistency": ("Consistência dos resultados", 15),
    "dividends": ("Sustentabilidade dos proventos", 20),
    "valuation": ("Valuation", 15),
    "risk": ("Risco", 10),
    "liquidity": ("Liquidez", 5),
    "growth": ("Crescimento", 10),
}

SECTOR_LABELS = {
    "general": "Geral",
    "bank": "Bancos",
    "insurance": "Seguradoras",
    "energy": "Energia elétrica",
    "sanitation": "Saneamento",
    "commodity": "Commodities",
    "retail": "Varejo",
    "fii": "Fundos imobiliários",
}


@dataclass(frozen=True, slots=True)
class Meta:
    label: str
    unit: str
    formula: str
    explanation: str


CATALOG: dict[str, Meta] = {
    "pl": Meta("P/L", "x", "Valor de mercado ÷ lucro do controlador (12 meses)", "Quantos anos do lucro atual o preço equivale. Baixo pode ser barato ou sinal de lucro que vai cair."),
    "pvp": Meta("P/VP", "x", "Valor de mercado ÷ patrimônio do controlador", "Compara o preço com o patrimônio contábil."),
    "ev_ebitda": Meta("EV/EBITDA", "x", "(Valor de mercado + dívida líquida + minoritários) ÷ EBITDA", "Preço da empresa inteira, incluindo a dívida, sobre a geração operacional."),
    "roe": Meta("ROE", "%", "Lucro do controlador (12 meses) ÷ patrimônio médio", "Retorno sobre o capital dos acionistas. Dívida alta pode inflar."),
    "roic": Meta("ROIC", "%", "EBIT (12 meses) × (1 − 34%) ÷ (patrimônio + dívida bruta − caixa)", "Retorno sobre todo o capital investido, com imposto teórico de 34%."),
    "ebitda": Meta("EBITDA", "R$", "EBIT + depreciação e amortização (12 meses)", "Geração operacional antes de juros, impostos e depreciação."),
    "net_margin": Meta("Margem líquida", "%", "Lucro consolidado ÷ receita líquida (12 meses)", "Quanto da receita vira lucro."),
    "ebitda_margin": Meta("Margem EBITDA", "%", "EBITDA ÷ receita líquida (12 meses)", "Quanto da receita vira geração operacional."),
    "revenue": Meta("Receita líquida", "R$", "Últimos 12 meses", "Vendas líquidas de impostos e devoluções."),
    "revenue_growth": Meta("Crescimento da receita", "% a.a.", "Taxa composta de até 5 exercícios", "Crescimento nominal: inclui inflação."),
    "net_income": Meta("Lucro líquido", "R$", "Atribuído ao controlador, 12 meses", "Resultado que pertence aos acionistas da companhia."),
    "income_growth": Meta("Crescimento do lucro", "% a.a.", "Taxa composta de até 5 exercícios", "Só existe quando o primeiro e o último lucros são positivos."),
    "net_debt_ebitda": Meta("Dívida líquida/EBITDA", "x", "(Empréstimos − caixa − aplicações) ÷ EBITDA", "Anos de geração operacional para quitar a dívida. Não inclui arrendamentos."),
    "current_ratio": Meta("Liquidez corrente", "x", "Ativo circulante ÷ passivo circulante", "Capacidade de pagar contas de curto prazo."),
    "fcf": Meta("Fluxo de caixa livre", "R$", "Caixa operacional − investimentos em imobilizado e intangível", "Caixa que sobra para dívida e proventos."),
    "equity_assets": Meta("Patrimônio/ativos", "%", "Patrimônio líquido ÷ ativo total", "Capital próprio da instituição. Não substitui o Índice de Basileia."),
    "payout": Meta("Payout", "%", "Proventos ÷ lucro do controlador (12 meses)", "Parcela do lucro distribuída. Acima de 100% não se sustenta."),
    "dy": Meta("Dividend yield 12 meses", "%", "Proventos dos últimos 12 meses ÷ valor de mercado", "Passado, não promessa. Yield muito alto costuma sinalizar risco ou evento extraordinário."),
    "fcf_cover": Meta("Cobertura por caixa livre", "x", "Fluxo de caixa livre ÷ proventos (12 meses)", "Abaixo de 1, a empresa distribuiu mais do que gerou de caixa."),
    "paying_years": Meta("Regularidade dos proventos", "%", "Exercícios com proventos ÷ exercícios analisados (até 10)", "Frequência de anos em que houve distribuição."),
    "dividend_growth": Meta("Crescimento dos proventos", "% a.a.", "Taxa composta do total distribuído em até 5 exercícios", "Baseado no valor total, não por ação."),
    "profit_years": Meta("Anos com lucro", "%", "Exercícios lucrativos ÷ exercícios analisados (até 10)", "Histórico de resultados positivos."),
    "roe_floor": Meta("Pior ROE em 5 anos", "%", "Menor ROE anual dos últimos 5 exercícios", "Mostra a resistência em anos ruins."),
    "volatility": Meta("Volatilidade anual", "%", "Desvio-padrão dos retornos diários × √252", "Intensidade das oscilações nos últimos 12 meses."),
    "drawdown": Meta("Maior queda", "%", "Pior variação entre um pico e o vale seguinte", "Quanto o investidor teria visto cair no período disponível."),
    "beta": Meta("Beta", "x", "Covariância com BOVA11 ÷ variância de BOVA11 (semanal)", "Sensibilidade ao mercado."),
    "fx_beta": Meta("Sensibilidade ao dólar", "x", "Covariância com o dólar PTAX ÷ variância do dólar (semanal)", "Associação histórica com o câmbio, não causalidade."),
    "turnover": Meta("Volume diário mediano", "R$", "Mediana dos últimos 60 pregões", "Facilidade para comprar e vender sem afetar o preço."),
    "nav_growth": Meta("Variação do VP por cota", "% a.a.", "Valor patrimonial por cota em até 36 meses", "Mostra se o fundo preserva o patrimônio enquanto distribui."),
    "paying_months": Meta("Meses com rendimento", "%", "Meses com yield positivo ÷ últimos 24 meses", "Regularidade da distribuição mensal."),
    "yield_stability": Meta("Oscilação do rendimento", "%", "Desvio-padrão ÷ média do yield mensal (24 meses)", "Quanto menor, mais estável a distribuição."),
    "nav": Meta("Patrimônio do fundo", "R$", "Informe mensal da CVM", "Fundos maiores tendem a diluir riscos específicos."),
    "holders": Meta("Cotistas", "", "Informe mensal da CVM", "Número de investidores."),
}  # fmt: skip

# indicador -> (dimensão, peso na dimensão, curva)
BASE: dict[str, tuple[str, float, Curve]] = {
    "roe": ("quality", 3, ((0, 0), (0.08, 35), (0.15, 70), (0.25, 100))),
    "roic": ("quality", 3, ((0, 0), (0.06, 35), (0.12, 70), (0.20, 100))),
    "net_margin": ("quality", 2, ((0, 0), (0.05, 40), (0.12, 70), (0.25, 100))),
    "ebitda_margin": ("quality", 1, ((0, 0), (0.10, 40), (0.25, 75), (0.45, 100))),
    "net_debt_ebitda": ("quality", 3, ((0, 100), (1.5, 80), (3, 45), (5, 0))),
    "current_ratio": ("quality", 1, ((0.5, 0), (1, 50), (1.5, 85), (2, 100))),
    "profit_years": ("consistency", 3, ((0.5, 0), (0.8, 50), (1, 100))),
    "roe_floor": ("consistency", 2, ((-0.05, 0), (0, 25), (0.08, 65), (0.15, 100))),
    "dy": ("dividends", 2, ((0, 0), (0.03, 40), (0.06, 80), (0.09, 100), (0.13, 70), (0.20, 20))),
    "payout": ("dividends", 3, ((0, 0), (0.25, 60), (0.45, 100), (0.70, 90), (1.0, 25), (1.3, 0))),
    "fcf_cover": ("dividends", 3, ((0, 0), (0.8, 35), (1.2, 75), (2, 100))),
    "paying_years": ("dividends", 3, ((0.4, 0), (0.8, 55), (1, 100))),
    "dividend_growth": ("dividends", 1, ((-0.15, 0), (0, 45), (0.05, 65), (0.15, 100))),
    "pl": ("valuation", 3, ((3, 80), (6, 100), (10, 80), (16, 50), (30, 0))),
    "pvp": ("valuation", 2, ((0.4, 80), (0.8, 100), (1.5, 75), (3, 35), (6, 0))),
    "ev_ebitda": ("valuation", 2, ((3, 100), (6, 80), (10, 45), (16, 0))),
    "volatility": ("risk", 3, ((0.18, 100), (0.30, 70), (0.45, 30), (0.70, 0))),
    "drawdown": ("risk", 2, ((-0.75, 0), (-0.50, 30), (-0.30, 65), (-0.15, 100))),
    "beta": ("risk", 1, ((0.5, 100), (1, 65), (1.6, 15), (2, 0))),
    "turnover": ("liquidity", 1, ((1e5, 0), (1e6, 35), (1e7, 70), (1e8, 100))),
    "revenue_growth": ("growth", 2, ((-0.05, 0), (0.04, 40), (0.10, 75), (0.20, 100))),
    "income_growth": ("growth", 2, ((-0.10, 0), (0.04, 45), (0.12, 80), (0.25, 100))),
}  # fmt: skip

_FINANCIAL_NA = {
    "roic": "Dívida é matéria-prima do negócio financeiro; capital investido não se separa.",
    "ebitda": "Juros são resultado operacional em instituições financeiras.",
    "ebitda_margin": "Juros são resultado operacional em instituições financeiras.",
    "ev_ebitda": "Juros são resultado operacional em instituições financeiras.",
    "net_debt_ebitda": "Captação de clientes não é dívida corporativa.",
    "current_ratio": "O balanço não separa circulante e não circulante.",
    "fcf": "O caixa operacional inclui captações e empréstimos a clientes.",
    "fcf_cover": "O caixa operacional inclui captações e empréstimos a clientes.",
    "net_margin": "A receita varia com a taxa de juros e não mede eficiência.",
    "revenue_growth": "A receita varia com a taxa de juros e não mede expansão.",
}

NOT_APPLICABLE: dict[str, dict[str, str]] = {"bank": _FINANCIAL_NA, "insurance": _FINANCIAL_NA}

OVERRIDES: dict[str, dict[str, tuple[str, float, Curve]]] = {
    "bank": {
        "roe": ("quality", 4, ((0, 0), (0.08, 25), (0.14, 60), (0.22, 100))),
        "equity_assets": ("quality", 2, ((0.03, 0), (0.06, 45), (0.09, 80), (0.13, 100))),
        "payout": ("dividends", 3, ((0, 0), (0.25, 70), (0.45, 100), (0.65, 80), (0.9, 25), (1.1, 0))),
        "pl": ("valuation", 3, ((3, 85), (6, 100), (9, 75), (13, 45), (20, 0))),
        "pvp": ("valuation", 3, ((0.4, 85), (0.8, 100), (1.3, 70), (2, 40), (3.5, 0))),
    },
    "insurance": {
        "roe": ("quality", 4, ((0, 0), (0.10, 30), (0.20, 70), (0.35, 100))),
        "payout": ("dividends", 3, ((0, 0), (0.3, 60), (0.6, 100), (0.95, 85), (1.1, 25), (1.3, 0))),
        "pl": ("valuation", 3, ((4, 90), (8, 100), (12, 70), (18, 35), (30, 0))),
        "pvp": ("valuation", 1, ((0.8, 100), (2, 75), (5, 40), (9, 0))),
    },
    "energy": {
        "net_debt_ebitda": ("quality", 3, ((0, 95), (2.5, 80), (3.5, 55), (4.5, 25), (6, 0))),
        "ebitda_margin": ("quality", 2, ((0.10, 0), (0.25, 45), (0.45, 75), (0.70, 100))),
        "payout": ("dividends", 3, ((0, 0), (0.25, 60), (0.5, 100), (0.85, 85), (1.05, 25), (1.3, 0))),
    },
    "sanitation": {
        "net_debt_ebitda": ("quality", 3, ((0, 95), (2, 80), (3, 55), (4, 20), (5.5, 0))),
        "ebitda_margin": ("quality", 2, ((0.10, 0), (0.25, 45), (0.40, 80), (0.55, 100))),
        "payout": ("dividends", 3, ((0, 0), (0.25, 80), (0.45, 100), (0.7, 70), (1.0, 20), (1.3, 0))),
    },
    "commodity": {
        # Lucro de pico engana: P/L baixo pontua menos e o pior ano pesa mais.
        "net_debt_ebitda": ("quality", 4, ((0, 100), (1, 80), (2, 45), (3.5, 0))),
        "roe_floor": ("consistency", 4, ((-0.10, 0), (0, 35), (0.06, 70), (0.12, 100))),
        "pl": ("valuation", 1, ((2, 50), (6, 75), (10, 70), (16, 40), (30, 0))),
        "dy": ("dividends", 1, ((0, 0), (0.03, 45), (0.07, 80), (0.12, 75), (0.20, 20))),
    },
    "retail": {
        "net_margin": ("quality", 2, ((0, 0), (0.02, 40), (0.05, 75), (0.10, 100))),
        "ebitda_margin": ("quality", 1, ((0.02, 0), (0.06, 45), (0.12, 80), (0.20, 100))),
        "net_debt_ebitda": ("quality", 3, ((0, 100), (1, 75), (2, 45), (3.5, 0))),
        "current_ratio": ("quality", 2, ((0.8, 0), (1.1, 45), (1.5, 85), (2, 100))),
    },
}  # fmt: skip

FII: dict[str, tuple[str, float, Curve]] = {
    "nav": ("quality", 2, ((5e7, 0), (3e8, 45), (1e9, 75), (3e9, 100))),
    "holders": ("quality", 1, ((500, 0), (5e3, 40), (5e4, 80), (2e5, 100))),
    "nav_growth": ("consistency", 3, ((-0.10, 0), (-0.02, 40), (0.02, 75), (0.06, 100))),
    "dy": ("dividends", 2, ((0.03, 0), (0.07, 60), (0.10, 95), (0.12, 100), (0.15, 60), (0.20, 15))),
    "paying_months": ("dividends", 3, ((0.5, 0), (0.85, 50), (1, 100))),
    "yield_stability": ("dividends", 2, ((0.08, 100), (0.25, 70), (0.6, 20), (1, 0))),
    "pvp": ("valuation", 3, ((0.5, 60), (0.8, 95), (0.95, 100), (1.05, 70), (1.2, 30), (1.4, 0))),
    "volatility": ("risk", 3, ((0.08, 100), (0.15, 75), (0.25, 30), (0.40, 0))),
    "drawdown": ("risk", 2, ((-0.50, 0), (-0.30, 30), (-0.15, 70), (-0.05, 100))),
    "turnover": ("liquidity", 1, ((2e4, 0), (2e5, 35), (2e6, 75), (1e7, 100))),
}  # fmt: skip


def curves(sector: str) -> dict[str, tuple[str, float, Curve]]:
    if sector == "fii":
        return FII
    blocked = NOT_APPLICABLE.get(sector, {})
    merged = BASE | OVERRIDES.get(sector, {})
    return {code: rule for code, rule in merged.items() if code not in blocked}


_SECTOR_WORDS = (
    ("bank", ("bancos",)),
    ("insurance", ("seguradoras",)),
    ("energy", ("energia elétrica",)),
    ("sanitation", ("saneamento",)),
    (
        "commodity",
        ("petróleo", "extração mineral", "metalurgia", "siderurgia", "papel e celulose", "agricultura"),
    ),
    ("retail", ("comércio (atacado e varejo)",)),
)


def sector_group(cvm_sector: str | None) -> str:
    """Classifica pelo setor do cadastro da CVM (inclui 'Emp. Adm. Part. - <setor>')."""
    text = (cvm_sector or "").lower()
    return next((group for group, words in _SECTOR_WORDS if any(w in text for w in words)), "general")


# Avaliação qualitativa do setor, sem medição: (juros, câmbio, regulação, operação)
QUALITATIVE = {
    "general": ("Depende do endividamento e do crédito ao cliente.", "Depende de custos importados e exportações.", "Regras tributárias e setoriais.", "Execução, concorrência e fornecedores."),
    "bank": ("Alta: juros afetam margem, demanda e inadimplência.", "Moderada, via operações externas.", "Alta: capital mínimo, compulsório e tributação do lucro.", "Inadimplência, fraude e tecnologia."),
    "insurance": ("Moderada a alta: juros maiores elevam o resultado financeiro.", "Baixa a moderada.", "Alta: supervisão da Susep e reservas.", "Sinistralidade e contratos de distribuição."),
    "energy": ("Alta: dívida longa e concessões avaliadas por fluxo de caixa.", "Baixa a moderada; relevante em Itaipu e dívida externa.", "Alta: revisão tarifária e vencimento de concessões.", "Hidrologia, cortes de geração e perdas."),
    "sanitation": ("Alta: investimentos pesados financiados por dívida.", "Baixa.", "Alta: tarifa, metas de universalização e concessões municipais.", "Estiagem, perdas de água e obras."),
    "commodity": ("Moderada.", "Alta: receita costuma seguir o dólar.", "Moderada a alta: licenças, royalties e tributos de exportação.", "Preço internacional, acidentes e ciclo global."),
    "retail": ("Alta: crédito e consumo dependem dos juros.", "Moderada, via importados.", "Moderada: tributação e regras trabalhistas.", "Estoque, inadimplência e concorrência digital."),
    "fii": ("Alta: competem com a renda fixa e o valor dos imóveis cai com juros altos.", "Baixa.", "Moderada: a isenção dos rendimentos depende de lei.", "Vacância, inadimplência e concentração. A vacância não está nesta base."),
}  # fmt: skip
