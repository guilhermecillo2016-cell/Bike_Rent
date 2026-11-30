"""
tests/test_listas_e_derivadas.py
----------------------------------
[A21] Listas do lado da PK nas classes de domínio (regra da professora: a
classe referenciada guarda as filhas) e os atributos derivados ("/").

- 8 listas guardadas, preenchidas pelos construtores das filhas, sem passar
  pelo repositório e sem duplicar;
- Locacao.em_andamento derivado de data_hora_fim; Estacao.vagas_disponiveis
  derivado;
- 10 derivados como ColecaoConsultavel (contar / listar(limite, deslocamento)),
  em memória e, para os que já têm tabela, no PostgreSQL.
"""

import dataclasses
from datetime import datetime, timedelta

import pytest

from dominio.avaria.reporte_avaria import ReporteAvaria
from dominio.bicicleta.bicicleta import Bicicleta
from dominio.comprovante.comprovante_viagem import ComprovanteViagem
from dominio.consultas import ColecaoConsultavel
from dominio.estacao.estacao import Estacao
from dominio.locacao.locacao import Locacao
from dominio.pacote.pacote_minutos import PacoteMinutos
from dominio.pagamento.cartao import Cartao
from dominio.pagamento.pagamento import Pagamento
from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota
from dominio.tempo import UTC
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import (
    fabrica,
    memoria,
    repository_avaria,
    repository_locacao,
    repository_redistribuicao,
)
from servicos_tecnicos.banco_de_dados.consultas_memoria import RELACOES
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario, TipoPagamento

