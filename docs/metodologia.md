# Metodologia

A mesma informação está na tela **Metodologia**. As curvas são premissas declaradas: não foram estimadas estatisticamente e não medem probabilidade de retorno. Mudança de regra gera nova versão, e as análises antigas guardam a versão usada.

## Como a nota é formada

1. Cada indicador vira pontos de 0 a 100 pela curva do setor.
2. A dimensão é a média ponderada dos seus indicadores.
3. A nota é a média ponderada das dimensões:

| Dimensão | Peso |
|---|---|
| Qualidade financeira | 25 |
| Sustentabilidade dos proventos | 20 |
| Consistência dos resultados | 15 |
| Valuation | 15 |
| Risco | 10 |
| Crescimento | 10 |
| Liquidez | 5 |

- Dado ausente redistribui o peso e reduz a qualidade dos dados. Não vira zero.
- Situação ruim que impede o cálculo vale zero: P/L com prejuízo, ROE com patrimônio negativo, EBITDA negativo.
- Com menos de 50% dos critérios cobertos não há nota.
- Sem preço há só **nota parcial**, que ignora valuation, risco e liquidez e não se compara com a nota completa.

## Três medidas que não se misturam

| Medida | Pergunta | Regra |
|---|---|---|
| Qualidade dos dados | Os dados estão completos e atuais? | Baixa: sem cotação ou cobertura < 60%. Média: < 85%, dado velho ou pendência. Velho é cotação > 4 dias, balanço > 200, informe de FII > 75 |
| Confiança na metodologia | O método serve para este caso? | Alta sem ressalvas; média com uma; baixa com duas ou mais |
| Risco financeiro | O que pode dar errado? | Alto: dois ou mais critérios, ou menos de 35 pontos em risco. Médio: um critério ou menos de 70 pontos. Não avaliado: sem preço e sem critério atingido |

Critérios de risco: volatilidade > 40%; dívida líquida/EBITDA > 3 (saneamento 4, energia 4,5); queda histórica > 50%; prejuízo em 12 meses; volume diário < R$ 1 milhão.

## Sinais nos proventos

| Sinal | Nível | Quando |
|---|---|---|
| Yield inflado pela queda | Alto | Yield > 8% e preço caiu mais de 30% em 12 meses |
| Payout acima do lucro | Alto | Payout > 100%, ou proventos com prejuízo |
| Patrimônio consumido (FII) | Alto | Yield > 12% e valor patrimonial caindo mais de 5% ao ano |
| Caixa insuficiente | Médio | Caixa livre menor que os proventos |
| Extraordinário | Médio | Proventos de 12 meses > 2 vezes a mediana anual |
| Interrupção | Médio | Algum exercício sem proventos entre os últimos 6 |
| Lucro em queda | Médio | Lucro de 12 meses mais de 30% abaixo do último exercício |
| Lucro não recorrente | Médio | Lucro > 120% do resultado operacional (exceto financeiras) |

## Doze meses

Lucro, receita e caixa: último exercício + acumulado do ano − mesmo período do ano anterior. Exemplo real, lucro da Petrobras em 09/2026: 125.039 + 110.605 − 94.952 = R$ 140.692 milhões.

## Carteira

- **Preço médio:** custo total com taxas ÷ quantidade. Venda não altera o preço médio.
- **Resultado realizado:** venda − custos − preço médio × quantidade.
- **Rentabilidade (TWR):** encadeia o retorno de cada dia e desconta aportes e retiradas. Mede as escolhas, não o tamanho do aporte.
- **TIR:** retorno anual do seu dinheiro, considerando as datas. Só aparece com um ano de carteira e preço de todos os ativos.
- **Retorno sobre o custo:** proventos de 12 meses ÷ capital aplicado.
- **Ativos equivalentes:** 1 ÷ soma dos quadrados dos pesos.

## Aporte do mês

Compra aos poucos o ativo de maior prioridade: nota − 25 × (parte usada do limite do ativo) − 15 × (parte usada do limite do setor). As quantidades são inteiras e os custos entram na conta. Os limites valem sobre a carteira somada a 12 aportes iguais; sem isso, uma carteira nova passaria do limite na primeira compra. Os cenários mostram proventos repetidos, pela metade, e preço 30% menor.

## Simulador

Mês a mês: aporte, custo, valorização, proventos líquidos e reinvestimento, em três cenários. O rendimento parte do valor inicial e converge para o de longo prazo, em vez de repetir o yield atual. Sem 12 meses de carteira, a partida é 5%, declarada como hipótese. Resultados em dinheiro de hoje, descontada a inflação.

