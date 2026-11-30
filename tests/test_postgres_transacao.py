"""
tests/test_postgres_transacao.py
----------------------------------
[A18] A redistribuição em lote é tudo ou nada no banco (RF-16, RN-10):
- falha no meio do lote: nenhuma bicicleta movida, nada gravado;
- violação de integridade: 409, como na versão em memória;
- duas transferências simultâneas para um destino com uma vaga: só uma passa.

Banco bike_rent_test; ignorados sem DATABASE_URL.
"""

import dataclasses
import threading
import time

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from dominio.redistribuicao.service import RedistribuicaoService
from servicos_tecnicos.banco_de_dados import fabrica
from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes
from servicos_tecnicos.banco_de_dados.postgres.repositorios_frota import (
    RepositorioBicicletaPostgres,
)
from tests.test_postgres_frota import OPERADOR, _bicicleta, _estacao, _recarregar, pg  # noqa: F401


def _no_banco(engine):
    """(estacao_id de cada bicicleta, nº de redistribuições, nº de itens)."""
    with engine.connect() as c:
        bicicletas = dict(c.execute(text("SELECT id, estacao_id FROM bicicleta ORDER BY id")).all())
        redistribuicoes = c.execute(text("SELECT count(*) FROM redistribuicao_frota")).scalar()
        itens = c.execute(text("SELECT count(*) FROM redistribuicao_item")).scalar()
    return bicicletas, redistribuicoes, itens


def _falhar_no_segundo_salvar(monkeypatch, acao):
    original = RepositorioBicicletaPostgres.salvar
    chamadas = []

    def salvar(self, bicicleta):
        chamadas.append(bicicleta.id)
        if len(chamadas) == 2:
            acao(bicicleta)
        return original(self, bicicleta)

    monkeypatch.setattr(RepositorioBicicletaPostgres, "salvar", salvar)
    return chamadas


def test_falha_no_meio_do_lote_nao_move_nenhuma(pg, banco_teste, monkeypatch):
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2, b3 = _bicicleta(origem), _bicicleta(origem), _bicicleta(origem)

    def explodir(_):
        raise RuntimeError("queda no meio do lote")

    chamadas = _falhar_no_segundo_salvar(monkeypatch, explodir)
    with pytest.raises(RuntimeError):
        RedistribuicaoService().redistribuir(OPERADOR, origem.id, destino.id, [b1.id, b2.id, b3.id])

    assert len(chamadas) == 2  # a primeira bicicleta chegou a ser gravada...
    bicicletas, redistribuicoes, itens = _no_banco(banco_teste)
    assert bicicletas == {b1.id: origem.id, b2.id: origem.id, b3.id: origem.id}  # ...e foi desfeita
    assert (redistribuicoes, itens) == (0, 0)
    # os objetos em uso também voltaram ao que está no banco
    assert [b.id for b in origem.bicicletas] == [b1.id, b2.id, b3.id] and destino.bicicletas == []
    assert all(b.estacao is origem for b in (b1, b2, b3))
    recarregado = _recarregar()
    assert recarregado.estacao.get_by_id(destino.id).vagas_disponiveis == 5


def test_violacao_de_integridade_no_meio_vira_409_e_nada_muda(pg, banco_teste, monkeypatch):
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    qr_original = b2.qr_code

    def duplicar_qr(bicicleta):
        bicicleta.qr_code = b1.qr_code  # o UNIQUE do banco recusa

    _falhar_no_segundo_salvar(monkeypatch, duplicar_qr)
    with pytest.raises(HTTPException) as erro:
        RedistribuicaoService().redistribuir(OPERADOR, origem.id, destino.id, [b1.id, b2.id])

    assert erro.value.status_code == 409
    bicicletas, redistribuicoes, itens = _no_banco(banco_teste)
    assert bicicletas == {b1.id: origem.id, b2.id: origem.id}
    assert (redistribuicoes, itens) == (0, 0)
    assert b2.qr_code == qr_original and destino.bicicletas == []


def test_lote_que_da_certo_grava_tudo_junto(pg, banco_teste):
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    RedistribuicaoService().redistribuir(OPERADOR, origem.id, destino.id, [b1.id, b2.id])
    assert _no_banco(banco_teste) == ({b1.id: destino.id, b2.id: destino.id}, 1, 2)


def test_duas_transferencias_simultaneas_para_uma_vaga_so_uma_passa(pg, banco_teste, monkeypatch):
    origem, destino = _estacao("A", 5), _estacao("B", 1)  # destino com UMA vaga
    b1, b2 = _bicicleta(origem), _bicicleta(origem)

    # Dois "processos": cada um com seus repositórios e seu mapa de identidade.
    base = fabrica.repositorios_em_memoria()
    repos_a = dataclasses.replace(base, **implementacoes())
    repos_b = dataclasses.replace(base, **implementacoes())
    repos_b.estacao.get_by_id(destino.id)  # B já viu o destino vazio (cópia que vai ficar velha)

    # A segura os bloqueios por um tempo, depois de conferir e antes do commit,
    # e avisa quando já está com eles (B só começa depois disso).
    salvar_original = repos_a.estacao.salvar
    a_bloqueou = threading.Event()

    def salvar_devagar(estacao):
        a_bloqueou.set()
        time.sleep(0.6)
        return salvar_original(estacao)

    monkeypatch.setattr(repos_a.estacao, "salvar", salvar_devagar)

    resultados = {}

    def transferir(nome, repos, bicicleta):
        try:
            RedistribuicaoService(repos).redistribuir(OPERADOR, origem.id, destino.id, [bicicleta.id])
            resultados[nome] = "ok"
        except HTTPException as erro:
            resultados[nome] = erro.status_code

    a = threading.Thread(target=transferir, args=("A", repos_a, b1))
    b = threading.Thread(target=transferir, args=("B", repos_b, b2))
    a.start()
    assert a_bloqueou.wait(10)  # B chega enquanto A ainda segura o destino
    b.start()
    a.join(10)
    b.join(10)

    assert resultados == {"A": "ok", "B": 409}
    bicicletas, redistribuicoes, itens = _no_banco(banco_teste)
    assert bicicletas == {b1.id: destino.id, b2.id: origem.id}  # destino não estourou
    assert (redistribuicoes, itens) == (1, 1)


def test_versao_em_memoria_nao_muda(monkeypatch):
    from servicos_tecnicos.banco_de_dados import repository_redistribuicao

    with repository_redistribuicao.padrao.transacao([1, 2], [3]):
        pass  # em memória o bloco não faz nada: a classe confere tudo antes de mover
