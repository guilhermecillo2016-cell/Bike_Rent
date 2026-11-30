"""
tests/test_saude_e_seguranca.py
---------------------------------
[B13] GET /health público (RNF-05), token expirado recusado (RNF-08) e aviso
da SECRET_KEY padrão na inicialização.
"""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dominio.usuario import service as usuario_service
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import memoria

RAIZ = Path(__file__).resolve().parent.parent
AVISO = "[AVISO] SECRET_KEY está usando o valor padrão"


@pytest.fixture
def api():
    memoria.usuarios.clear()
    yield TestClient(app)
    memoria.usuarios.clear()


def test_health_responde_200_sem_token(api):
    r = api.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "persistencia": "memoria"}


def test_token_expirado_e_401(api):
    cid = Usuario("Cid", "cid@x.com")
    cid.definir_senha("123456")
    memoria.usuarios["cid@x.com"] = cid
    valido = usuario_service.create_access_token({"sub": "cid@x.com"})
    expirado = usuario_service.create_access_token({"sub": "cid@x.com"}, expires_delta=timedelta(minutes=-1))

    assert api.get("/webclient/me", headers={"Authorization": f"Bearer {valido}"}).status_code == 200
    r = api.get("/webclient/me", headers={"Authorization": f"Bearer {expirado}"})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def _subir(**ambiente) -> str:
    """Importa o módulo que lê a SECRET_KEY num processo novo e devolve a saída."""
    env = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
    env.update(ambiente)
    r = subprocess.run([sys.executable, "-c", "import dominio.usuario.service"],
                       cwd=RAIZ, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_sem_secret_key_imprime_o_aviso():
    assert AVISO in _subir(PYTHONIOENCODING="utf-8")


def test_com_secret_key_definida_nao_imprime():
    assert AVISO not in _subir(SECRET_KEY="uma-chave-de-teste-bem-longa", PYTHONIOENCODING="utf-8")
