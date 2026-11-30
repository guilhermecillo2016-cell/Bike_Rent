"""
tests/test_desempenho.py
--------------------------
[C18] RNF-06 e RNF-07 contra o servidor real (uvicorn), nas duas
implementações, com o cenário de scripts/carga/ (60 ciclistas, 2 tarefas/s
cada, 60 s, mistura de estações, QR, corrida ativa e início/fim de corrida).

DESLIGADO POR PADRÃO (marcador `desempenho`, ver pytest.ini): leva alguns
minutos e depende da máquina. Rodar com:

    python -m pytest -m desempenho

Precisa das dependências de desenvolvimento (pip install -r requirements-dev.txt).
O modo PostgreSQL usa o banco bike_rent_test e é ignorado sem DATABASE_URL.
"""

import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.desempenho

PASTA_CARGA = Path(__file__).resolve().parent.parent / "scripts" / "carga"


@pytest.fixture(scope="module")
def carga():
    pytest.importorskip("locust", reason="pip install -r requirements-dev.txt")
    sys.path.insert(0, str(PASTA_CARGA))
    import medir

    return medir


@pytest.mark.parametrize("persistencia", ["memoria", "postgres"])
def test_rnf06_e_rnf07(carga, persistencia):
    if persistencia == "postgres" and not os.getenv("DATABASE_URL"):
        pytest.skip("sem DATABASE_URL: modo PostgreSQL ignorado")
    resumo = carga.medir(persistencia, usuarios=60, ritmo=2.0, duracao=60, porta=8001, rotulo="pytest")
    resultado = carga.avaliar(resumo)
    print(carga.tabela(persistencia, "pytest", resumo))
    assert resultado["rnf06_ok"], f"RNF-06: p95 >= 500 ms em {resultado['p95_rnf06']}"
    assert resultado["rnf07_ok"], f"RNF-07: {resultado['rps']:.1f} req/s, {resultado['falhas']} erros"
