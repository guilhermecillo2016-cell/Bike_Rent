"""
servicos_tecnicos/banco_de_dados/fabrica.py
---------------------------------------------
Fábrica dos repositórios ([A13]): devolve o conjunto de repositórios que os
services usam. A variável de ambiente `PERSISTENCIA` escolhe a implementação
([A16]): `memoria` (padrão) ou `postgres`. No modo postgres, os campos que já
têm repositório relacional usam o PostgreSQL e os demais continuam em memória
até a trilha dona fazer o seu ([A17], [B19], [C16]). O pacote postgres (e o
SQLAlchemy) só é importado nesse modo.

Uso nos services:

    from servicos_tecnicos.banco_de_dados.fabrica import repositorios
    repositorios().bicicleta.get_by_id(1)

`definir_repositorios(...)` troca o conjunto inteiro (outra implementação ou
dublês em testes); `definir_repositorios(None)` volta ao padrão em memória.
"""

import dataclasses
import os
from dataclasses import dataclass
from typing import Optional

from dominio import consultas as consultas_dominio
from dominio.consultas import ProvedorDeConsultas
from servicos_tecnicos.banco_de_dados.consultas_memoria import ConsultasMemoria
from servicos_tecnicos.banco_de_dados.repositorios import (
    RepositorioAuditoria,
    RepositorioAvaria,
    RepositorioBicicleta,
    RepositorioCartao,
    RepositorioComprovante,
    RepositorioEstacao,
    RepositorioLocacao,
    RepositorioPacote,
    RepositorioPagamento,
    RepositorioRedistribuicao,
    RepositorioRelatorio,
    RepositorioUsuario,
)


@dataclass(frozen=True)
class Repositorios:
    """Um repositório de cada interface."""

    usuario: RepositorioUsuario
    estacao: RepositorioEstacao
    bicicleta: RepositorioBicicleta
    locacao: RepositorioLocacao
    pacote: RepositorioPacote
    pagamento: RepositorioPagamento
    cartao: RepositorioCartao
    avaria: RepositorioAvaria
    comprovante: RepositorioComprovante
    auditoria: RepositorioAuditoria
    redistribuicao: RepositorioRedistribuicao
    relatorio: RepositorioRelatorio
    # Atributos derivados do domínio ([A21]): quem responde as consultas.
    consultas: ProvedorDeConsultas


def repositorios_em_memoria() -> Repositorios:
    """As instâncias padrão em memória (as mesmas que as funções de módulo
    `repository_*.py` usam, então os dois caminhos veem os mesmos dados)."""
    from servicos_tecnicos.banco_de_dados import (
        repository_auditoria,
        repository_avaria,
        repository_bicicleta,
        repository_cartao,
        repository_comprovante,
        repository_estacao,
        repository_locacao,
        repository_pacote,
        repository_pagamento,
        repository_redistribuicao,
        repository_relatorio,
        repository_usuario,
    )

    return Repositorios(
        usuario=repository_usuario.padrao,
        estacao=repository_estacao.padrao,
        bicicleta=repository_bicicleta.padrao,
        locacao=repository_locacao.padrao,
        pacote=repository_pacote.padrao,
        pagamento=repository_pagamento.padrao,
        cartao=repository_cartao.padrao,
        avaria=repository_avaria.padrao,
        comprovante=repository_comprovante.padrao,
        auditoria=repository_auditoria.padrao,
        redistribuicao=repository_redistribuicao.padrao,
        relatorio=repository_relatorio.padrao,
        consultas=_CONSULTAS_MEMORIA,
    )


MODOS = ("memoria", "postgres")


def persistencia() -> str:
    """Valor de PERSISTENCIA (padrão `memoria`); outro valor é erro."""
    modo = (os.getenv("PERSISTENCIA") or "memoria").strip().lower()
    if modo not in MODOS:
        raise ValueError(f"PERSISTENCIA deve ser um de {MODOS}, não {modo!r}")
    return modo


def repositorios_postgres() -> Repositorios:
    """Os relacionais que existem; o resto em memória. Exige DATABASE_URL."""
    from servicos_tecnicos.banco_de_dados.postgres.conexao import url_do_banco
    from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

    url_do_banco()  # ConfiguracaoAusente se faltar DATABASE_URL
    return dataclasses.replace(repositorios_em_memoria(), **implementacoes())


_CONSULTAS_MEMORIA = ConsultasMemoria()

_atual: Optional[Repositorios] = None


def repositorios() -> Repositorios:
    """O conjunto em uso, criado na primeira chamada conforme PERSISTENCIA."""
    global _atual
    if _atual is None:
        if persistencia() == "postgres":
            _atual = repositorios_postgres()
        else:
            _atual = repositorios_em_memoria()
        consultas_dominio.definir_provedor(_atual.consultas)
    return _atual


def definir_repositorios(conjunto: Optional[Repositorios]) -> None:
    """Troca o conjunto em uso; None volta ao padrão (conforme PERSISTENCIA)."""
    global _atual
    _atual = conjunto
    consultas_dominio.definir_provedor(
        conjunto.consultas if conjunto is not None else _CONSULTAS_MEMORIA
    )


# Objetos criados sem passar pela fábrica (testes) usam a memória por padrão.
consultas_dominio.definir_provedor(_CONSULTAS_MEMORIA)
