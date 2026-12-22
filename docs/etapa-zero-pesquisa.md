# Etapa Zero: pesquisa do ecossistema

Consulta feita em 22/12/2026. Convenção: **[testado]** = requisição real feita nesta sessão; **[lido]** = texto oficial lido; **[secundário]** = resultado de busca, sem leitura do documento original; **[não verificado]** = conhecimento geral, a confirmar.

## 1. Conclusões que mudam o projeto

1. **Cotações da B3 não podem ser coletadas por robô.** A página de cotações históricas diz: "é expressamente vedada a coleta automatizada, inclusive por meio de ferramentas de inteligência artificial, para quaisquer finalidades, comerciais ou não, próprias ou de terceiros" [lido]. O uso pessoal dos dados é permitido nos termos gerais [lido]. Consequência: o arquivo COTAHIST só entra se você o baixar manualmente. Bibliotecas que o baixam sozinhas (`rb3`, `b3-fetcher`) ficam fora desse uso.
2. **Fundamentos têm fonte oficial, aberta e automatizável.** A CVM publica DFP e ITR desde 2010 sob licença ODbL, com atualização semanal [testado/lido].
3. **Não existe importação gratuita por CPF.** As APIs da Área do Investidor da B3 são contratadas por empresas e tarifadas por conexão; no Open Finance, só instituições participantes recebem dados [secundário]. O caminho gratuito é exportar os arquivos da Área do Investidor e importá-los localmente.
4. **Data e valor de cada provento por ação são a maior lacuna gratuita.** A CVM permite calcular proventos por ano/trimestre e, para FIIs, o DY mensal. A data "com" e a de pagamento só vêm de comunicados ou da planilha do próprio investidor.

## 2. Fontes de dados

| Fonte | Conteúdo | Atualização | Histórico | Autenticação | Licença/condição | Automação | Situação |
|---|---|---|---|---|---|---|---|
| CVM DFP/ITR | Balanço, DRE, DFC, DVA, nº de ações | Semanal | 2010+ | Não | ODbL | Sim | [testado] 675 companhias na DFP 2025 |
| CVM FCA | Ticker ↔ CNPJ | Periódica | Por ano | Não | Portal CVM | Sim | [testado] PETR4, VALE3 e ITUB4 encontrados |
| CVM IPE | Índice de fatos relevantes, avisos, relatórios de proventos (com link) | Periódica | Por ano | Não | Portal CVM | Sim | [testado] 45.035 registros em 2026 |
| CVM Informe Mensal FII | VP/cota, DY do mês, patrimônio, cotistas, segmento | Mensal | 2016+ | Não | Portal CVM | Sim | [testado] dados até 11/2026 |
| BCB SGS | CDI, Selic, IPCA, câmbio | Diária/mensal | Por série | Não | ODbL | Sim, janela máxima de 10 anos em séries diárias | [testado] CDI até 21/12/2026 |
| IBGE (SIDRA) | IPCA número-índice | Mensal | Longo | Não | A confirmar | Sim | [testado] até 11/2026 |
| B3 COTAHIST | Preço, volume, ISIN; sem ajuste por proventos | Diária/anual | 1986+ | Não | Uso pessoal; **robô vedado** | **Não** | [lido] importação manual |
| B3 Área do Investidor | Posição, negociação, movimentação e proventos do titular | D-1 | 11/2019+ | Login do titular | Titular exporta | Não | [secundário] colunas a validar com arquivo real |
| brapi.dev, plano grátis | Cotação com atraso de ~30 min, 3 meses de histórico | Intradiária | 3 meses | Token | Freemium, sem cartão; sem dividendos; termos permitem uso pessoal e vedam redistribuição e exceder a cota | Sim | [testado/lido] 1.000 req./mês, 1 ativo por chamada, atualização a cada 30 min |
| Yahoo Finance (`yfinance`) | Cotações e proventos | Intradiária | Longo | Não | Endpoints não documentados; termos restringem coleta | Desaconselhada | [secundário] descartada |

Regras de coleta: o `robots.txt` da CVM pede 10 s entre requisições e proíbe `/api/` [lido]; o coletor usará só arquivos estáticos e respeitará o intervalo. A interface SOAP do SGS será desligada em 15/01/2027 [lido]; usaremos a REST.

### Prova de viabilidade com dados reais (DFP 2025, consolidado, R$ mil)

| Companhia | Achado | Consequência |
|---|---|---|
| Petrobras | Lucro 110.605.000; dividendos pagos no DFC 45.205.000 | Payout de caixa ≈ 40,9%, calculável só com CVM |
| Itaú Unibanco | Patrimônio na conta 2.08; versão 2 do documento | Plano de contas próprio de banco; reapresentações precisam ser versionadas |
| BB Seguridade | Receita (3.01) = 0; patrimônio na conta 2.03; resultado vem de equivalência | Margem líquida e EBITDA não se aplicam |

