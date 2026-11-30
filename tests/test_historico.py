"""
tests/test_historico.py
-------------------------
[B14] HU 4: histórico de corridas do ciclista (GET /webclient/locacoes),
da mais recente para a mais antiga, paginado, só as do próprio ciclista.
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.locacao import service as locacao_service
from dominio.pagamento import service as pagamento_service
from dominio.pagamento.schemas import CartaoCreate
from dominio.tempo import agora
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.iot import definir_trava
from servicos_tecnicos.iot.mock import ModoTrava, TravaInteligenteMock

ANA, BIA = "ana@x.com", "bia@x.com"
COLECOES = ("usuarios", "estacoes", "bicicletas", "locacoes", "pacotes", "avarias",
            "eventos_auditoria", "pagamentos", "comprovantes")


@pytest.fixture(autouse=True)
def _limpa():
    for nome in COLECOES:
        getattr(memoria, nome).clear()
    memoria._contadores.clear()
    definir_trava(TravaInteligenteMock(ModoTrava.SUCESSO))
    yield
    definir_trava(None)
    for nome in COLECOES:
        getattr(memoria, nome).clear()


def _ciclista(email):
    u = Usuario(email.split("@")[0], email)
    u.definir_senha("123456")
    memoria.usuarios[email] = u
    pagamento_service.vincular_cartao(email, CartaoCreate(
        numero_cartao="4111111111111111", nome_titular="X", validade="12/99", cvv="123"))


def _estacoes():
    a = estacao_service.criar_estacao(EstacaoCreate(nome="Centro", endereco="Rua", latitude=0, longitude=0,
                                                    capacidade_total=10))
    b = estacao_service.criar_estacao(EstacaoCreate(nome="Praia", endereco="Rua", latitude=0.01, longitude=0,
                                                    capacidade_total=10))
    return a, b


def _corrida(email, origem, destino, ha_minutos, encerrar=True):
    bike = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=origem.id))
    loc = locacao_service.iniciar_locacao(email, bike.qr_code)
    loc.data_hora_inicio = agora() - timedelta(minutes=ha_minutos)
    if encerrar:
        locacao_service.encerrar_locacao(email, destino.id, agora=loc.data_hora_inicio + timedelta(minutes=3))
    return loc


# --- Service -------------------------------------------------------------------
def test_ordem_da_mais_recente_para_a_mais_antiga():
    _ciclista(ANA)
    a, b = _estacoes()
    antiga = _corrida(ANA, a, b, ha_minutos=120)
    media = _corrida(ANA, b, a, ha_minutos=60)
    recente = _corrida(ANA, a, b, ha_minutos=10)
    historico = locacao_service.listar_historico(ANA)
    assert [h.locacao_id for h in historico] == [recente.id, media.id, antiga.id]
    primeira = historico[0]
    assert (primeira.estacao_origem_nome, primeira.estacao_destino_nome) == ("Centro", "Praia")
    assert primeira.duracao_minutos == 3 and primeira.valor_total > 0
    assert primeira.pagamento_status == "APROVADO" and primeira.cobranca_pendente is False
    assert primeira.comprovante_id is not None


def test_cada_ciclista_ve_so_as_suas():
    _ciclista(ANA)
    _ciclista(BIA)
    a, b = _estacoes()
    da_ana = _corrida(ANA, a, b, ha_minutos=30)
    da_bia = _corrida(BIA, a, b, ha_minutos=20)
    assert [h.locacao_id for h in locacao_service.listar_historico(ANA)] == [da_ana.id]
    assert [h.locacao_id for h in locacao_service.listar_historico(BIA)] == [da_bia.id]


def test_corrida_em_andamento_nao_aparece_como_encerrada():
    _ciclista(ANA)
    a, b = _estacoes()
    _corrida(ANA, a, b, ha_minutos=60)
    andando = _corrida(ANA, a, b, ha_minutos=5, encerrar=False)
    primeira = locacao_service.listar_historico(ANA)[0]
    assert primeira.locacao_id == andando.id and primeira.em_andamento is True
    assert primeira.data_hora_fim is None and primeira.estacao_destino_nome is None
    assert primeira.valor_total is None and primeira.comprovante_id is None
    assert primeira.cobranca_pendente is False


def test_paginacao():
    _ciclista(ANA)
    a, b = _estacoes()
    ids = [_corrida(ANA, a, b, ha_minutos=100 - i).id for i in range(5)]  # a última é a mais recente
    assert [h.locacao_id for h in locacao_service.listar_historico(ANA, 2, 0)] == ids[::-1][:2]
    assert [h.locacao_id for h in locacao_service.listar_historico(ANA, 2, 2)] == ids[::-1][2:4]
    assert [h.locacao_id for h in locacao_service.listar_historico(ANA, 2, 4)] == ids[::-1][4:]
    assert locacao_service.listar_historico(ANA, 2, 10) == []


def test_cobranca_pendente_quando_o_pagamento_nao_foi_aprovado():
    _ciclista(ANA)
    a, b = _estacoes()
    loc = _corrida(ANA, a, b, ha_minutos=30)
    loc.ultimo_pagamento().status = "RECUSADO"
    assert locacao_service.listar_historico(ANA)[0].cobranca_pendente is True


# --- Rotas ---------------------------------------------------------------------
def _entrar(api, email):
    r = api.post("/webclient/login", data={"username": email, "password": "123456"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_rota_do_historico_e_comprovante_de_outra_pessoa_404():
    _ciclista(ANA)
    _ciclista(BIA)
    a, b = _estacoes()
    da_ana = _corrida(ANA, a, b, ha_minutos=30)
    api = TestClient(app)
    ana, bia = _entrar(api, ANA), _entrar(api, BIA)

    r = api.get("/webclient/locacoes", headers=ana)
    assert r.status_code == 200
    [item] = r.json()
    assert set(item) == {"locacao_id", "data_hora_inicio", "data_hora_fim", "em_andamento",
                         "estacao_origem_nome", "estacao_destino_nome", "duracao_minutos",
                         "valor_total", "pagamento_status", "cobranca_pendente", "comprovante_id"}
    assert api.get("/webclient/locacoes", headers=bia).json() == []
    assert api.get(f"/webclient/locacoes/{da_ana.id}/comprovante", headers=ana).status_code == 200
    assert api.get(f"/webclient/locacoes/{da_ana.id}/comprovante", headers=bia).status_code == 404


def test_rota_exige_login_e_valida_a_paginacao():
    _ciclista(ANA)
    api = TestClient(app)
    assert api.get("/webclient/locacoes").status_code == 401
    ana = _entrar(api, ANA)
    assert api.get("/webclient/locacoes", params={"limite": 0}, headers=ana).status_code == 422
    assert api.get("/webclient/locacoes", params={"limite": 101}, headers=ana).status_code == 422
    assert api.get("/webclient/locacoes", params={"offset": -1}, headers=ana).status_code == 422
    assert api.get("/webclient/locacoes", params={"limite": 100, "offset": 0}, headers=ana).status_code == 200


# --- PostgreSQL ------------------------------------------------------------------
def test_list_by_usuario_no_postgres(banco_teste):
    import dataclasses

    from sqlalchemy import text

    from servicos_tecnicos.banco_de_dados import fabrica
    from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

    tabelas = ("comprovante_viagem, reporte_avaria, pagamento, locacao, pacote_minutos, cartao, "
               "redistribuicao_item, redistribuicao_frota, evento_auditoria, bicicleta, estacao, usuario")
    with banco_teste.begin() as c:
        c.execute(text(f"TRUNCATE {tabelas} RESTART IDENTITY CASCADE"))
    repos = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())
    fabrica.definir_repositorios(repos)
    try:
        for email in (ANA, BIA):
            u = Usuario(email.split("@")[0], email)
            repos.usuario.create(u)
            pagamento_service.vincular_cartao(email, CartaoCreate(
                numero_cartao="4111111111111111", nome_titular="X", validade="12/99", cvv="123"))
        a, b = _estacoes()
        ids = [_corrida(ANA, a, b, ha_minutos=50 - i).id for i in range(3)]
        _corrida(BIA, a, b, ha_minutos=5)
        recarregados = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())
        fabrica.definir_repositorios(recarregados)
        historico = locacao_service.listar_historico(ANA, 2, 0)
        assert [h.locacao_id for h in historico] == ids[::-1][:2]
        assert historico[0].pagamento_status == "APROVADO" and historico[0].comprovante_id is not None
        assert [h.locacao_id for h in locacao_service.listar_historico(ANA, 2, 2)] == ids[:1]
    finally:
        fabrica.definir_repositorios(None)
        with banco_teste.begin() as c:
            c.execute(text(f"TRUNCATE {tabelas} RESTART IDENTITY CASCADE"))