## Teste histórico

- Decide só com o que tinha sido **recebido pela CVM** até a data.
- Compra no pregão seguinte, com custo por troca.
- Inclui companhias que depois saíram da bolsa; a que perde cotação é contada e informada.
- Uma classe de ação por companhia; volume mínimo de R$ 1 milhão por dia.

<!-- gerado a partir de lastro/domain/methodology.py -->

Versão 2026.1.

## Indicadores

| Indicador | Cálculo | Leitura |
|---|---|---|
| P/L | Valor de mercado ÷ lucro do controlador (12 meses) | Quantos anos do lucro atual o preço equivale. Baixo pode ser barato ou sinal de lucro que vai cair. |
| P/VP | Valor de mercado ÷ patrimônio do controlador | Compara o preço com o patrimônio contábil. |
| EV/EBITDA | (Valor de mercado + dívida líquida + minoritários) ÷ EBITDA | Preço da empresa inteira, incluindo a dívida, sobre a geração operacional. |
| ROE | Lucro do controlador (12 meses) ÷ patrimônio médio | Retorno sobre o capital dos acionistas. Dívida alta pode inflar. |
| ROIC | EBIT (12 meses) × (1 − 34%) ÷ (patrimônio + dívida bruta − caixa) | Retorno sobre todo o capital investido, com imposto teórico de 34%. |
| EBITDA | EBIT + depreciação e amortização (12 meses) | Geração operacional antes de juros, impostos e depreciação. |
| Margem líquida | Lucro consolidado ÷ receita líquida (12 meses) | Quanto da receita vira lucro. |
| Margem EBITDA | EBITDA ÷ receita líquida (12 meses) | Quanto da receita vira geração operacional. |
| Receita líquida | Últimos 12 meses | Vendas líquidas de impostos e devoluções. |
| Crescimento da receita | Taxa composta de até 5 exercícios | Crescimento nominal: inclui inflação. |
| Lucro líquido | Atribuído ao controlador, 12 meses | Resultado que pertence aos acionistas da companhia. |
| Crescimento do lucro | Taxa composta de até 5 exercícios | Só existe quando o primeiro e o último lucros são positivos. |
| Dívida líquida/EBITDA | (Empréstimos − caixa − aplicações) ÷ EBITDA | Anos de geração operacional para quitar a dívida. Não inclui arrendamentos. |
| Liquidez corrente | Ativo circulante ÷ passivo circulante | Capacidade de pagar contas de curto prazo. |
| Fluxo de caixa livre | Caixa operacional − investimentos em imobilizado e intangível | Caixa que sobra para dívida e proventos. |
| Patrimônio/ativos | Patrimônio líquido ÷ ativo total | Capital próprio da instituição. Não substitui o Índice de Basileia. |
| Payout | Proventos ÷ lucro do controlador (12 meses) | Parcela do lucro distribuída. Acima de 100% não se sustenta. |
| Dividend yield 12 meses | Proventos dos últimos 12 meses ÷ valor de mercado | Passado, não promessa. Yield muito alto costuma sinalizar risco ou evento extraordinário. |
| Cobertura por caixa livre | Fluxo de caixa livre ÷ proventos (12 meses) | Abaixo de 1, a empresa distribuiu mais do que gerou de caixa. |
| Regularidade dos proventos | Exercícios com proventos ÷ exercícios analisados (até 10) | Frequência de anos em que houve distribuição. |
| Crescimento dos proventos | Taxa composta do total distribuído em até 5 exercícios | Baseado no valor total, não por ação. |
| Anos com lucro | Exercícios lucrativos ÷ exercícios analisados (até 10) | Histórico de resultados positivos. |
| Pior ROE em 5 anos | Menor ROE anual dos últimos 5 exercícios | Mostra a resistência em anos ruins. |
| Volatilidade anual | Desvio-padrão dos retornos diários × √252 | Intensidade das oscilações nos últimos 12 meses. |
| Maior queda | Pior variação entre um pico e o vale seguinte | Quanto o investidor teria visto cair no período disponível. |
| Beta | Covariância com BOVA11 ÷ variância de BOVA11 (semanal) | Sensibilidade ao mercado. |
| Sensibilidade ao dólar | Covariância com o dólar PTAX ÷ variância do dólar (semanal) | Associação histórica com o câmbio, não causalidade. |
| Volume diário mediano | Mediana dos últimos 60 pregões | Facilidade para comprar e vender sem afetar o preço. |
| Variação do VP por cota | Valor patrimonial por cota em até 36 meses | Mostra se o fundo preserva o patrimônio enquanto distribui. |
| Meses com rendimento | Meses com yield positivo ÷ últimos 24 meses | Regularidade da distribuição mensal. |
| Oscilação do rendimento | Desvio-padrão ÷ média do yield mensal (24 meses) | Quanto menor, mais estável a distribuição. |
| Patrimônio do fundo | Informe mensal da CVM | Fundos maiores tendem a diluir riscos específicos. |
| Cotistas | Informe mensal da CVM | Número de investidores. |

