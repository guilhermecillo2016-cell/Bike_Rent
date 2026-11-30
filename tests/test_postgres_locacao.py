"""
tests/test_postgres_locacao.py
--------------------------------
[B19] Tabelas e repositórios PostgreSQL de Locacao, ComprovanteViagem e
ReporteAvaria (banco bike_rent_test; ignorados sem DATABASE_URL).

Round-trip: a corrida é feita pelos services com tudo no PostgreSQL e depois
recarregada de um mapa de identidade vazio (como depois de reiniciar).
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from dominio import tamanhos
from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.comprovante import service as comprovante_service
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.locacao import service as locacao_service
from dominio.pagamento import service as pagamento_service
from dominio.pagamento.schemas import CartaoCreate
from dominio.tempo import agora
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import fabrica
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusAvaria,
    StatusBicicleta,
    StatusPagamento,
)
from servicos_tecnicos.banco_de_dados.postgres.consultas import ColecaoSQL
from servicos_tecnicos.iot import definir_trava
from servicos_tecnicos.iot.mock import ModoTrava, TravaInteligenteMock
from tests.test_postgres_frota import _recarregar, pg  # noqa: F401

EMAIL = "cid@x.com"

COLUNAS = {
    "locacao": {
        "id": ("INTEGER", None), "data_hora_inicio": ("TIMESTAMP", None),
        "data_hora_fim": ("TIMESTAMP", None), "minutos_pacote": ("INTEGER", None),
        "valor_total": ("NUMERIC(10, 2)", None), "duracao_minutos": ("INTEGER", None),
        "usuario_id": ("INTEGER", None), "bicicleta_id": ("INTEGER", None),
        "estacao_origem_id": ("INTEGER", None), "estacao_destino_id": ("INTEGER", None),
    },
    "comprovante_viagem": {
        "id": ("INTEGER", None), "data_emissao": ("TIMESTAMP", None),
        "resumo_trajeto": ("TEXT", None), "tarifa_aplicada": ("NUMERIC(10, 2)", None),
        "locacao_id": ("INTEGER", None), "pagamento_id": ("INTEGER", None),
    },
    "reporte_avaria": {
        "id": ("INTEGER", None), "descricao": ("VARCHAR", tamanhos.AVARIA_DESCRICAO),
        "data_hora": ("TIMESTAMP", None), "status": ("VARCHAR", tamanhos.AVARIA_STATUS),
        "bicicleta_id": ("INTEGER", None), "usuario_id": ("INTEGER", None),
    },
}


@pytest.fixture
def trava():
    definir_trava(TravaInteligenteMock(ModoTrava.SUCESSO))
    yield
    definir_trava(None)


def _estacao(nome, lat=0.0):
    return estacao_service.criar_estacao(
        EstacaoCreate(nome=nome, endereco="Rua", latitude=lat, longitude=0, capacidade_total=10))


def _corrida(pg, segundos=125, avaria=None):
    """Ciclista com cartão faz uma corrida Origem -> Destino pelos services."""
    cid = Usuario("Cid", EMAIL, "52998224725", PapelUsuario.CICLISTA)
    pg.usuario.create(cid)
    origem, destino = _estacao("Origem"), _estacao("Destino", 0.01)
    bike = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=origem.id))
    pagamento_service.vincular_cartao(EMAIL, CartaoCreate(
        numero_cartao="4111111111111111", nome_titular="Cid", validade="12/99", cvv="123"))
    loc = locacao_service.iniciar_locacao(EMAIL, bike.qr_code)
    loc.data_hora_inicio = agora() - timedelta(seconds=segundos)
    pg.locacao.salvar(loc)
    locacao_service.encerrar_locacao(EMAIL, destino.id, descricao_avaria=avaria)
    return loc, origem, destino, bike


# --- Esquema ----------------------------------------------------------------
@pytest.mark.parametrize("tabela", sorted(COLUNAS))
def test_colunas_tipos_e_tamanhos_iguais_ao_pdf(banco_teste, tabela):
    colunas = {c["name"]: c["type"] for c in inspect(banco_teste).get_columns(tabela)}
    assert set(colunas) == set(COLUNAS[tabela])
    for nome, (tipo, tamanho) in COLUNAS[tabela].items():
        assert str(colunas[nome]).startswith(tipo), (nome, str(colunas[nome]))
        if tamanho is not None:
            assert colunas[nome].length == tamanho, nome


def test_chaves_estrangeiras_e_indices(banco_teste):
    insp = inspect(banco_teste)
    fks = {(t, tuple(fk["constrained_columns"]), fk["referred_table"])
           for t in COLUNAS for fk in insp.get_foreign_keys(t)}
    assert fks == {
        ("locacao", ("usuario_id",), "usuario"), ("locacao", ("bicicleta_id",), "bicicleta"),
        ("locacao", ("estacao_origem_id",), "estacao"), ("locacao", ("estacao_destino_id",), "estacao"),
        ("comprovante_viagem", ("locacao_id",), "locacao"),
        ("comprovante_viagem", ("pagamento_id",), "pagamento"),
        ("reporte_avaria", ("bicicleta_id",), "bicicleta"), ("reporte_avaria", ("usuario_id",), "usuario"),
    }
    indices = {i["name"] for t in ("locacao", "reporte_avaria") for i in insp.get_indexes(t)}
    assert {"ix_locacao_usuario_id", "ix_locacao_bicicleta_id", "ix_locacao_estacao_origem_id",
            "ix_locacao_estacao_destino_id", "ix_locacao_ativa_por_usuario",
            "ix_locacao_data_hora_inicio", "ix_reporte_avaria_usuario_id",
            "ix_reporte_avaria_bicicleta_id"} <= indices


# --- Round-trip --------------------------------------------------------------
def test_corrida_volta_do_banco_com_as_associacoes(pg, trava):
    loc, origem, destino, bike = _corrida(pg)

    repos = _recarregar()
    loc2 = repos.locacao.get_by_id(loc.id)
    assert loc2 is not loc
    assert (loc2.usuario.email, loc2.bicicleta.id, loc2.estacao_origem.nome, loc2.estacao_destino.nome) == (
        EMAIL, bike.id, "Origem", "Destino")
    assert loc2.usuario is repos.usuario.get_by_email(EMAIL)
    assert loc2.bicicleta is repos.bicicleta.get_by_id(bike.id)
    assert loc2.em_andamento is False and loc2.duracao_minutos == 3
    assert loc2.valor_total == loc.valor_total and isinstance(loc2.valor_total, Decimal)
    [pagamento] = loc2.pagamentos
    assert pagamento.locacao is loc2 and pagamento.status == StatusPagamento.APROVADO
    assert repos.pagamento.get_by_id(pagamento.id) is pagamento
    comprovante = loc2.comprovante
    assert comprovante.pagamento is pagamento and pagamento.comprovantes == [comprovante]
    assert comprovante.resumo_trajeto == "Origem → Destino"
    assert repos.comprovante.get_by_locacao(loc.id) is comprovante


def test_comprovante_pelo_service_depois_de_recarregar(pg, trava):
    loc, *_ = _corrida(pg)
    _recarregar()
    publico = comprovante_service.obter_do_ciclista(loc.id, EMAIL)
    assert publico.trajeto == "Origem → Destino" and "final 1111" in publico.metodo_pagamento


def test_corrida_ativa_do_usuario(pg, trava):
    pg.usuario.create(Usuario("Cid", EMAIL, "52998224725"))
    origem = _estacao("Origem")
    bike = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=origem.id))
    pagamento_service.vincular_cartao(EMAIL, CartaoCreate(
        numero_cartao="4111111111111111", nome_titular="Cid", validade="12/99", cvv="123"))
    loc = locacao_service.iniciar_locacao(EMAIL, bike.qr_code)
    ativa = _recarregar().locacao.get_ativa_by_usuario(EMAIL)
    assert ativa.id == loc.id and ativa.em_andamento
    assert ativa.bicicleta.status == StatusBicicleta.EM_USO


def test_avaria_volta_do_banco(pg, trava):
    loc, origem, destino, bike = _corrida(pg, avaria="Pneu furado")
    repos = _recarregar()
    [avaria] = repos.avaria.list_by_bicicleta(bike.id)
    assert (avaria.descricao, avaria.status, avaria.usuario.email) == ("Pneu furado", StatusAvaria.PENDENTE, EMAIL)
    assert avaria.bicicleta is repos.bicicleta.get_by_id(bike.id)
    assert avaria.bicicleta.status == StatusBicicleta.EM_MANUTENCAO
    assert repos.avaria.get_by_id(avaria.id) is avaria and repos.avaria.list_all() == [avaria]


def test_um_comprovante_por_locacao(pg, trava, banco_teste):
    loc, *_ = _corrida(pg)
    with pytest.raises(IntegrityError):
        with banco_teste.begin() as c:
            c.execute(text("INSERT INTO comprovante_viagem (data_emissao, resumo_trajeto, tarifa_aplicada, "
                           "locacao_id) VALUES (now(), 'x', 0, :l)"), {"l": loc.id})


# --- Os 10 derivados por SQL ------------------------------------------------
def test_os_10_derivados_respondem_por_sql(pg, trava):
    loc, origem, destino, bike = _corrida(pg, avaria="Freio")
    repos = _recarregar()
    cid = repos.usuario.get_by_email(EMAIL)
    origem, destino, bike = (repos.estacao.get_by_id(origem.id), repos.estacao.get_by_id(destino.id),
                             repos.bicicleta.get_by_id(bike.id))
    colecoes = {
        "Usuario.locacoes": cid.locacoes, "Usuario.reportes_avaria": cid.reportes_avaria,
        "Usuario.redistribuicoes": cid.redistribuicoes,
        "Estacao.locacoes_origem": origem.locacoes_origem, "Estacao.locacoes_destino": destino.locacoes_destino,
        "Estacao.redistribuicoes_origem": origem.redistribuicoes_origem,
        "Estacao.redistribuicoes_destino": origem.redistribuicoes_destino,
        "Bicicleta.locacoes": bike.locacoes, "Bicicleta.reportes_avaria": bike.reportes_avaria,
        "Bicicleta.redistribuicoes": bike.redistribuicoes,
    }
    assert all(isinstance(c, ColecaoSQL) for c in colecoes.values())
    contagens = {nome: c.contar() for nome, c in colecoes.items()}
    assert contagens == {
        "Usuario.locacoes": 1, "Usuario.reportes_avaria": 1, "Usuario.redistribuicoes": 0,
        "Estacao.locacoes_origem": 1, "Estacao.locacoes_destino": 1,
        "Estacao.redistribuicoes_origem": 0, "Estacao.redistribuicoes_destino": 0,
        "Bicicleta.locacoes": 1, "Bicicleta.reportes_avaria": 1, "Bicicleta.redistribuicoes": 0,
    }
    assert cid.locacoes.listar(limite=1)[0] is repos.locacao.get_by_id(loc.id)
    assert origem.locacoes_origem.listar(limite=1, deslocamento=1) == []


# --- Pela API ----------------------------------------------------------------
def test_corrida_inteira_pela_api_no_postgres(pg, trava):
    from fastapi.testclient import TestClient

    from apresentacao import adminweb
    from main import app

    api = TestClient(app)
    api.post("/adminweb/register", json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
             headers={"X-Admin-Secret": adminweb.ADMIN_SECRET})
    adm = {"Authorization": "Bearer " + api.post("/adminweb/login", data={
        "username": "ana@x.com", "password": "123456"}).json()["access_token"]}
    a = api.post("/adminweb/estacoes", json={"nome": "A", "endereco": "Rua", "latitude": 0,
                 "longitude": 0, "capacidade_total": 3}, headers=adm).json()
    b = api.post("/adminweb/estacoes", json={"nome": "B", "endereco": "Rua", "latitude": 0.01,
                 "longitude": 0, "capacidade_total": 3}, headers=adm).json()
    bike = api.post("/adminweb/bicicletas", json={"estacao_id": a["id"]}, headers=adm).json()
    api.post("/webclient/register", json={"nome": "Cid", "email": EMAIL, "senha": "123456",
                                          "cpf": "529.982.247-25", "telefone": "48999999999"})
    cid = {"Authorization": "Bearer " + api.post("/webclient/login", data={
        "username": EMAIL, "password": "123456"}).json()["access_token"]}
    api.post("/webclient/pagamentos", json={"numero_cartao": "4111111111111111", "nome_titular": "Cid",
                                            "validade": "12/30", "cvv": "123"}, headers=cid)
    r = api.post("/webclient/locacoes", json={"qr_code": bike["qr_code"]}, headers=cid)
    assert r.status_code in (200, 201), r.text
    r = api.post("/webclient/locacoes/encerrar", json={"estacao_id": b["id"]}, headers=cid)
    assert r.status_code == 200, r.text
    encerrada = r.json()

    _recarregar()
    c = api.get(f"/webclient/locacoes/{encerrada['locacao_id']}/comprovante", headers=cid)
    assert c.status_code == 200, c.text
    assert c.json()["trajeto"] == "A → B"
