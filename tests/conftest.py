"""
tests/conftest.py
-------------------
- A suíte roda sempre com PERSISTENCIA=memoria (os testes limpam
  `memoria.*`), mesmo que o .env de alguém diga outra coisa.
- Os testes que precisam de PostgreSQL usam o fixture `banco_teste`: o banco
  bike_rent_test, na mesma conexão de DATABASE_URL, já migrado até a última
  revisão do Alembic. Sem DATABASE_URL, esses testes são ignorados (skip).
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

os.environ["PERSISTENCIA"] = "memoria"
load_dotenv()

RAIZ = Path(__file__).resolve().parent.parent
BANCO_DE_TESTE = "bike_rent_test"


def url_de_teste():
    """URL do bike_rent_test, ou skip se não há DATABASE_URL."""
    if not os.getenv("DATABASE_URL"):
        pytest.skip("sem DATABASE_URL: teste de PostgreSQL ignorado")
    from servicos_tecnicos.banco_de_dados.postgres.conexao import url_do_banco

    return url_do_banco(BANCO_DE_TESTE)


def config_alembic(url):
    from alembic.config import Config

    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migracoes"))
    config.attributes["url"] = url
    config.attributes["configurar_log"] = False
    return config


@pytest.fixture(scope="session")
def _engine_de_teste():
    url = url_de_teste()
    from alembic import command
    from servicos_tecnicos.banco_de_dados.postgres.conexao import criar_engine

    command.upgrade(config_alembic(url), "head")
    engine = criar_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def banco_teste(_engine_de_teste):
    """Engine do bike_rent_test em uso durante o teste."""
    from servicos_tecnicos.banco_de_dados.postgres.conexao import definir_engine

    definir_engine(_engine_de_teste)
    yield _engine_de_teste
    definir_engine(None)
