"""
servicos_tecnicos/banco_de_dados/postgres/conexao.py
------------------------------------------------------
Conexão com o PostgreSQL ([A16]).

- URL pela variável de ambiente DATABASE_URL (no .env, fora do git). Aceita
  `postgresql://...`; o driver psycopg é colocado aqui.
- Pool de conexões configurável: DB_POOL_TAMANHO (padrão 5), DB_POOL_ESTOURO
  (padrão 10) e DB_POOL_RECICLAR_SEGUNDOS (padrão 1800), sempre com
  pool_pre_ping (testa a conexão antes de usar).
- `unidade_de_trabalho()`: uma transação (commit no fim, rollback em qualquer
  erro). Chamada dentro de outra, reaproveita a de fora: só a mais externa
  decide commit ou rollback. Os repositórios usam `conexao_atual()`.
"""

import os
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Iterator, Optional

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL, make_url


class ConfiguracaoAusente(RuntimeError):
    """PERSISTENCIA=postgres sem DATABASE_URL."""


def url_do_banco(banco: Optional[str] = None) -> URL:
    """URL de DATABASE_URL com o driver psycopg; `banco` troca só o nome do
    banco (os testes usam bike_rent_test com a mesma conexão)."""
    bruta = os.getenv("DATABASE_URL")
    if not bruta:
        raise ConfiguracaoAusente(
            "Defina DATABASE_URL (veja .env.example) para usar PERSISTENCIA=postgres"
        )
    url = make_url(bruta)
    if url.drivername in ("postgresql", "postgres"):
        url = url.set(drivername="postgresql+psycopg")
    if banco:
        url = url.set(database=banco)
    return url


def criar_engine(url: Optional[URL] = None) -> Engine:
    return create_engine(
        url or url_do_banco(),
        pool_size=int(os.getenv("DB_POOL_TAMANHO", "5")),
        max_overflow=int(os.getenv("DB_POOL_ESTOURO", "10")),
        pool_recycle=int(os.getenv("DB_POOL_RECICLAR_SEGUNDOS", "1800")),
        pool_pre_ping=True,
    )


_engine: Optional[Engine] = None


def engine() -> Engine:
    """Engine em uso (criada na primeira chamada a partir de DATABASE_URL)."""
    global _engine
    if _engine is None:
        _engine = criar_engine()
    return _engine


def definir_engine(novo: Optional[Engine]) -> None:
    """Troca a engine (testes usam o bike_rent_test); None volta ao padrão."""
    global _engine
    _engine = novo


def verificar_conexao() -> None:
    """Levanta erro se o banco não responde."""
    with engine().connect() as conexao:
        conexao.execute(text("SELECT 1"))


_conexao: ContextVar[Optional[Connection]] = ContextVar("conexao_atual", default=None)
_ao_desfazer: ContextVar[Optional[list]] = ContextVar("ao_desfazer", default=None)


def conexao_atual() -> Optional[Connection]:
    """A conexão da unidade de trabalho em andamento (None se não há)."""
    return _conexao.get()


def ao_desfazer(acao: Callable[[], None]) -> None:
    """Agenda `acao` para depois de um rollback da unidade de trabalho em
    andamento (os repositórios recarregam do banco os objetos que tinham
    alterado na memória)."""
    pendentes = _ao_desfazer.get()
    if pendentes is not None and acao not in pendentes:  # cada ação uma vez
        pendentes.append(acao)


@contextmanager
def unidade_de_trabalho() -> Iterator[Connection]:
    atual = _conexao.get()
    if atual is not None:
        yield atual
        return
    pendentes: list = []
    token_pendentes = _ao_desfazer.set(pendentes)
    try:
        with engine().begin() as conexao:  # commit no fim; rollback se erro
            token = _conexao.set(conexao)
            try:
                yield conexao
            finally:
                _conexao.reset(token)
    except BaseException:
        for acao in pendentes:
            acao()
        raise
    finally:
        _ao_desfazer.reset(token_pendentes)
