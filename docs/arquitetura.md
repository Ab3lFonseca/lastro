# Arquitetura

```
navegador ──127.0.0.1:8000──> api (FastAPI + interface estática)
                                │
                                ├── PostgreSQL 18 (dados, fila e agenda)
                                │
CVM, BCB, IBGE, brapi <──────  worker (coleta, análise, alertas, backtest)
                                │
                             backup (cópia diária em ./backups)
```

Um programa só, em dois processos: a API responde às telas; o worker faz o que demora. Os dois usam o mesmo código e o mesmo banco.

| Pasta | Responsabilidade |
|---|---|
| `backend/lastro/domain` | Cálculo puro: livro, retornos, indicadores, nota, simulador, alocação, backtest. Sem banco nem rede |
| `backend/lastro/sources` | Leitura de CVM, BCB, IBGE e brapi |
| `backend/lastro/importing` | Leitura de planilhas da B3, notas Sinacor, CSV e COTAHIST |
| `backend/lastro/services` | Junta domínio e banco: carteira, coleta, análise, alertas, acesso |
| `backend/lastro/api` | Rotas, validação e proteção HTTP |
| `backend/lastro/worker.py` | Fila, agenda e retomada |
| `frontend/src/pages` | Uma tela por arquivo |

## Decisões

| Decisão | Motivo | O que se perde |
|---|---|---|
| Monólito com worker | Uma pessoa, uma máquina. Serviços separados só trariam operação | Escala horizontal, que não é necessária |
| PostgreSQL também como fila (Procrastinate) | Dispensa Redis; tarefa e dado ficam na mesma transação e no mesmo backup | Vazão alta de fila |
| `Decimal` para dinheiro | Ponto flutuante erra centavos | Um pouco de velocidade |
| Livro imutável, posição sempre recalculada | O histórico não se perde e a posição não diverge das operações. Gatilho no banco recusa `UPDATE` e `DELETE` | Recalcular a cada consulta: 0,6 s com 5 mil operações |
| Fatos do balanço guardados por versão e data de recebimento | Permite saber o que era público em cada data | Mais espaço |
| Interface estática servida pela API | Uma origem só, sem CORS nem servidor Node | Renderização no servidor, inútil aqui |
| Sem IA generativa | Conta financeira precisa ser determinística e auditável | Textos explicativos sob medida |

## Atualizações automáticas

| Quando | O quê |
|---|---|
| 7h20, todo dia | Arquivos da CVM que mudaram, indicadores, análises, alertas |
| 18h50, dias úteis | Fechamento, análises, alertas |
| De hora em hora no pregão | Cotação, só se a cota mensal da brapi permitir |
| A cada 2 horas | CDI, IPCA e dólar, só quando estiverem falhando |
| Ao ligar | O que a agenda perdeu com o computador desligado |

- Arquivo inalterado não é baixado de novo (ETag).
- Falha de uma fonte não apaga o que já existe nem interrompe as outras. Fica registrada em **Fontes de dados**.
- Tarefa interrompida por desligamento volta à fila ao religar, até 5 vezes.
- Só um worker funciona por banco.

## Segurança

| Risco | Proteção |
|---|---|
| Acesso pela rede | A porta só abre em `127.0.0.1`; o banco não publica porta |
| Senha | Argon2id, mínimo de 12 caracteres, bloqueio de 15 minutos após 5 erros |
| Sessão | Cookie `HttpOnly` e `SameSite=Strict`; o banco guarda só o hash; troca de senha encerra as demais |
| Outro site usando sua sessão | Conferência de origem e cabeçalho próprio em toda escrita |
| DNS rebinding | Só responde por `localhost` e `127.0.0.1` |
| Script injetado | CSP sem script externo; React escapa o conteúdo |
| Arquivo malicioso | Limites de tamanho e de expansão, conferência antes de gravar |
| Contêiner comprometido | Usuário sem privilégio, sistema de arquivos somente leitura, sem capacidades |
| Rastro | Tabela de auditoria para acesso, operações e importações |

O Lastro não pede CPF, senha de corretora, gov.br nem código de autenticação. Dados da carteira não saem do computador; a brapi recebe apenas os códigos dos ativos consultados.

**Não coberto:** quem já entrou na sua conta do computador lê o banco, os backups e o `.env`. Use a criptografia de disco do sistema (BitLocker, FileVault ou LUKS).
