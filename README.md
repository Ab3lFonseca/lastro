# Lastro

Análise de investimentos e renda passiva no mercado brasileiro. Roda no seu computador, com dados oficiais e sem custo obrigatório de software ou serviço.

O Lastro calcula e compara. Não recomenda, não prevê e não envia ordens.

## Começar

Precisa só do [Docker](https://docs.docker.com/get-docker/) com Compose, uns 5 GB livres em disco e internet. O Docker Desktop é gratuito para uso pessoal; no Linux, o Docker Engine é livre.

1. Copie `.env.example` para `.env`.
2. No `.env`, preencha `LASTRO_DB_PASSWORD` com letras e números aleatórios. É a senha interna do banco, não a sua.
3. Na pasta do projeto:

```bash
docker compose up -d --build
```

4. Abra <http://localhost:8000> e crie seu acesso.

A primeira carga da CVM leva cerca de 10 minutos, porque respeita o intervalo de 10 segundos entre arquivos que o site pede. A tela **Fontes de dados** mostra o andamento, e você já pode cadastrar operações enquanto isso.

## Completar os dados

| O que | Como | Sem isso |
|---|---|---|
| Suas operações | Importe as planilhas da Área do Investidor da B3, notas em PDF ou CSV, ou digite | Carteira vazia |
| Preços de todos os ativos | Baixe o arquivo anual em [Cotações históricas](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/) da B3 e importe o `.zip` | Só 4 ações têm preço, e só elas recebem nota |
| Cotação automática | Conta grátis na [brapi](https://brapi.dev); token em `LASTRO_BRAPI_TOKEN` | Automática só para PETR4, VALE3, MGLU3 e ITUB4 |

A B3 proíbe coleta automática no site dela, por isso o download é seu. O Lastro se recusa a acessar esses endereços.

## Documentação

- [Arquitetura e decisões](docs/arquitetura.md)
- [Operação: atualizar, backup, restauração, problemas comuns](docs/operacao.md)
- [Dados, integrações e modelo](docs/dados.md)
- [Metodologia de cada indicador](docs/metodologia.md)
- [API](docs/api.md)
- [Testes, resultados e critérios de aceitação](docs/testes.md)
- [Limitações e custos](docs/limitacoes-e-custos.md)
- [Pesquisa que embasou o projeto](docs/etapa-zero-pesquisa.md)

## Desenvolver

Requer Python 3.13 com [uv](https://docs.astral.sh/uv/), Node 22 e um PostgreSQL local com um papel `lastro` que possa criar bancos.

```bash
cd backend && uv sync && uv run lastro migrate && uv run lastro serve
```

```bash
cd frontend && npm ci && npm run dev
```

Comandos de teste em [docs/testes.md](docs/testes.md).