## Curvas por setor

Cada par é valor → pontos; entre dois pares, interpolação linear.
O peso vale dentro da dimensão.

### Geral

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 3 | 0% → 0; 8% → 35; 15% → 70; 25% → 100 |
| Qualidade financeira | ROIC | 3 | 0% → 0; 6% → 35; 12% → 70; 20% → 100 |
| Qualidade financeira | Margem líquida | 2 | 0% → 0; 5% → 40; 12% → 70; 25% → 100 |
| Qualidade financeira | Margem EBITDA | 1 | 0% → 0; 10% → 40; 25% → 75; 45% → 100 |
| Qualidade financeira | Dívida líquida/EBITDA | 3 | 0x → 100; 1,5x → 80; 3x → 45; 5x → 0 |
| Qualidade financeira | Liquidez corrente | 1 | 0,5x → 0; 1x → 50; 1,5x → 85; 2x → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 60; 45% → 100; 70% → 90; 100% → 25; 130% → 0 |
| Sustentabilidade dos proventos | Cobertura por caixa livre | 3 | 0x → 0; 0,8x → 35; 1,2x → 75; 2x → 100 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 3x → 80; 6x → 100; 10x → 80; 16x → 50; 30x → 0 |
| Valuation | P/VP | 2 | 0,4x → 80; 0,8x → 100; 1,5x → 75; 3x → 35; 6x → 0 |
| Valuation | EV/EBITDA | 2 | 3x → 100; 6x → 80; 10x → 45; 16x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento da receita | 2 | -5% → 0; 4% → 40; 10% → 75; 20% → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

### Bancos

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 4 | 0% → 0; 8% → 25; 14% → 60; 22% → 100 |
| Qualidade financeira | Patrimônio/ativos | 2 | 3% → 0; 6% → 45; 9% → 80; 13% → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 70; 45% → 100; 65% → 80; 90% → 25; 110% → 0 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 3x → 85; 6x → 100; 9x → 75; 13x → 45; 20x → 0 |
| Valuation | P/VP | 3 | 0,4x → 85; 0,8x → 100; 1,3x → 70; 2x → 40; 3,5x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

Não se aplicam:

- **ROIC:** Dívida é matéria-prima do negócio financeiro; capital investido não se separa.
- **EBITDA:** Juros são resultado operacional em instituições financeiras.
- **Margem EBITDA:** Juros são resultado operacional em instituições financeiras.
- **EV/EBITDA:** Juros são resultado operacional em instituições financeiras.
- **Dívida líquida/EBITDA:** Captação de clientes não é dívida corporativa.
- **Liquidez corrente:** O balanço não separa circulante e não circulante.
- **Fluxo de caixa livre:** O caixa operacional inclui captações e empréstimos a clientes.
- **Cobertura por caixa livre:** O caixa operacional inclui captações e empréstimos a clientes.
- **Margem líquida:** A receita varia com a taxa de juros e não mede eficiência.
- **Crescimento da receita:** A receita varia com a taxa de juros e não mede expansão.

### Seguradoras

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 4 | 0% → 0; 10% → 30; 20% → 70; 35% → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 30% → 60; 60% → 100; 95% → 85; 110% → 25; 130% → 0 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 4x → 90; 8x → 100; 12x → 70; 18x → 35; 30x → 0 |
| Valuation | P/VP | 1 | 0,8x → 100; 2x → 75; 5x → 40; 9x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

Não se aplicam:

- **ROIC:** Dívida é matéria-prima do negócio financeiro; capital investido não se separa.
- **EBITDA:** Juros são resultado operacional em instituições financeiras.
- **Margem EBITDA:** Juros são resultado operacional em instituições financeiras.
- **EV/EBITDA:** Juros são resultado operacional em instituições financeiras.
- **Dívida líquida/EBITDA:** Captação de clientes não é dívida corporativa.
- **Liquidez corrente:** O balanço não separa circulante e não circulante.
- **Fluxo de caixa livre:** O caixa operacional inclui captações e empréstimos a clientes.
- **Cobertura por caixa livre:** O caixa operacional inclui captações e empréstimos a clientes.
- **Margem líquida:** A receita varia com a taxa de juros e não mede eficiência.
- **Crescimento da receita:** A receita varia com a taxa de juros e não mede expansão.