VALIDADE = datetime(2099, 1, 1, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _limpa():
    for nome in ("usuarios", "estacoes", "bicicletas", "locacoes", "avarias",
                 "redistribuicoes", "redistribuicao_itens", "pagamentos", "comprovantes"):
        getattr(memoria, nome).clear()
    memoria._contadores.clear()
    fabrica.definir_repositorios(None)
    yield
    fabrica.definir_repositorios(None)


def _locacao_encerrada():
    cid = Usuario("Cid", "cid@x.com")
    a, b = Estacao(1, "A", "Rua", 5), Estacao(2, "B", "Rua", 5)
    loc = Locacao(cid, Bicicleta(1, "QR"), a, id_locacao=1)
    loc.encerrar_locacao(b, agora=loc.data_hora_inicio + timedelta(minutes=3))
    return loc


# --- Listas guardadas ---------------------------------------------------------
def test_pacote_entra_em_usuario_pacotes_sem_repositorio():
    ana = Usuario("Ana", "ana@x.com")
    p1 = PacoteMinutos(30, VALIDADE, usuario=ana)
    p2 = PacoteMinutos(60, VALIDADE, usuario=ana)
    assert ana.pacotes == [p1, p2]


def test_pagamento_entra_na_locacao_e_no_pacote():
    loc = _locacao_encerrada()
    pac = PacoteMinutos(30, VALIDADE)
    p_corrida = Pagamento(5, TipoPagamento.CARTAO_CREDITO, locacao=loc)
    p_pacote = Pagamento(15, TipoPagamento.PIX, pacote=pac)
    assert loc.pagamentos == [p_corrida] and pac.pagamentos == [p_pacote]


def test_comprovante_entra_na_locacao_e_no_pagamento():
    loc = _locacao_encerrada()
    pagamento = Pagamento(5, TipoPagamento.CARTAO_CREDITO, locacao=loc)
    comprovante = ComprovanteViagem(loc, pagamento)
    assert loc.comprovante is comprovante and pagamento.comprovantes == [comprovante]


def test_registro_duas_vezes_nao_duplica():
    ana = Usuario("Ana", "ana@x.com")
    loc = _locacao_encerrada()
    pac = PacoteMinutos(30, VALIDADE, usuario=ana)
    pagamento = Pagamento(5, TipoPagamento.CARTAO_CREDITO, locacao=loc)
    comprovante = ComprovanteViagem(loc, pagamento)
    ana._registrar_pacote(pac)
    loc._registrar_pagamento(pagamento)
    pac._registrar_pagamento(Pagamento(15, TipoPagamento.PIX, pacote=pac))
    pac._registrar_pagamento(pac.pagamentos[0])
    pagamento._registrar_comprovante(comprovante)
    cartao = Cartao("t", "1111", "Visa", "Ana", VALIDADE.date(), "CARTAO_CREDITO")
    ana.adicionar_cartao(cartao)
    ana.adicionar_cartao(cartao)
    assert (len(ana.pacotes), len(loc.pagamentos), len(pac.pagamentos),
            len(pagamento.comprovantes), len(ana.cartoes)) == (1, 1, 1, 1, 1)


def test_remover_cartao_tira_da_lista():
    ana = Usuario("Ana", "ana@x.com")
    cartao = Cartao("t", "1111", "Visa", "Ana", VALIDADE.date(), "CARTAO_CREDITO")
    ana.adicionar_cartao(cartao)
    ana.remover_cartao(cartao)
    assert ana.cartoes == []


def test_estacao_bicicletas_e_redistribuicao_bicicletas_continuam():
    a, b = Estacao(1, "A", "Rua", 5), Estacao(2, "B", "Rua", 5)
    bike = Bicicleta(1, "QR")
    a.adicionar_bicicleta(bike)
    r = RedistribuicaoFrota(Usuario("Op", "op@x.com"), a, b)
    r.adicionarBicicleta(bike)
    assert a.bicicletas == [bike] and r.bicicletas == [bike]


def test_tem_pacote_ativo_le_a_lista_do_usuario():
    ana = Usuario("Ana", "ana@x.com")
    pacote = PacoteMinutos(30, VALIDADE, usuario=ana)
    assert not ana.tem_pacote_minutos_ativo()
    pacote.ativar()
    assert ana.tem_pacote_minutos_ativo()


# --- Derivados simples --------------------------------------------------------
def test_em_andamento_reflete_data_hora_fim():
    loc = Locacao(Usuario("Cid", "cid@x.com"), Bicicleta(1, "QR"), Estacao(1, "A", "Rua", 5))
    assert loc.em_andamento is True and loc.is_em_andamento()
    loc.encerrar_locacao(Estacao(2, "B", "Rua", 5))
    assert loc.em_andamento is False
    loc.data_hora_fim = None
    assert loc.em_andamento is True


def test_vagas_disponiveis_e_derivado():
    estacao = Estacao(1, "A", "Rua", 3)
    estacao.adicionar_bicicleta(Bicicleta(1, "QR"))
    assert estacao.vagas_disponiveis == 2
    with pytest.raises(AttributeError):
        estacao.vagas_disponiveis = 9


def test_atributos_que_as_filhas_ja_tem_continuam():
    loc = _locacao_encerrada()
    pagamento = Pagamento(5, TipoPagamento.CARTAO_CREDITO, locacao=loc)
    assert (pagamento.locacao is loc and loc.usuario.email == "cid@x.com"
            and ComprovanteViagem(loc, pagamento).locacao is loc)


# --- Os 10 derivados como ColecaoConsultavel (memória) ------------------------
def _cenario_em_memoria():
    """Ana fez 3 corridas A->B com a mesma bicicleta e reportou 2 avarias;
    Olga moveu a bicicleta de B para A duas vezes."""
    ana = Usuario("Ana", "ana@x.com")
    olga = Usuario("Olga", "olga@x.com", papel=PapelUsuario.OPERADOR_CAMPO)
    a, b = Estacao(1, "A", "Rua", 5), Estacao(2, "B", "Rua", 5)
    bike = Bicicleta(1, "QR")
    memoria.estacoes.update({1: a, 2: b})
    memoria.bicicletas[1] = bike
    for _ in range(3):
        loc = repository_locacao.create(ana, bike, a)
        loc.encerrar_locacao(b, agora=loc.data_hora_inicio + timedelta(minutes=5))
    for descricao in ("Freio", "Pneu"):
        repository_avaria.padrao.salvar(ReporteAvaria(bike, ana, descricao))
    for _ in range(2):
        r = RedistribuicaoFrota(olga, b, a)
        r.bicicletas.append(bike)
        r.data_hora = datetime(2026, 1, 1, tzinfo=UTC)
        repository_redistribuicao.salvar(r)
    return ana, olga, a, b, bike


def test_os_10_derivados_devolvem_colecao_consultavel():
    ana, olga, a, b, bike = _cenario_em_memoria()
    donos = {"Usuario": ana, "Estacao": a, "Bicicleta": bike}
    assert len(RELACOES) == 10
    for relacao in RELACOES:
        classe, atributo = relacao.split(".")
        colecao = getattr(donos[classe], atributo)
        assert isinstance(colecao, ColecaoConsultavel), relacao
        assert not hasattr(type(donos[classe]), "_" + atributo)  # nada guardado


def test_derivados_contam_e_paginam():
    ana, olga, a, b, bike = _cenario_em_memoria()
    assert (ana.locacoes.contar(), ana.reportes_avaria.contar(), ana.redistribuicoes.contar()) == (3, 2, 0)
    assert olga.redistribuicoes.contar() == 2
    assert (a.locacoes_origem.contar(), a.locacoes_destino.contar()) == (3, 0)
    assert (b.locacoes_destino.contar(), b.redistribuicoes_origem.contar()) == (3, 2)
    assert (a.redistribuicoes_destino.contar(), a.redistribuicoes_origem.contar()) == (2, 0)
    assert (bike.locacoes.contar(), bike.reportes_avaria.contar(), bike.redistribuicoes.contar()) == (3, 2, 2)

    todas = [l.id for l in ana.locacoes.listar()]
    assert todas == [1, 2, 3]
    assert [l.id for l in ana.locacoes.listar(limite=2)] == [1, 2]
    assert [l.id for l in ana.locacoes.listar(limite=2, deslocamento=2)] == [3]
    assert ana.locacoes.listar(limite=5, deslocamento=10) == []


def test_derivados_refletem_dados_novos_sem_lista_guardada():
    ana, olga, a, b, bike = _cenario_em_memoria()
    antes = ana.locacoes.contar()
    repository_locacao.create(ana, bike, a)
    assert ana.locacoes.contar() == antes + 1


# --- PostgreSQL: as 3 derivadas que leem tabelas da trilha A ------------------
def test_derivados_de_redistribuicao_por_sql_no_postgres(banco_teste):
    from sqlalchemy import text

    from dominio.redistribuicao import service as redistribuicao_service
    from servicos_tecnicos.banco_de_dados.postgres.consultas import ColecaoSQL
    from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

    with banco_teste.begin() as c:
        c.execute(text("TRUNCATE redistribuicao_item, redistribuicao_frota, evento_auditoria, "
                       "bicicleta, estacao, usuario RESTART IDENTITY CASCADE"))
    repos = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())
    fabrica.definir_repositorios(repos)
    olga = repos.usuario.create(Usuario("Olga", "olga@x.com", papel=PapelUsuario.OPERADOR_CAMPO))
    a = repos.estacao.create("A", "Rua", 0, 0, 5)
    b = repos.estacao.create("B", "Rua", 0, 0, 5)
    bikes = [repos.bicicleta.create(a) for _ in range(3)]
    for bike in bikes:  # três redistribuições A -> B, uma por bicicleta
        redistribuicao_service.redistribuir(olga, a.id, b.id, [bike.id])

    assert isinstance(a.redistribuicoes_origem, ColecaoSQL)
    assert (a.redistribuicoes_origem.contar(), b.redistribuicoes_destino.contar(),
            a.redistribuicoes_destino.contar()) == (3, 3, 0)
    assert [r.id for r in a.redistribuicoes_origem.listar(limite=2, deslocamento=1)] == [2, 3]
    assert [r.id for r in bikes[1].redistribuicoes.listar()] == [2]
    assert olga.redistribuicoes.contar() == 3  # Usuario.redistribuicoes por SQL ([C16])
    assert a.locacoes_origem.contar() == 0  # sem tabela ainda: provedor em memória

    with banco_teste.begin() as c:
        c.execute(text("TRUNCATE redistribuicao_item, redistribuicao_frota, evento_auditoria, "
                       "bicicleta, estacao, usuario RESTART IDENTITY CASCADE"))
    memoria.usuarios.clear()
