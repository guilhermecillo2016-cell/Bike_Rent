"""[B18] Contrato de RepositorioLocacao, RepositorioComprovante,
RepositorioAvaria, RepositorioPacote e RepositorioPagamento."""

from decimal import Decimal

import pytest

from servicos_tecnicos.banco_de_dados.enums import StatusAvaria, StatusPagamento, TipoPagamento
from tests.contrato_repositorios import construir as c


def _cenario(impl):
    ana = c.usuario(impl.repos)
    a, b = c.estacao(impl.repos, "A"), c.estacao(impl.repos, "B")
    bike = impl.repos.bicicleta.create(a)
    return ana, a, b, bike


# --- RepositorioLocacao --------------------------------------------------------------
def test_locacao_create_get_e_corrida_ativa(impl):
    ana, a, b, bike = _cenario(impl)
    loc = impl.repos.locacao.create(ana, bike, a)
    repos = impl.recarregar()
    ativa = repos.locacao.get_ativa_by_usuario("ana@x.com")
    assert ativa.id == loc.id and ativa.em_andamento
    assert (ativa.usuario.email, ativa.bicicleta.id, ativa.estacao_origem.id) == ("ana@x.com", bike.id, a.id)
    assert repos.locacao.get_ativa_by_usuario("bia@x.com") is None
    assert repos.locacao.get_by_id(999) is None


def test_locacao_salvar_depois_de_encerrar(impl):
    ana, a, b, bike = _cenario(impl)
    loc = c.corrida_encerrada(impl.repos, ana, bike, a, b, minutos=10, valor="8.00")
    repos = impl.recarregar()
    salva = repos.locacao.get_by_id(loc.id)
    assert salva.em_andamento is False and salva.estacao_destino.id == b.id
    assert (salva.duracao_minutos, salva.valor_total) == (10, Decimal("8.00"))
    assert repos.locacao.get_ativa_by_usuario("ana@x.com") is None


def test_locacao_list_by_usuario_da_mais_recente_para_a_mais_antiga(impl):
    ana, a, b, bike = _cenario(impl)
    antiga = c.corrida_encerrada(impl.repos, ana, bike, a, b, inicio_ha_min=90)
    recente = c.corrida_encerrada(impl.repos, ana, bike, b, a, inicio_ha_min=10)
    media = c.corrida_encerrada(impl.repos, ana, bike, a, b, inicio_ha_min=50)
    repos = impl.recarregar()
    ana2 = repos.usuario.get_by_email("ana@x.com")
    assert [l.id for l in repos.locacao.list_by_usuario(ana2)] == [recente.id, media.id, antiga.id]
    assert [l.id for l in repos.locacao.list_by_usuario(ana2, 2, 1)] == [media.id, antiga.id]
    assert [l.id for l in repos.locacao.list_all()] == [antiga.id, recente.id, media.id]


# --- RepositorioComprovante ------------------------------------------------------------
def test_comprovante_create_get_e_por_locacao(impl):
    ana, a, b, bike = _cenario(impl)
    loc = c.corrida_encerrada(impl.repos, ana, bike, a, b)
    pagamento = c.pagamento_da_corrida(impl.repos, loc)
    comprovante = impl.repos.comprovante.create(loc, pagamento)
    repos = impl.recarregar()
    por_locacao = repos.comprovante.get_by_locacao(loc.id)
    assert por_locacao.id == comprovante.id and por_locacao.resumo_trajeto == "A → B"
    assert por_locacao.pagamento.id == pagamento.id
    assert repos.comprovante.get_by_id(comprovante.id).tarifa_aplicada == Decimal("5.00")
    assert repos.comprovante.get_by_locacao(999) is None


# --- RepositorioAvaria -------------------------------------------------------------------
def test_avaria_create_list_by_bicicleta_e_salvar(impl):
    ana, a, b, bike = _cenario(impl)
    outra = impl.repos.bicicleta.create(a)
    av1 = impl.repos.avaria.create(bike, ana, "Freio")
    impl.repos.avaria.create(outra, ana, "Pneu")
    av1.resolver()
    impl.repos.avaria.salvar(av1)
    repos = impl.recarregar()
    [da_bike] = repos.avaria.list_by_bicicleta(bike.id)
    assert (da_bike.descricao, da_bike.status, da_bike.usuario.email) == ("Freio", StatusAvaria.RESOLVIDO, "ana@x.com")
    assert len(repos.avaria.list_all()) == 2 and repos.avaria.get_by_id(av1.id).id == av1.id


# --- RepositorioPacote ---------------------------------------------------------------------
def test_pacote_create_list_by_email_e_salvar(impl):
    ana = c.usuario(impl.repos)
    p1 = c.pacote(impl.repos, ana, 30)
    p2 = c.pacote(impl.repos, ana, 60)
    p2.ativar()
    impl.repos.pacote.salvar(p2)
    repos = impl.recarregar()
    assert [p.id for p in repos.pacote.list_by_email("ana@x.com")] == [p1.id, p2.id]
    salvo = repos.pacote.get_by_id(p2.id)
    assert (salvo.ativo, salvo.minutos_restantes, salvo.usuario.email) == (True, 60, "ana@x.com")
    assert repos.pacote.list_by_email("bia@x.com") == []


# --- RepositorioPagamento ---------------------------------------------------------------------
def test_pagamento_da_corrida_e_do_pacote_e_salvar_status(impl):
    ana, a, b, bike = _cenario(impl)
    loc = c.corrida_encerrada(impl.repos, ana, bike, a, b)
    p_corrida = c.pagamento_da_corrida(impl.repos, loc)
    pacote = c.pacote(impl.repos, ana)
    p_pacote = impl.repos.pagamento.create(Decimal("27.00"), TipoPagamento.PIX, pacote=pacote)
    p_corrida.aprovar()
    impl.repos.pagamento.salvar(p_corrida)
    repos = impl.recarregar()
    salvo = repos.pagamento.get_by_id(p_corrida.id)
    assert (salvo.status, salvo.valor, salvo.locacao_id) == (StatusPagamento.APROVADO, Decimal("5.00"), loc.id)
    assert repos.pagamento.get_by_id(p_pacote.id).pacote_id == pacote.id
    assert [p.id for p in repos.pagamento.list_all()] == [p_corrida.id, p_pacote.id]


@pytest.mark.parametrize("com_locacao, com_pacote", [(False, False), (True, True)])
def test_pagamento_e_de_uma_corrida_ou_de_um_pacote(impl, com_locacao, com_pacote):
    ana, a, b, bike = _cenario(impl)
    loc = c.corrida_encerrada(impl.repos, ana, bike, a, b) if com_locacao else None
    pacote = c.pacote(impl.repos, ana) if com_pacote else None
    with pytest.raises(Exception):
        impl.repos.pagamento.create(Decimal("5.00"), TipoPagamento.CARTAO_CREDITO, locacao=loc, pacote=pacote)