### Energia elétrica

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 3 | 0% → 0; 8% → 35; 15% → 70; 25% → 100 |
| Qualidade financeira | ROIC | 3 | 0% → 0; 6% → 35; 12% → 70; 20% → 100 |
| Qualidade financeira | Margem líquida | 2 | 0% → 0; 5% → 40; 12% → 70; 25% → 100 |
| Qualidade financeira | Margem EBITDA | 2 | 10% → 0; 25% → 45; 45% → 75; 70% → 100 |
| Qualidade financeira | Dívida líquida/EBITDA | 3 | 0x → 95; 2,5x → 80; 3,5x → 55; 4,5x → 25; 6x → 0 |
| Qualidade financeira | Liquidez corrente | 1 | 0,5x → 0; 1x → 50; 1,5x → 85; 2x → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 60; 50% → 100; 85% → 85; 105% → 25; 130% → 0 |
| Sustentabilidade dos proventos | Cobertura por caixa livre | 3 | 0x → 0; 0,8x → 35; 1,2x → 75; 2x → 100 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 3x → 80; 6x → 100; 10x → 80; 16x → 50; 30x → 0 |
| Valuation | P/VP | 2 | 0,4x → 80; 0,8x → 100; 1,5x → 75; 3x → 35; 6x → 0 |
| Valuation | EV/EBITDA | 2 | 3x → 100; 6x → 80; 10x → 45; 16x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento da receita | 2 | -5% → 0; 4% → 40; 10% → 75; 20% → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

### Saneamento

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 3 | 0% → 0; 8% → 35; 15% → 70; 25% → 100 |
| Qualidade financeira | ROIC | 3 | 0% → 0; 6% → 35; 12% → 70; 20% → 100 |
| Qualidade financeira | Margem líquida | 2 | 0% → 0; 5% → 40; 12% → 70; 25% → 100 |
| Qualidade financeira | Margem EBITDA | 2 | 10% → 0; 25% → 45; 40% → 80; 55% → 100 |
| Qualidade financeira | Dívida líquida/EBITDA | 3 | 0x → 95; 2x → 80; 3x → 55; 4x → 20; 5,5x → 0 |
| Qualidade financeira | Liquidez corrente | 1 | 0,5x → 0; 1x → 50; 1,5x → 85; 2x → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 80; 45% → 100; 70% → 70; 100% → 20; 130% → 0 |
| Sustentabilidade dos proventos | Cobertura por caixa livre | 3 | 0x → 0; 0,8x → 35; 1,2x → 75; 2x → 100 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 3x → 80; 6x → 100; 10x → 80; 16x → 50; 30x → 0 |
| Valuation | P/VP | 2 | 0,4x → 80; 0,8x → 100; 1,5x → 75; 3x → 35; 6x → 0 |
| Valuation | EV/EBITDA | 2 | 3x → 100; 6x → 80; 10x → 45; 16x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento da receita | 2 | -5% → 0; 4% → 40; 10% → 75; 20% → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

### Commodities

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 3 | 0% → 0; 8% → 35; 15% → 70; 25% → 100 |
| Qualidade financeira | ROIC | 3 | 0% → 0; 6% → 35; 12% → 70; 20% → 100 |
| Qualidade financeira | Margem líquida | 2 | 0% → 0; 5% → 40; 12% → 70; 25% → 100 |
| Qualidade financeira | Margem EBITDA | 1 | 0% → 0; 10% → 40; 25% → 75; 45% → 100 |
| Qualidade financeira | Dívida líquida/EBITDA | 4 | 0x → 100; 1x → 80; 2x → 45; 3,5x → 0 |
| Qualidade financeira | Liquidez corrente | 1 | 0,5x → 0; 1x → 50; 1,5x → 85; 2x → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 4 | -10% → 0; 0% → 35; 6% → 70; 12% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 1 | 0% → 0; 3% → 45; 7% → 80; 12% → 75; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 60; 45% → 100; 70% → 90; 100% → 25; 130% → 0 |
| Sustentabilidade dos proventos | Cobertura por caixa livre | 3 | 0x → 0; 0,8x → 35; 1,2x → 75; 2x → 100 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 1 | 2x → 50; 6x → 75; 10x → 70; 16x → 40; 30x → 0 |
| Valuation | P/VP | 2 | 0,4x → 80; 0,8x → 100; 1,5x → 75; 3x → 35; 6x → 0 |
| Valuation | EV/EBITDA | 2 | 3x → 100; 6x → 80; 10x → 45; 16x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento da receita | 2 | -5% → 0; 4% → 40; 10% → 75; 20% → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

