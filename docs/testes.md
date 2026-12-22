# Testes e critérios de aceitação

## Rodar

Os testes usam bancos descartáveis (`lastro_test_*` e `lastro_e2e`), nunca o seu. O endereço do PostgreSQL vem de `LASTRO_TEST_DATABASE_URL` e `LASTRO_E2E_DATABASE_URL`.

Servidor, em `backend/`:

```bash
uv run pytest -m "not perf" -n auto
```

Desempenho:

```bash
uv run pytest -m perf -s
```

Interface, em `frontend/`:

```bash
npm test && npm run build && npm run e2e
```

## Resultado em 22/12/2026

| Conjunto | Resultado | O que cobre |
|---|---|---|
| Servidor | 241 passam | Cálculo, coleta, importação, API, fila, segurança |
| Desempenho | 2 passam | Limites abaixo |
| Interface, unidade | 26 passam | Formatação e leitura de números |
| Interface, ponta a ponta | 17 passam | Do primeiro acesso à saída, com API, worker e banco reais |
| Acessibilidade | 0 falhas | axe, WCAG 2.2 AA, 17 telas em claro e escuro |
| API com entradas geradas | 0 erros 500 | 46 operações, cerca de 3.300 requisições (incluídas nos 241) |
| Tipos e estilo | Limpos | mypy, ruff, tsc, eslint |
| Vulnerabilidades | npm: 0. Python: 1 aceita | Pillow, CVE-2026-137940, sem correção publicada. Só afeta quem usa `ImageMath`; o Lastro só extrai texto de PDF |

| Medida | Tempo | Limite |
|---|---|---|
| Posições com 5 mil operações e 10 anos de preço | 0,5 s | 1,5 s |
| Histórico diário de 10 anos | 1,3 s | 6 s |
| Arquivo COTAHIST de 200 mil linhas | 2,9 s | 40 s |
| Recalcular 1.193 análises reais | 4,8 s | sem limite definido |

### Referências independentes

- Lucro de 12 meses da Petrobras em 09/2026: R$ 140.692 milhões, refeito a partir dos balanços publicados.
- TIR conferida com valor de planilha.
- Simulador conferido com a fórmula fechada de anuidade antecipada.
- Livro testado com sequências aleatórias de operações: vender tudo devolve exatamente o lucro total.
- IPCA do Banco Central conferido mês a mês com o do IBGE: 143 meses iguais.

### Vieses no teste histórico

- **Informação futura:** apagar tudo que foi entregue depois da decisão não altera a escolha.
- **Sobrevivência:** ativo que sai da bolsa vira caixa e é informado.
- **Custos:** cobrados a cada troca, com execução no pregão seguinte.

Ainda **não foi executado com o histórico real da B3**, que depende do seu download. Não há, portanto, evidência de que a nota escolha bem.

### Pilha em contêiner

Feito à mão: subir do zero, criar acesso, registrar operação, copiar, alterar, recusar restauração com banco em uso, recusar arquivo truncado, restaurar, conferir; matar o worker no meio da carga e ver a retomada.

## Critérios de aceitação

| # | Critério | Situação | Evidência |
|---|---|---|---|
| 1 | A aplicação inicia | Atendido | Pilha completa em contêineres |
| 2 | Cadastrar e acessar a carteira | Atendido | Ponta a ponta |
| 3 | Operações persistidas | Atendido | Ponta a ponta e restauração de backup |
| 4 | Indicadores corretos | Atendido | Cálculo manual e balanço real |
| 5 | Integrações de verdade | Atendido em parte | CVM, Banco Central, IBGE e brapi sem token funcionaram com dados reais; o Banco Central só completou após várias tentativas, por instabilidade dele. Planilhas da B3, notas e COTAHIST só foram testados com arquivos sintéticos |
| 6 | Identifica dado desatualizado | Atendido | Testes de análise e de carteira |
| 7 | Painel com dados reais | Atendido | Painel lê a API; nada fixo na tela |
| 8 | Simuladores verificáveis | Atendido | Fórmula fechada |
| 9 | Testes executados | Atendido | Esta página |
| 10 | Documentação | Atendido | `docs/` |
| 11 | Nada essencial simulado | Atendido | Falta de dado aparece como falta |
| 12 | Instruções de implantação | Atendido | `README.md` e `docs/operacao.md` |
