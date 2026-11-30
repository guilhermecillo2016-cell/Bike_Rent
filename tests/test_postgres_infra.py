"""
tests/test_postgres_infra.py
------------------------------
[A16] Infraestrutura do PostgreSQL: configuração, pool, unidade de trabalho,
Alembic e a escolha da implementação pela fábrica (PERSISTENCIA).

Os testes que conectam usam o banco bike_rent_test e são ignorados sem
DATABASE_URL.
"""

import subprocess
import sys

import pytest
from sqlalchemy import inspect, text

from tests.conftest import RAIZ, config_alembic, url_de_teste
from servicos_tecnicos.banco_de_dados import fabrica, repository_estacao
from servicos_tecnicos.banco_de_dados.postgres import conexao


@pytest.fixture(autouse=True)
def _fabrica_padrao():
    fabrica.definir_repositorios(None)
    yield
    fabrica.definir_repositorios(None)


# --- Sem banco: tudo continua em memória ------------------------------------
def test_sem_persistencia_definida_o_padrao_e_memoria(monkeypatch):
    monkeypatch.delenv("PERSISTENCIA", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert fabrica.persistencia() == "memoria"
    assert fabrica.repositorios().estacao is repository_estacao.padrao


def test_persistencia_invalida_e_erro(monkeypatch):
    monkeypatch.setenv("PERSISTENCIA", "oracle")
    with pytest.raises(ValueError):
        fabrica.repositorios()


def test_postgres_sem_database_url_e_erro_claro(monkeypatch):
    monkeypatch.setenv("PERSISTENCIA", "postgres")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(conexao.ConfiguracaoAusente):
        fabrica.repositorios()


def test_url_recebe_o_driver_psycopg_e_troca_so_o_banco(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:segredo@db.local:5433/bike_rent")
    url = conexao.url_do_banco()
    assert (url.drivername, url.host, url.port, url.database) == (
        "postgresql+psycopg", "db.local", 5433, "bike_rent")
    assert conexao.url_do_banco("bike_rent_test").database == "bike_rent_test"


def test_pool_configuravel_e_com_pre_ping(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:segredo@db.local/bike_rent")
    monkeypatch.setenv("DB_POOL_TAMANHO", "3")
    monkeypatch.setenv("DB_POOL_ESTOURO", "7")
    engine = conexao.criar_engine()  # não conecta
    assert (engine.pool.size(), engine.pool._max_overflow, engine.pool._pre_ping) == (3, 7, True)
    engine.dispose()


def test_importar_o_dominio_nao_carrega_o_sqlalchemy():
    codigo = (
        "import importlib, pkgutil, sys, dominio\n"
        "for m in pkgutil.walk_packages(dominio.__path__, 'dominio.'):\n"
        "    importlib.import_module(m.name)\n"
        "print('sqlalchemy' in sys.modules)\n"
    )
    resultado = subprocess.run(
        [sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True,
        env={**__import__("os").environ, "PERSISTENCIA": "memoria"},
    )
    assert resultado.returncode == 0, resultado.stderr
    # última linha: o import pode imprimir avisos antes (ex.: SECRET_KEY padrão)
    assert resultado.stdout.strip().splitlines()[-1] == "False"


def test_alembic_ini_nao_guarda_url():
    assert "postgresql" not in (RAIZ / "alembic.ini").read_text(encoding="utf-8")


# --- Com banco (bike_rent_test) ---------------------------------------------
def test_conecta_ao_banco(banco_teste):
    conexao.verificar_conexao()


def test_alembic_upgrade_head_roda_e_chega_na_ultima_revisao(banco_teste):
    from alembic import command
    from alembic.script import ScriptDirectory

    config = config_alembic(url_de_teste())
    command.upgrade(config, "head")  # de novo: não faz nada, não falha
    head = ScriptDirectory.from_config(config).get_current_head()
    with banco_teste.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == head


def test_postgres_com_database_url_monta_a_fabrica(monkeypatch, banco_teste):
    monkeypatch.setenv("PERSISTENCIA", "postgres")
    repos = fabrica.repositorios()
    assert repos is fabrica.repositorios()


def test_aplicacao_sobe_e_conecta_no_modo_postgres(monkeypatch, banco_teste):
    from main import iniciar_persistencia

    monkeypatch.setenv("PERSISTENCIA", "postgres")
    assert iniciar_persistencia() == "postgres"


@pytest.fixture
def tabela_rascunho(banco_teste):
    with banco_teste.begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS teste_uow (n INTEGER)"))
        c.execute(text("DELETE FROM teste_uow"))
    yield
    with banco_teste.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS teste_uow"))


def _linhas(engine):
    with engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM teste_uow")).scalar()


def test_unidade_de_trabalho_faz_commit(banco_teste, tabela_rascunho):
    with conexao.unidade_de_trabalho() as c:
        c.execute(text("INSERT INTO teste_uow VALUES (1)"))
        assert conexao.conexao_atual() is c
    assert conexao.conexao_atual() is None
    assert _linhas(banco_teste) == 1


def test_unidade_de_trabalho_desfaz_tudo_se_der_erro(banco_teste, tabela_rascunho):
    desfeitos = []
    with pytest.raises(RuntimeError):
        with conexao.unidade_de_trabalho() as c:
            c.execute(text("INSERT INTO teste_uow VALUES (1)"))
            conexao.ao_desfazer(lambda: desfeitos.append("recarregar"))
            with conexao.unidade_de_trabalho() as interna:  # aninhada: mesma transação
                assert interna is c
                interna.execute(text("INSERT INTO teste_uow VALUES (2)"))
            raise RuntimeError("falha no meio")
    assert _linhas(banco_teste) == 0
    assert desfeitos == ["recarregar"]


def test_nenhuma_tabela_de_outra_trilha_foi_criada(banco_teste):
    from servicos_tecnicos.banco_de_dados.postgres.tabelas import metadata

    tabelas = set(inspect(banco_teste).get_table_names()) - {"alembic_version", "teste_uow"}
    assert tabelas == set(metadata.tables)
