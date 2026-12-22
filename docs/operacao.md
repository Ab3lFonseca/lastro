# Operação

Rode os comandos na pasta do projeto.

## Dia a dia

Ligar:

```bash
docker compose up -d
```

Desligar, mantendo os dados:

```bash
docker compose down
```

**Nunca use `docker compose down -v`:** o `-v` apaga o banco.

Atualizar depois de trocar o código (faça um backup antes):

```bash
docker compose up -d --build
```

## Backup

Uma cópia por dia vai para `backups/`, com as 14 mais recentes. Elas ficam **no mesmo disco e sem criptografia**: copie a pasta de tempos em tempos para outro lugar seguro.

Copiar agora (cópias manuais nunca são apagadas pelo sistema):

```bash
docker compose run --rm backup agora
```

Listar:

```bash
docker compose run --rm backup listar
```

### Restaurar

1. Pare quem usa o banco:

```bash
docker compose stop api worker backup
```

2. Restaure, trocando o nome pelo do arquivo:

```bash
docker compose run --rm backup restaurar auto-20261222-121149.dump
```

3. Ligue e confira:

```bash
docker compose up -d
```

```bash
docker compose exec api lastro verify
```

O arquivo é restaurado à parte e só depois troca de lugar com o banco atual. Se estiver corrompido, nada muda. O estado anterior fica em `antes-de-restaurar-*.dump`.

Para mudar de computador, leve o projeto, o `.env` e a cópia; ligue uma vez no novo e siga os passos acima.

## Manutenção

| Preciso de | Comando |
|---|---|
| Nova senha de acesso | `docker compose exec api lastro reset-password` |
| Forçar atualização completa | `docker compose stop worker`, depois `docker compose run --rm worker sync --full`, depois `docker compose up -d` |
| Recalcular as notas | `docker compose exec worker lastro analyze` |
| Conferir a consistência | `docker compose exec api lastro verify` |
| Ver o que o worker fez | `docker compose logs worker --tail 50` |

Trocar a senha do banco depois da primeira execução: rode o comando abaixo, depois atualize o `.env` e use `docker compose up -d`.

```bash
docker compose exec db psql -U lastro -c "\password"
```

## Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| `defina LASTRO_DB_PASSWORD` | Falta o `.env`. Copie de `.env.example` |
| Porta 8000 ocupada | Defina `LASTRO_PORT=8010` no `.env` |
| `password authentication failed` | A senha do `.env` mudou depois da criação do banco. Volte a antiga ou siga a troca acima |
| Ativo sem nota | Falta preço. Importe o COTAHIST do ano ou configure o token da brapi |
| Banco Central com falha | O serviço oscila com frequência. O Lastro tenta a cada 2 horas e mantém o que já tem |
| Preço despencou ou saltou sem motivo | Desdobramento não cadastrado. Na página do ativo, use **Eventos de preço** |
| Cotação velha | A data aparece ao lado do preço. Veja a cota da brapi em **Fontes de dados** |

## Implantação

Este projeto foi feito para um computador pessoal. Expor à internet não é suportado: exigiria HTTPS, `LASTRO_COOKIE_SECURE=true`, `LASTRO_ALLOWED_HOSTS` e segundo fator, que não existe. Para usar no celular, prefira uma VPN pessoal até o computador, também com HTTPS à frente.
