# API

Base: `http://localhost:8000/api`. O esquema completo, em OpenAPI, está em `/api/openapi.json`.

- Fora `/health` e `/auth/*`, toda rota exige sessão (cookie `lastro_session`).
- Toda escrita exige o cabeçalho `x-lastro: 1` e, se houver `Origin`, a mesma origem.
- Valores monetários vão e voltam como texto decimal (`"39.50"`), para não perder centavos.
- Datas em ISO 8601.

| Código | Significado |
|---|---|
| 202 | Aceito e enfileirado; acompanhe em `/sources` ou no próprio recurso |
| 400 | Arquivo, regra ou endereço recusado |
| 401 | Sem sessão |
| 403 | Escrita vinda de outra origem ou sem o cabeçalho |
| 409 | Dado oficial ou vinculado, que não se edita diretamente |
| 413 | Arquivo grande demais |
| 422 | Entrada inválida ou regra violada; `detail` explica |
| 429 | Tentativas demais |

## Acesso

- `GET /auth/status`: se há acesso criado e sessão aberta
- `POST /auth/setup`: cria o único acesso
- `POST /auth/login`, `/auth/logout`, `/auth/password`
- `PUT /settings`: tema, aporte e meta

## Carteira

- `GET /portfolio`: posições e totais
- `GET /portfolio/history`: patrimônio, capital, rentabilidade e referências
- `GET /portfolio/income`: proventos recebidos e previstos
- `GET, POST /movements`
- `POST /movements/{id}/reverse`: estorno com motivo
- `GET /movements/export`: CSV

## Importação

- `POST /imports`: lê o arquivo, sem gravar na carteira
- `GET /imports`, `/imports/{id}`, `/imports/template`
- `PATCH /imports/{id}/items/{item}`: corrige ou exclui uma linha
- `POST /imports/{id}/commit`, `/discard`

## Ativos e análise

- `GET /assets`: busca, filtro e ordem
- `GET /assets/{ticker}`, `/prices`, `/fundamentals`
- `PATCH /assets/{ticker}`: edita um ativo cadastrado por você
- `POST /assets/{ticker}/events`, `DELETE …/events/{data}`: desdobramentos
- `POST /assets/{ticker}/price`: preço digitado
- `POST /assets/{ticker}/refresh`: pede cotação
- `GET /compare?tickers=A,B`
- `GET /watch`, `PUT, DELETE /watch/{ticker}`
- `GET /analyses`: histórico de notas
- `GET /methodology`

## Planejamento

- `POST /opportunities`: distribuição do aporte
- `GET /simulations/defaults`, `POST /simulations/run`
- `GET, POST /simulations`, `GET, DELETE /simulations/{id}`
- `POST /backtests`: roda no worker

## Sistema

- `GET, POST /alerts`, `PATCH, DELETE /alerts/{id}`
- `GET /notifications`, `POST /notifications/read`
- `GET /sources`, `POST /sources/sync`
- `GET /audit`
- `GET /health`
