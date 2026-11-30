# Medição de desempenho (RNF-06 e RNF-07, [C18])

Carga realista contra o servidor real (uvicorn), nas duas implementações
(`PERSISTENCIA=memoria` e `PERSISTENCIA=postgres`), com o Locust.

- **RNF-06:** `POST /webclient/qr/validar` e o início de corrida
  (`POST /webclient/locacoes`) com p95 abaixo de 500 ms.
- **RNF-07:** pelo menos 100 req/s na mistura (estações, QR, corrida ativa,
  início e fim de corrida), sem erro.

## Como rodar

```bash
pip install -r requirements-dev.txt          # Locust, só para desenvolvimento
python scripts/carga/medir.py --leve         # memória e PostgreSQL, 60 s cada
```

Ou pela suíte (desligado por padrão):

```bash
python -m pytest -m desempenho
```

- O modo PostgreSQL usa o banco **bike_rent_test** (mesma conexão do `.env`):
  aplica as migrações e esvazia as tabelas antes de subir. O `bike_rent` nunca
  recebe dados de carga.
- Opções de `medir.py`: `--persistencia memoria|postgres|ambas`,
  `--usuarios 60`, `--ritmo 2` (tarefas/s por usuário), `--duracao 60`,
  `--leve` (rodada de referência com 5 usuários).
- Saída: a tabela por rota (requisições, erros, req/s, p50, p95, p99) e o
  veredito de cada RNF. Os CSVs do Locust ficam em `scripts/carga/resultados/`
  (fora do git).

## Arquivos

| Arquivo | O que faz |
|---|---|
| `servidor.py` | Sobe o uvicorn (1 worker, sem log de acesso) no modo pedido |
| `dados.py` | Cria pela API, antes da medição, estações, bicicletas e ciclistas com cartão já logados |
| `locustfile.py` | Os ciclistas simulados e a mistura de rotas |
| `medir.py` | Orquestra: servidor → dados → Locust → tabela e veredito |

A preparação dos dados fica **fora** do tempo medido: cadastro e login usam
bcrypt (lento de propósito) e levam ~25 s para 60 ciclistas.

Resultados medidos: [RESULTADOS.md](RESULTADOS.md).