Isso confirma que a metodologia por setor é obrigatória, e não um refinamento.

## 3. Importação de investimentos

| Conceito | Situação |
|---|---|
| Identificação por CPF | Só diz quem é; não autoriza nada |
| Autenticação | Feita pelo titular no site da B3 ou da corretora, nunca neste sistema |
| Autorização | Consentimento dado a empresa contratante (B3) ou participante (Open Finance) |
| Disponibilidade | Planilha/PDF exportados pelo titular, notas de corretagem, informes |
| Uso automatizado | Sem via gratuita para pessoa física |

O sistema não pedirá CPF nem credenciais. Fluxo: arquivo → leitura local → conferência → confirmação → livro de movimentações, com hash do arquivo e da linha contra duplicidade. PDFs variam por corretora: só declararei suporte aos layouts testados com amostra real.

## 4. Tributação (parâmetros com vigência, não constantes)

| Regra | Valor | Base |
|---|---|---|
| JCP | 17,5% na fonte desde 01/01/2026 | LC 224/2025 [secundário] |
| Dividendos | 10% na fonte se > R$ 50 mil/mês pagos pela mesma empresa à mesma pessoa | Lei 15.270/2025 [secundário] |
| Rendimento de FII para pessoa física | Isento, atendidos os requisitos legais | MP 1.303 caducou [secundário] |
| Ganho em ações | 15%; isento se vendas ≤ R$ 20 mil/mês | [secundário] |
| Ganho em FII | 20%, sem essa isenção | [secundário] |

O Planalto não respondeu nesta sessão; os textos legais ainda precisam ser conferidos antes de codificar as regras.

## 5. Repositórios (estrelas em 22/12/2026)

| Projeto | ★ | Issues+PRs abertos | Licença | Decisão |
|---|---:|---:|---|---|
| fastapi/fastapi | 105.649 | 44 | MIT | **Usar** |
| sqlalchemy/sqlalchemy | 12.373 | 221 | MIT | **Usar** |
| pola-rs/polars | 40.848 | 3.021 | MIT [não verificado] | **Usar** no ETL |
| procrastinate-org/procrastinate | 1.489 | 81 | MIT | **Usar**: fila durável no próprio PostgreSQL |
| jsvine/pdfplumber | 10.988 | 175 | MIT | **Usar** para PDFs |
| vitejs/vite | 84.674 | 901 | MIT | **Usar** |
| TanStack/query, router | 50.811 / 15.482 | 193 / 981 | MIT | **Usar** |
| shadcn-ui/ui | 131.301 | 1.828 | MIT [não verificado] | **Usar** |
| apache/echarts | 68.021 | 1.556 | Apache-2.0 | **Usar** como única biblioteca de gráficos |
| HypothesisWorks/hypothesis, schemathesis | 9.439 / 3.922 | 47 / 3 | MPL-2.0 / MIT | **Usar** em testes |
| PythonicCafe/mercados | 82 | 1 | LGPL-3.0 | Referência; PyPI em 0.2.0 (05/2025), API instável, sem proventos de ações |
| renanmoretto/finbr | 15 | 0 | MIT | Referência; muito novo |
| thiagosalvatore/correpy | 59 | 6 | Apache-2.0 | Referência para notas; última versão de 06/2024 |
| MarceloPCF/COIR | 16 | 1 | A confirmar | Referência para layouts SINACOR |
| wealthfolio / ghostfolio | 10.051 / 9.889 | 597 / 381 | AGPL [não verificado] | Referência de UX; não cobrem CVM nem regras brasileiras |

Limite desta pesquisa: a API detalhada do GitHub está bloqueada aqui, então não coletei contribuidores nem separei issues de PRs. A consulta ao PyPI não acusou vulnerabilidades nas versões atuais dos pacotes Python avaliados; os pacotes npm não foram auditados.

## 6. Descartados

| Ferramenta | Motivo |
|---|---|
| Next.js (144.128★) | SSR/SEO não servem a um app local; exigiria um servidor Node a mais |
| TimescaleDB (23.996★) | ~500 ativos × 250 pregões × 10 anos ≈ 1,25 mi de linhas; PostgreSQL com índice resolve |
| Redis + Celery (29.425★) | Dois serviços extras para poucas tarefas diárias; Procrastinate cobre retentativa e retomada |
| DuckDB (44.276★) | Bom, mas criaria um segundo banco sem necessidade neste volume |
| PyMuPDF (11.367★) | AGPL ou licença comercial |
| backtrader (23.965★) | GPLv3+; última versão no PyPI de 04/2023 |
| vectorbt (10.259★), QuantStats (8.096★) | Não tratam publicação tardia de balanços nem tributação brasileira; métricas simples serão próprias e testadas |
| Lightweight Charts, Recharts | ECharts cobre candles, carteira e composição |
| Prometheus + Grafana | Exagero para um usuário; logs estruturados + tela de saúde das fontes |
| Ollama / RAG | Fora da v1: consome RAM e não melhora cálculo. Entra depois, opcional, para resumir comunicados |

