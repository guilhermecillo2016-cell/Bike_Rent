"""
migracoes/env.py
------------------
Ambiente do Alembic ([A16]). A URL vem de DATABASE_URL (arquivo .env, fora do
git), nunca do alembic.ini. Os testes passam outra URL em
`config.attributes["url"]` (banco bike_rent_test).

Rodar da raiz do projeto:  alembic upgrade head
"""

from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv

from servicos_tecnicos.banco_de_dados.postgres.conexao import criar_engine, url_do_banco
from servicos_tecnicos.banco_de_dados.postgres.tabelas import metadata

load_dotenv()

config = context.config
if config.config_file_name is not None and config.attributes.get("configurar_log", True):
    fileConfig(config.config_file_name)

target_metadata = metadata


def _url():
    return config.attributes.get("url") or url_do_banco()


def run_migrations_offline() -> None:
    """Gera o SQL sem conectar (alembic upgrade head --sql)."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = criar_engine(_url())
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
