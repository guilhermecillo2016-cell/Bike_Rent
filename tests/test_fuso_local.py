"""
tests/test_fuso_local.py
--------------------------
As datas são guardadas em UTC ([A23]), mas o que depende do relógio de quem
usa o sistema é calculado no horário de Brasília (America/Sao_Paulo):
hora de pico e dia do filtro do relatório, e o dia do vencimento do cartão.
"""

from datetime import date, datetime

import pytest

from dominio.pagamento.cartao import Cartao
from dominio.relatorio import service as relatorio_service
from dominio.tempo import FUSO_LOCAL, UTC, hoje_local, no_fuso_local
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import (
    memoria,
    repository_bicicleta,
    repository_estacao,
    repository_locacao,
)


@pytest.fixture(autouse=True)
def _limpa():
    for c in (memoria.estacoes, memoria.bicicletas, memoria.locacoes, memoria.pagamentos,
              memoria.avarias):
        c.clear()
    memoria._contadores.clear()
    yield
    for c in (memoria.estacoes, memoria.bicicletas, memoria.locacoes, memoria.pagamentos,
              memoria.avarias):
        c.clear()


def _corrida(inicio_utc):
    estacao = memoria.estacoes.get(1) or repository_estacao.create("Centro", "Rua A", 0, 0, 5)
    bicicleta = memoria.bicicletas.get(1) or repository_bicicleta.create(estacao)
    locacao = repository_locacao.create(Usuario("Cid", "cid@x.com"), bicicleta, estacao)
    locacao.data_hora_inicio = inicio_utc
    return locacao


def test_no_fuso_local_e_hoje_local():
    meio_dia_utc = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    assert no_fuso_local(meio_dia_utc).hour == 9
    assert no_fuso_local(datetime(2026, 10, 1, 12, 0)).hour == 9  # sem fuso = UTC
    assert hoje_local(datetime(2026, 10, 2, 2, 30, tzinfo=UTC)) == date(2026, 10, 1)


def test_corrida_as_9h_de_brasilia_aparece_como_9_no_pico():
    _corrida(datetime(2026, 10, 1, 12, 0, tzinfo=UTC))  # 9h em Brasília
    pico = relatorio_service.gerar_relatorio().horarios_pico[0]
    assert (pico.hora_pico, pico.locacoes_na_hora_pico) == (9, 1)


def test_corrida_perto_da_virada_do_dia_fica_no_dia_e_na_hora_de_brasilia():
    # 02:30 UTC de 02/10 = 23:30 de 01/10 em Brasília
    _corrida(datetime(2026, 10, 2, 2, 30, tzinfo=UTC))

    dia_1 = relatorio_service.gerar_relatorio(date(2026, 10, 1), date(2026, 10, 1))
    assert dia_1.total_locacoes == 1 and dia_1.horarios_pico[0].hora_pico == 23

    dia_2 = relatorio_service.gerar_relatorio(date(2026, 10, 2), date(2026, 10, 2))
    assert dia_2.total_locacoes == 0


def test_corrida_logo_depois_da_meia_noite_de_brasilia_fica_no_dia_seguinte():
    _corrida(datetime(2026, 10, 2, 0, 15, tzinfo=FUSO_LOCAL))  # 03:15 UTC
    assert relatorio_service.gerar_relatorio(date(2026, 10, 2), date(2026, 10, 2)).total_locacoes == 1
    assert relatorio_service.gerar_relatorio(date(2026, 10, 1), date(2026, 10, 1)).total_locacoes == 0
    assert relatorio_service.gerar_relatorio().horarios_pico[0].hora_pico == 0


def test_cartao_vale_ate_o_fim_do_ultimo_dia_em_brasilia():
    cartao = Cartao(token="t", ultimos_digitos="1111", bandeira="VISA", nome_titular="Cid",
                    validade=date(2026, 11, 30), tipo="CARTAO_CREDITO")
    # 01:00 UTC de 01/12 ainda é 22h de 30/11 em Brasília
    assert not cartao.vencido(hoje_local(datetime(2026, 12, 1, 1, 0, tzinfo=UTC)))
    # 03:00 UTC de 01/12 já é 01/12 em Brasília
    assert cartao.vencido(hoje_local(datetime(2026, 12, 1, 3, 0, tzinfo=UTC)))