### Varejo

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | ROE | 3 | 0% → 0; 8% → 35; 15% → 70; 25% → 100 |
| Qualidade financeira | ROIC | 3 | 0% → 0; 6% → 35; 12% → 70; 20% → 100 |
| Qualidade financeira | Margem líquida | 2 | 0% → 0; 2% → 40; 5% → 75; 10% → 100 |
| Qualidade financeira | Margem EBITDA | 1 | 2% → 0; 6% → 45; 12% → 80; 20% → 100 |
| Qualidade financeira | Dívida líquida/EBITDA | 3 | 0x → 100; 1x → 75; 2x → 45; 3,5x → 0 |
| Qualidade financeira | Liquidez corrente | 2 | 0,8x → 0; 1,1x → 45; 1,5x → 85; 2x → 100 |
| Consistência dos resultados | Anos com lucro | 3 | 50% → 0; 80% → 50; 100% → 100 |
| Consistência dos resultados | Pior ROE em 5 anos | 2 | -5% → 0; 0% → 25; 8% → 65; 15% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 0% → 0; 3% → 40; 6% → 80; 9% → 100; 13% → 70; 20% → 20 |
| Sustentabilidade dos proventos | Payout | 3 | 0% → 0; 25% → 60; 45% → 100; 70% → 90; 100% → 25; 130% → 0 |
| Sustentabilidade dos proventos | Cobertura por caixa livre | 3 | 0x → 0; 0,8x → 35; 1,2x → 75; 2x → 100 |
| Sustentabilidade dos proventos | Regularidade dos proventos | 3 | 40% → 0; 80% → 55; 100% → 100 |
| Sustentabilidade dos proventos | Crescimento dos proventos | 1 | -15% → 0; 0% → 45; 5% → 65; 15% → 100 |
| Valuation | P/L | 3 | 3x → 80; 6x → 100; 10x → 80; 16x → 50; 30x → 0 |
| Valuation | P/VP | 2 | 0,4x → 80; 0,8x → 100; 1,5x → 75; 3x → 35; 6x → 0 |
| Valuation | EV/EBITDA | 2 | 3x → 100; 6x → 80; 10x → 45; 16x → 0 |
| Risco | Volatilidade anual | 3 | 18% → 100; 30% → 70; 45% → 30; 70% → 0 |
| Risco | Maior queda | 2 | -75% → 0; -50% → 30; -30% → 65; -15% → 100 |
| Risco | Beta | 1 | 0,5x → 100; 1x → 65; 1,6x → 15; 2x → 0 |
| Liquidez | Volume diário mediano | 1 | 100000 → 0; 1 mi → 35; 10 mi → 70; 100 mi → 100 |
| Crescimento | Crescimento da receita | 2 | -5% → 0; 4% → 40; 10% → 75; 20% → 100 |
| Crescimento | Crescimento do lucro | 2 | -10% → 0; 4% → 45; 12% → 80; 25% → 100 |

### Fundos imobiliários

| Dimensão | Indicador | Peso | Curva |
|---|---|---|---|
| Qualidade financeira | Patrimônio do fundo | 2 | 50 mi → 0; 300 mi → 45; 1 bi → 75; 3 bi → 100 |
| Qualidade financeira | Cotistas | 1 | 500 → 0; 5000 → 40; 50000 → 80; 200000 → 100 |
| Consistência dos resultados | Variação do VP por cota | 3 | -10% → 0; -2% → 40; 2% → 75; 6% → 100 |
| Sustentabilidade dos proventos | Dividend yield 12 meses | 2 | 3% → 0; 7% → 60; 10% → 95; 12% → 100; 15% → 60; 20% → 15 |
| Sustentabilidade dos proventos | Meses com rendimento | 3 | 50% → 0; 85% → 50; 100% → 100 |
| Sustentabilidade dos proventos | Oscilação do rendimento | 2 | 8% → 100; 25% → 70; 60% → 20; 100% → 0 |
| Valuation | P/VP | 3 | 0,5x → 60; 0,8x → 95; 0,95x → 100; 1,05x → 70; 1,2x → 30; 1,4x → 0 |
| Risco | Volatilidade anual | 3 | 8% → 100; 15% → 75; 25% → 30; 40% → 0 |
| Risco | Maior queda | 2 | -50% → 0; -30% → 30; -15% → 70; -5% → 100 |
| Liquidez | Volume diário mediano | 1 | 20000 → 0; 200000 → 35; 2 mi → 75; 10 mi → 100 |
