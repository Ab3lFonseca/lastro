# Lastro: especificação

Status: desenho aprovado em 22/12/2026 (cotações: manual + brapi opcional).

## Intenção
Ferramenta pessoal e local para acompanhar carteira, analisar ativos brasileiros com metodologia explícita e simular renda passiva. Apoio à decisão; nunca executa ordens nem promete rentabilidade.

## Metas
- Rodar inteira no computador do usuário com `docker compose up`, custo obrigatório zero.
- Todo número mostra fonte, data de referência e metodologia.
- Continuar útil com qualquer fonte fora do ar.

## Fora do escopo da v1
Renda fixa e Tesouro, opções/termo/aluguel, IA generativa, apuração de DARF, informe de rendimentos em PDF (sem amostra para validar), notícias de imprensa (só comunicados oficiais da CVM).

## O que faria o projeto falhar
Número inventado, dado velho apresentado como atual, indicador inaplicável tratado como zero, provento previsto somado ao recebido, coleta automatizada na B3, movimentação alterada sem rastro.

## Abordagens consideradas
1. **Monólito modular + PostgreSQL + worker (escolhida):** um banco, uma imagem, fila durável no próprio banco.
2. Desktop com SQLite: instalação mais simples, mas sem `NUMERIC` nativo e com concorrência de escrita fraca entre coleta e uso.
3. Serviços separados + Redis + Timescale: três serviços a mais para ~1 milhão de linhas e um usuário.

Cotações: importação manual do COTAHIST + brapi grátis opcional (escolha do usuário). O sistema funciona sem token.

## Regras de domínio
- Dinheiro e quantidade: `NUMERIC`/`Decimal`. `float` só em estatística (volatilidade, regressão).
- Movimentação é imutável por gatilho no banco. Correção = estorno + novo lançamento, com motivo.
- Preço médio: compra soma custos; venda não altera o médio; desdobro/grupamento mantém o custo; bonificação soma o custo unitário informado; amortização reduz o custo.
- Venda a descoberto é recusada.
- Provento recebido vem do livro; previsto fica em outra tabela e nunca entra no resultado.
- Rentabilidade: TWR (comparável a benchmark) e TIR (experiência do investidor), rotuladas.
- Dado desatualizado: cotação > 4 dias corridos; balanço > 200 dias; informe de FII > 75 dias; CDI > 7 dias; IPCA > 60 dias.

## Motor analítico (metodologia `2026.1`)
- LTM = último anual + acumulado do ano − acumulado do ano anterior.
- Setores: geral, bancos, seguradoras, energia, saneamento, commodities, varejo, FII. O setor vem do cadastro da CVM.
- Dimensões: qualidade, consistência, proventos, valuation, risco, liquidez, crescimento. Cada indicador tem curva de pontos por setor e peso; a tela mostra a contribuição.
- Não aplicável ≠ ausente. O primeiro sai da conta; o segundo reduz a cobertura. Cobertura < 50% não gera nota geral.
- Três medidas separadas: qualidade dos dados (cobertura e idade), confiança metodológica (regras declaradas) e risco financeiro.
- Armadilhas de dividendos: preço caiu > 30% em 12 meses com DY alto; payout > 100%; proventos acima do fluxo de caixa livre; pagamento muito acima da mediana histórica; lucro em queda.
- As curvas são premissas do autor do sistema, não verdades estatísticas; a tela diz isso.

## Simulador
Mensal, em `Decimal`. Entradas: patrimônio, aporte, crescimento do aporte, prazo, retorno de preço, rendimento de proventos, convergência do rendimento a uma taxa de longo prazo, reinvestimento, inflação, custos, imposto efetivo sobre proventos. Saídas nominais e reais nos três cenários, com as premissas ao lado.

## Importação
CSV próprio; as quatro planilhas da B3; COTAHIST; nota SINACOR em PDF. Sempre: leitura → conferência → confirmação. Identidade da linha = hash do conteúdo + contador de ocorrência. Layouts da B3 vieram de projetos abertos, não de arquivo real do usuário: a limitação aparece na documentação.

## Segurança
Usuário único criado no primeiro acesso; Argon2id; sessão opaca em cookie HttpOnly/SameSite=Strict com hash no banco; verificação de origem em escrita; limite de tentativas; serviço exposto só em 127.0.0.1; token da brapi por variável de ambiente, nunca enviado ao navegador; auditoria; backup com restauração testada.

## Coleta
CVM com 10 s entre requisições, `ETag`/`Last-Modified`, download para arquivo temporário e carga transacional. brapi com contador mensal persistido e parada em 950 de 1.000 chamadas. Falha nunca apaga dado válido. Pendências rodam quando o computador volta a ligar.
