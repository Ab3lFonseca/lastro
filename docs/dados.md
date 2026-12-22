# Dados e integrações

## Fontes

| Fonte | O que fornece | Histórico | Frequência | Limite e condição | Acesso |
|---|---|---|---|---|---|
| CVM, dados abertos | Balanços (DFP, ITR), cadastro, ativos listados (FCA), informes de FII, comunicados (IPE) | 2016 (ativos listados: 2018) | Diária ou semanal, conforme o arquivo | 10 s entre arquivos, pedido no `robots.txt` do site. Licença ODbL | Automático, sem conta |
| Banco Central, SGS | CDI (12), dólar PTAX (1), IPCA (433) | 2015 | Diária ou mensal | Sem cota publicada; oscila com frequência | Automático, sem conta |
| IBGE | IPCA, para conferir o do Banco Central | 2015 | Mensal | Sem cota publicada | Automático, sem conta |
| brapi | Cotação e últimos 3 meses | Curto | Atraso informado pela fonte | 1.000 consultas/mês no plano gratuito; o sistema para em 950 | Automático; token opcional |
| B3, COTAHIST | Preço de fechamento de todos os ativos | Por arquivo anual | Quando você importar | Coleta automática proibida pelo site | Manual |
| B3, Área do Investidor | Suas operações e proventos | O que você exportar | Quando você importar | Pessoal | Manual |

O CPF não é usado em nenhuma integração. Open Finance e API da B3 exigem ser instituição autorizada ou ter contrato; por isso a entrada é por arquivo. O detalhe da pesquisa está em [etapa-zero-pesquisa.md](etapa-zero-pesquisa.md).

Os recortes em `backend/tests/fixtures` são dados abertos da CVM ([dados.cvm.gov.br](https://dados.cvm.gov.br)), sob a [Open Database License](https://opendatacommons.org/licenses/odbl/).

## Regras de coleta

- Resposta truncada, vazia, de outro formato ou página de erro é recusada, e o dado anterior fica.
- Cada execução grava fonte, parte, situação, horário, quantidade e motivo da falha.
- Até 4 tentativas, com espera crescente; `Retry-After` é respeitado.
- Preço de fonte oficial tem prioridade: B3, depois brapi, depois digitado.
- A barra do dia na brapi só vira fechamento depois das 18h30.

## Modelo

| Tabela | Conteúdo |
|---|---|
| `app_user`, `login_session`, `login_failure` | Acesso único, sessões (só o hash) e tentativas |
| `audit_log` | Quem fez o quê e quando |
| `company`, `asset` | Companhias e ativos, com período de listagem |
| `filing`, `fact` | Cada entrega à CVM, com versão e data de recebimento; valores normalizados com a conta de origem |
| `fund_month` | Informe mensal de FII |
| `notice` | Fatos relevantes e comunicados, com link |
| `macro_point` | CDI, IPCA e dólar |
| `price`, `quote`, `price_event` | Fechamento bruto por fonte, última cotação e desdobramentos |
| `source_run`, `api_usage` | Histórico de coletas e consumo da cota |
| `import_batch`, `import_item` | Arquivo importado e cada linha, antes e depois da conferência |
| `movement` | Livro de operações. Só aceita inclusão |
| `upcoming_income` | Provento anunciado, separado do recebido |
| `watch`, `analysis` | Ativos acompanhados e notas por período e versão |
| `simulation` | Simulações e testes históricos |
| `alert_rule`, `notification` | Regras e avisos |

O preço é guardado bruto. O ajuste por desdobramento é feito na leitura, a partir de `price_event`, para que um evento cadastrado depois corrija todo o histórico.

## Correção no livro

Não se edita nem apaga movimentação. O estorno é um lançamento `REVERSAL` que aponta para o original, com motivo; os dois continuam visíveis. O banco recusa `UPDATE` e `DELETE` em `movement` por gatilho.

## Duplicidade

O arquivo é reconhecido pelo hash. Cada linha é comparada com o que já existe no livro, contando repetições: duas compras iguais no mesmo dia são aceitas, e o mesmo arquivo de novo não duplica. Você pode forçar uma linha na conferência.
