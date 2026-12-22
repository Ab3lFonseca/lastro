# Limitações e custos

## Ainda não validado

- **Planilhas da B3, nota de corretagem e COTAHIST:** os leitores seguem o layout público e foram testados com arquivos sintéticos, não com arquivos reais. A conferência antes de gravar existe também por isso. Confira a primeira importação linha a linha.
- **Token da brapi:** só foi exercitado o acesso sem token (4 ações).
- **Windows e macOS:** a pilha foi testada em Linux.

## Dados

- **Proventos por data não têm fonte gratuita oficial.** Proventos de empresas vêm do total anual ou trimestral do balanço. Os que você recebeu vêm da sua planilha ou digitação; os previstos, da planilha de proventos provisionados.
- Sem preço não há nota, só uma nota parcial de fundamentos.
- Ativos listados: a partir de 2018. Balanços: a partir de 2016.
- Bancos sem Basileia e inadimplência; seguradoras sem sinistralidade; FIIs sem vacância, contratos nem risco de crédito.
- Setores vêm do cadastro da CVM. O sistema agrupa em 8 metodologias; o que não se encaixa usa a geral, com aviso.
- Units com composição não informada à CVM ficam sem múltiplos de preço.
- O Banco Central sai do ar com frequência. Sem CDI, a comparação omite a linha e avisa.

## Cálculo

- As curvas da nota são premissas declaradas, não estimativas estatísticas. A nota não mede chance de ganho.
- Backtest: a estratégia não inclui proventos (não há datas), enquanto o BOVA11 os reinveste. A comparação tende a **desfavorecer** a estratégia. As curvas foram definidas em 2026, viés que nenhum teste elimina.
- Simulador: três cenários de taxa constante não reproduzem a volatilidade real.
- Imposto no simulador é uma alíquota média informada por você.

## Fora desta versão

Renda fixa e Tesouro Direto, cálculo de DARF, leitura do informe de rendimentos em PDF, opções, vendas a descoberto, ativos no exterior, conexão direta com a B3 ou corretoras (não há acesso gratuito para pessoa física), aplicativo de celular e aviso por e-mail.

## Custo mensal

| Componente | Solução | Custo obrigatório | Observação |
|---|---|---|---|
| Frontend | React, servido localmente | R$ 0 | Código aberto |
| Backend | FastAPI | R$ 0 | Código aberto |
| Banco | PostgreSQL | R$ 0 | Código aberto |
| Processamento | Procrastinate, no seu computador | R$ 0 | Só trabalha com o computador ligado |
| Dados | CVM, BCB, IBGE, brapi gratuita, arquivos da B3 | R$ 0 | brapi: 1.000 consultas/mês; o sistema para em 950. Mais do que isso exigiria plano pago, que é opcional |
| IA | Não usa | R$ 0 | |
| Infraestrutura | Seu computador, com Docker | R$ 0 em serviços | Eletricidade e internet são suas e não estão nesta conta |

Nenhum serviço usado pede cartão. O Docker Desktop é gratuito para uso pessoal; em empresas grandes, não.
