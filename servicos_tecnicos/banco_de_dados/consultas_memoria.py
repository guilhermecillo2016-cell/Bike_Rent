"""
servicos_tecnicos/banco_de_dados/consultas_memoria.py
-------------------------------------------------------
Provedor em memória dos atributos derivados ([A21]): cada coleção filtra os
objetos guardados em memoria.py na hora da consulta (nada fica guardado na
classe dona). Ordem: id crescente.
"""

from itertools import islice
from typing import Callable, Iterable, Optional

from dominio.consultas import ColecaoConsultavel, ProvedorDeConsultas
from servicos_tecnicos.banco_de_dados import memoria


class ColecaoEmMemoria(ColecaoConsultavel):
    def __init__(self, itens: Callable[[], Iterable]):
        self._itens = itens

    def _ordenados(self):
        return sorted(self._itens(), key=lambda o: o.id)

    def contar(self) -> int:
        return sum(1 for _ in self._itens())

    def listar(self, limite: Optional[int] = None, deslocamento: int = 0) -> list:
        fim = None if limite is None else deslocamento + limite
        return list(islice(self._ordenados(), deslocamento, fim))


def _mesmo_usuario(a, b) -> bool:
    return a is not None and b is not None and a.email == b.email


def _locacoes():
    return memoria.locacoes.values()


def _avarias():
    return memoria.avarias.values()


def _redistribuicoes():
    return memoria.redistribuicoes.values()


# relação -> função (dono, objeto) -> bool, e de onde vêm os objetos
_RELACOES: dict[str, tuple[Callable, Callable]] = {
    "Usuario.locacoes": (_locacoes, lambda u, l: _mesmo_usuario(l.usuario, u)),
    "Usuario.reportes_avaria": (_avarias, lambda u, a: _mesmo_usuario(a.usuario, u)),
    "Usuario.redistribuicoes": (_redistribuicoes, lambda u, r: _mesmo_usuario(r.operador, u)),
    "Estacao.locacoes_origem": (_locacoes, lambda e, l: l.estacao_origem_id == e.id),
    "Estacao.locacoes_destino": (_locacoes, lambda e, l: l.estacao_destino_id == e.id),
    "Estacao.redistribuicoes_origem": (_redistribuicoes, lambda e, r: r.estacao_origem.id == e.id),
    "Estacao.redistribuicoes_destino": (_redistribuicoes, lambda e, r: r.estacao_destino.id == e.id),
    "Bicicleta.locacoes": (_locacoes, lambda b, l: l.bicicleta_id == b.id),
    "Bicicleta.reportes_avaria": (_avarias, lambda b, a: a.bicicleta_id == b.id),
    "Bicicleta.redistribuicoes": (
        _redistribuicoes, lambda b, r: any(x.id == b.id for x in r.bicicletas)
    ),
}

RELACOES = tuple(_RELACOES)


class ConsultasMemoria(ProvedorDeConsultas):
    def colecao(self, dono, relacao: str) -> ColecaoConsultavel:
        fonte, pertence = _RELACOES[relacao]
        return ColecaoEmMemoria(lambda: (o for o in fonte() if pertence(dono, o)))
