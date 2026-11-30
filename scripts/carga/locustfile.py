"""
scripts/carga/locustfile.py
-----------------------------
Carga realista contra o servidor real ([C18], RNF-06 e RNF-07).

Os dados (estações, bicicletas, ciclistas com cartão já logados) são criados
ANTES da medição por dados.py, e lidos aqui do arquivo em CARGA_DADOS. Sem esse
arquivo, são criados no início do teste (uso manual; aí o tempo de preparo
entra no cronômetro do Locust).

Cada usuário simulado é um ciclista com a sua bicicleta e faz, a um ritmo fixo
(CARGA_RPS_POR_USUARIO tarefas por segundo), a mistura da issue:
- consultar estações (GET /webclient/estacoes)            peso 5
- validar o QR de uma bicicleta (POST /webclient/qr/validar) peso 3
- ver a corrida ativa (GET /webclient/locacoes/ativa)      peso 1
- iniciar a corrida (valida o QR e POST /webclient/locacoes) ou encerrá-la
  (POST /webclient/locacoes/encerrar), alternando           peso 1

Respostas esperadas pela regra de negócio (404 em "corrida ativa" quando não
há corrida) não contam como erro.

Rodar à mão (com o servidor de scripts/carga/servidor.py no ar):
    python scripts/carga/dados.py -H http://127.0.0.1:8001 -o scripts/carga/resultados/dados.json
    CARGA_DADOS=scripts/carga/resultados/dados.json locust -f scripts/carga/locustfile.py         --headless -H http://127.0.0.1:8001 -u 60 -r 60 -t 60s
"""

import itertools
import json
import os
import random
import sys
from pathlib import Path

from locust import FastHttpUser, constant_throughput, events, task

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dados  # noqa: E402

RITMO = float(os.getenv("CARGA_RPS_POR_USUARIO", "2"))

CICLISTAS: list[dict] = []
QR_EXTRAS: list[str] = []
_proximo = itertools.count()


@events.test_start.add_listener
def carregar_dados(environment, **_kwargs):
    """Lê os dados preparados (CARGA_DADOS) ou, sem eles, prepara agora."""
    if CICLISTAS:
        return
    arquivo = os.getenv("CARGA_DADOS")
    preparados = (
        json.loads(Path(arquivo).read_text(encoding="utf-8")) if arquivo
        else dados.preparar(environment.host)
    )
    CICLISTAS.extend(preparados["ciclistas"])
    QR_EXTRAS.extend(preparados["qr_extras"])


class Ciclista(FastHttpUser):
    """FastHttpUser (cliente geventhttpclient): gera muito mais req/s por
    processo que o HttpUser, para o gerador não limitar a medição."""

    wait_time = constant_throughput(RITMO)

    def on_start(self):
        self.dados = CICLISTAS[next(_proximo) % len(CICLISTAS)]
        self.auth = self.dados["auth"]
        self.em_corrida = False

    @task(5)
    def estacoes(self):
        self.client.get("/webclient/estacoes", name="GET /webclient/estacoes")

    @task(3)
    def validar_qr(self):
        self.client.post("/webclient/qr/validar", json={"qr_code": random.choice(QR_EXTRAS)},
                         headers=self.auth, name="POST /webclient/qr/validar")

    @task(1)
    def corrida_ativa(self):
        with self.client.get("/webclient/locacoes/ativa", headers=self.auth, catch_response=True,
                             name="GET /webclient/locacoes/ativa") as r:
            esperado = 200 if self.em_corrida else 404
            if r.status_code == esperado:
                r.success()
            else:
                r.failure(f"esperado {esperado}, veio {r.status_code}")

    @task(1)
    def iniciar_ou_encerrar(self):
        if not self.em_corrida:
            self.client.post("/webclient/qr/validar", json={"qr_code": self.dados["qr"]},
                             headers=self.auth, name="POST /webclient/qr/validar")
            r = self.client.post("/webclient/locacoes", json={"qr_code": self.dados["qr"]},
                                 headers=self.auth, name="POST /webclient/locacoes")
            self.em_corrida = r.status_code == 201
        else:
            r = self.client.post("/webclient/locacoes/encerrar", json={"estacao_id": self.dados["estacao_id"]},
                                 headers=self.auth, name="POST /webclient/locacoes/encerrar")
            self.em_corrida = r.status_code != 200