## 7. Skills e plugins

- **Úteis:** superpowers (planejamento, TDD, depuração, verificação), frontend-design, dataviz, design:accessibility-review, engineering:testing-strategy, data:validate-data, security-review, code-review.
- **Descartados:** equity-research, investment-banking e claude-for-financial-advisors. São voltados ao mercado dos EUA, e a maioria dos conectores deste último falhou ao conectar (rede bloqueada).
- **Instalados:** nenhum; os disponíveis bastam.

## 8. Stack e arquitetura propostas

| Camada | Escolha | Justificativa |
|---|---|---|
| Frontend | React 19 + TypeScript + Vite 8, TanStack, Tailwind 4, shadcn/ui, ECharts 6 | Estático, rápido, tipos gerados do OpenAPI |
| Backend | Python 3.13 + FastAPI + Pydantic + SQLAlchemy 2.1 | Mesmo idioma do cálculo e do ETL |
| Banco | PostgreSQL | `NUMERIC` para dinheiro, transações, fila e séries num só serviço |
| Tarefas | Procrastinate | Retentativa, agendamento, retomada após desligar o PC |
| Entrega | Docker Compose, exposto só em 127.0.0.1 | Funciona em Windows, macOS e Linux |

    navegador → api (FastAPI + frontend estático) → PostgreSQL ← worker (coleta, cálculo, alertas)
                                                         ↑
                             CVM · BCB · IBGE · cotações · arquivos importados

Monólito modular: `ativos`, `fontes`, `fundamentos`, `analise`, `carteira`, `importacao`, `simulador`, `notificacoes`, `usuarios`. Microserviços não trariam ganho para um usuário.

Decisões centrais:
- Movimentações só recebem inclusão; correção é estorno + novo lançamento, com trilha.
- Todo dado guarda fonte, data de referência, data de coleta e versão do documento.
- Indicadores usam a **data de entrega** à CVM, para o backtest não enxergar o futuro.
- Pontuação com metodologia versionada por setor; indicador não aplicável é excluído e mostrado como tal, nunca vira zero.

## 9. Custos

| Componente | Tecnologia | Custo mensal |
|---|---|---:|
| Frontend / Backend / Banco / Processamento | Itens acima, locais | R$ 0 |
| Dados | CVM, BCB, IBGE, importação manual da B3 | R$ 0 |
| Cotação automática (opcional) | brapi, plano grátis | R$ 0, mas o serviço é freemium |
| IA | Não usada na v1 | R$ 0 |
| Infraestrutura | Seu computador (energia não incluída) | R$ 0 |

## 10. Riscos

| Risco | Tratamento |
|---|---|
| Sem cotação automática oficial e gratuita | Fonte plugável; data e atraso sempre visíveis |
| brapi mudar ou encerrar o plano grátis | Opcional; sistema segue com importação manual |
| Ticker no FCA é preenchido pela companhia | Validação cruzada e correção manual auditada |
| Mudança de layout da CVM | Validação de esquema; carga rejeitada não apaga dados válidos |
| Eventos corporativos sem fonte automática liberada | Importação da planilha B3 ou cadastro manual com conferência |
| Backtest de proventos limitado | Só com COTAHIST importado; proventos com granularidade da CVM, limitação exibida |
| Computador desligado | Coleta pendente roda ao iniciar |

## 11. Dependências externas de configuração

Docker; download manual do COTAHIST (histórico); exportação da Área do Investidor; token da brapi, se aceita.

## Fontes consultadas

- [B3: cotações históricas](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/) · [termos de uso](https://www.b3.com.br/pt_br/termos-de-uso-e-protecao-de-dados/termos-de-uso) · [APIs da Área do Investidor](https://b3.com.br/pt_br/produtos-e-servicos/central-depositaria/canal-com-investidores/integracoes-da-area-do-investidor-apis/)
- [CVM: DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp) · [BCB: Selic/SGS](https://dadosabertos.bcb.gov.br/dataset/11-taxa-de-juros---selic)
- [brapi: planos](https://brapi.dev/pricing.md) · [termos](https://brapi.dev/legal/terms-of-use) · [limites](https://brapi.dev/faq/quais-as-limitacoes)
- [LC 224/2025](https://planalto.gov.br/ccivil_03/leis/lcp/Lcp224.htm) · [Lei 15.270/2025](https://www.planalto.gov.br/CCivil_03/_Ato2023-2026/2025/Lei/L15270.htm) · [PwC sobre a LC 224](https://www.pwc.com.br/pt/thinking-about-taxes/tax-intelligence/2025/tax-intelligence-express-ed42-publicacao-da-lc-n224-25.pdf) · [MP 1.303](https://blog.daycoval.com.br/mp-1303/)
- [Open Investment](https://www.infomoney.com.br/guias/open-investment/)
