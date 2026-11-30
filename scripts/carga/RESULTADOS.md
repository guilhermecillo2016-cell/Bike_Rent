# Resultados da medição (RNF-06 e RNF-07, [C18])

Medição de 30/11/2026 com `python scripts/carga/medir.py --leve`, confirmada
por `python -m pytest -m desempenho` em seguida.

## Condições

- **Máquina:** AMD Ryzen 7 7735HS (8 núcleos, 16 CPUs lógicas), 13,7 GB de RAM,
  Windows 11. Servidor, banco e gerador de carga **no mesmo computador**.
- **Software:** Python 3.14.3, FastAPI 0.141.1, uvicorn 0.52.4 (**1 worker**,
  log de acesso desligado), SQLAlchemy 2.1.9, psycopg 3.3.9, PostgreSQL 18.6
  local (pool padrão: 5 conexões + 10 de estouro), Locust 2.47.0
  (`FastHttpUser`, 1 processo).
- **Dados:** 10 estações, 100 bicicletas (60 dos ciclistas + 40 sempre
  disponíveis), 60 ciclistas com cartão de crédito. Criados pela API antes da
  medição (fora do tempo medido).
- **Carga:** 60 usuários simulados a 2 tarefas/s cada (meta de ~120 req/s),
  por 60 s. Referência leve: 5 usuários. Mistura por usuário: estações (peso 5),
  validar QR (3), corrida ativa (1), iniciar/encerrar corrida (1). A trava IoT é
  o simulador, que abre na hora.

## Com carga (60 usuários, 60 s)

| | Memória | PostgreSQL |
|---|---:|---:|
| **Vazão total (mistura)** | **126,7 req/s** | **126,5 req/s** |
| Requisições / erros | 7355 / 0 (0,00%) | 7488 / 0 (0,00%) |
| Total p50 / p95 / p99 | 43 / 55 / 62 ms | 150 / 240 / 290 ms |
| `POST /webclient/qr/validar` p50 / p95 / p99 | 47 / **59** / 64 ms | 180 / **230** / 270 ms |
| `POST /webclient/locacoes` (início) p50 / p95 / p99 | 6 / **10** / 21 ms | 73 / **160** / 200 ms |
| `GET /webclient/estacoes` p50 / p95 / p99 | 40 / 52 / 59 ms | 120 / 200 / 240 ms |
| `GET /webclient/locacoes/ativa` p50 / p95 / p99 | 43 / 54 / 61 ms | 180 / 240 / 260 ms |
| `POST /webclient/locacoes/encerrar` p50 / p95 / p99 | 47 / 61 / 64 ms | 250 / 340 / 380 ms |
| **RNF-06** (p95 < 500 ms) | atingido | atingido |
| **RNF-07** (≥ 100 req/s, sem erro) | atingido | atingido |

Segunda rodada (`pytest -m desempenho`): memória 127,4 req/s (p95 total 57 ms),
PostgreSQL 126,5 req/s (p95 total 260 ms), 0 erros nas duas.

## Referência leve (5 usuários, ~10 req/s)

| | Memória | PostgreSQL |
|---|---:|---:|
| Total p50 / p95 / p99 | 5 / 7 / 7 ms | 9 / 24 / 39 ms |
| `POST /webclient/qr/validar` p95 | 7 ms | 13 ms |
| `POST /webclient/locacoes` p95 | 3 ms | 31 ms |

## Análise

- **As metas foram atingidas** nas duas implementações, com folga no RNF-06:
  o maior p95 das rotas do RNF-06 foi 230 ms (QR no PostgreSQL), abaixo de 500 ms.
- **Há degradação com a carga**, que fica dentro das metas: de ~10 para ~127
  req/s, o p95 total sobe de 7 para 55 ms em memória e de 24 para 240 ms no
  PostgreSQL. O servidor já enfileira a 127 req/s.
- **Gargalos prováveis**, para quando a carga crescer:
  1. **1 worker do uvicorn** (um processo, GIL, rotas síncronas no threadpool).
     Mais workers só servem no modo PostgreSQL; no modo memória, cada processo
     teria seus próprios dados.
  2. **Consultas por objeto (N+1) no PostgreSQL**: listar estações, ver a
     corrida ativa e encerrar a corrida carregam objeto por objeto, pelo mapa de
     identidade, com várias consultas por requisição. É por isso que o
     PostgreSQL fica ~4x mais lento que a memória nessas rotas.
  3. **Pool de conexões** (5 + 10): suficiente com 1 worker. Com mais workers,
     multiplica por processo; ajustar `DB_POOL_TAMANHO`/`DB_POOL_ESTOURO`
     junto com o `max_connections` do PostgreSQL.
- **Índices:** os da [B19] e da [A19] cobrem as buscas desta mistura
  (corrida ativa por usuário, QR único, bicicleta por estação). Nenhum índice
  novo foi necessário.

## Erro de medição corrigido (registro)

As duas primeiras rodadas mediram ~70–76 req/s. A causa não era o sistema: a
preparação dos dados (cadastro e login de 60 ciclistas, ~24 s por causa do
bcrypt) rodava dentro do cronômetro de 60 s do Locust, então a carga real durava
~36 s, mas a vazão era dividida por 60. A preparação passou para `dados.py`,
antes da medição; o cenário (usuários, ritmo, duração e mistura) não mudou. O
log de acesso do uvicorn já estava desligado em todas as rodadas.
