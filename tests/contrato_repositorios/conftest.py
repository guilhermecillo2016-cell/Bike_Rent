"""
tests/contrato_repositorios/conftest.py
-----------------------------------------
[B18] Testes de contrato dos repositórios (interfaces de
servicos_tecnicos/banco_de_dados/repositorios.py): os MESMOS testes rodam
contra cada implementação. A fixture `impl` troca a implementação sem mudar
os testes:

- `memoria`: as instâncias padrão em memória (sempre roda);
- `postgres`: os repositórios relacionais no banco bike_rent_test (ignorado
  sem DATABASE_URL, como os outros testes de banco).

CONTRATO_PERSISTENCIA=memoria|postgres limita a uma só (padrão: as duas).

`impl.recarregar()` imita reiniciar a aplicação: no PostgreSQL, monta
repositórios novos (mapa de identidade vazio), e tudo volta do banco; em
memória, os objetos são os mesmos.
"""

import dataclasses
import os

import pytest
from sqlalchemy import text

from servicos_tecnicos.banco_de_dados import fabrica, memoria

COLECOES = ("usuarios", "estacoes", "bicicletas", "locacoes", "pacotes", "avarias",
            "eventos_auditoria", "pagamentos", "comprovantes", "redistribuicoes",
            "redistribuicao_itens")
TABELAS = ("comprovante_viagem, reporte_avaria, pagamento, locacao, pacote_minutos, cartao, "
           "redistribuicao_item, redistribuicao_frota, evento_auditoria, bicicleta, estacao, usuario")

_escolha = os.getenv("CONTRATO_PERSISTENCIA")
IMPLEMENTACOES = [_escolha] if _escolha else ["memoria", "postgres"]


def _limpar_memoria():
    for nome in COLECOES:
        getattr(memoria, nome).clear()
    memoria._contadores.clear()


class Implementacao:
    def __init__(self, nome, montar):
        self.nome, self._montar = nome, montar
        self.repos = None
        self.recarregar()

    def recarregar(self):
        """Conjunto novo de repositórios sobre os mesmos dados guardados."""
        self.repos = self._montar()
        fabrica.definir_repositorios(self.repos)
        return self.repos


@pytest.fixture(params=IMPLEMENTACOES)
def impl(request):
    _limpar_memoria()
    if request.param == "postgres":
        engine = request.getfixturevalue("banco_teste")  # skip sem DATABASE_URL
        from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

        with engine.begin() as c:
            c.execute(text(f"TRUNCATE {TABELAS} RESTART IDENTITY CASCADE"))
        implementacao = Implementacao(
            "postgres",
            lambda: dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes()),
        )
        yield implementacao
        with engine.begin() as c:
            c.execute(text(f"TRUNCATE {TABELAS} RESTART IDENTITY CASCADE"))
    else:
        conjunto = fabrica.repositorios_em_memoria()
        yield Implementacao("memoria", lambda: conjunto)
    fabrica.definir_repositorios(None)
    _limpar_memoria()
