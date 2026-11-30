"""
tests/test_redistribuicao.py
------------------------------
[A8] HU 1: o operador de campo move um lote de bicicletas entre estações.

Classe RedistribuicaoFrota (regras do lote), RepositorioRedistribuicao
(com a tabela de associação REDISTRIBUICAO_ITEM), o service e as rotas
POST/GET /adminweb/redistribuicoes.
"""

from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from apresentacao import adminweb
from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.redistribuicao import service as redistribuicao_service
from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import fabrica, memoria, repository_redistribuicao
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusBicicleta,
    StatusEstacao,
)
from dominio.tempo import UTC

OPERADOR = Usuario("Olga", "op@x.com", papel=PapelUsuario.OPERADOR_CAMPO)

COLECOES = (
    "usuarios", "estacoes", "bicicletas", "locacoes", "cartoes", "pacotes",
    "avarias", "eventos_auditoria", "pagamentos", "comprovantes",
    "redistribuicoes", "redistribuicao_itens",
)


@pytest.fixture(autouse=True)
def _limpa():
    for nome in COLECOES:
        getattr(memoria, nome).clear()
    memoria._contadores.clear()
    yield
    fabrica.definir_repositorios(None)
    for nome in COLECOES:
        getattr(memoria, nome).clear()


def _estacao(nome="E", capacidade=5):
    return estacao_service.criar_estacao(
        EstacaoCreate(nome=nome, endereco="Rua", latitude=0, longitude=0,
                      capacidade_total=capacidade)
    )


def _bicicleta(estacao, status=StatusBicicleta.DISPONIVEL):
    b = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=estacao.id))
    b.set_status(status)
    return b


def _codigo(funcao, *args):
    with pytest.raises(HTTPException) as erro:
        funcao(*args)
    return erro.value.status_code


def _ids(estacao):
    return sorted(b.id for b in estacao.bicicletas)


# --- Classe RedistribuicaoFrota --------------------------------------------
def test_construtor_do_diagrama_guarda_operador_origem_e_destino():
    origem, destino = _estacao("A"), _estacao("B")
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    assert (r.operador, r.estacao_origem, r.estacao_destino) == (OPERADOR, origem, destino)
    assert r.id_redistribuicao is None and r.data_hora is None and r.bicicletas == []


def test_origem_igual_ao_destino_e_400():
    estacao = _estacao()
    assert _codigo(RedistribuicaoFrota, OPERADOR, estacao, estacao) == 400


def test_executar_move_o_lote_e_marca_a_data_hora():
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b1)
    r.adicionarBicicleta(b2)

    r.executarTransferencia()

    assert origem.bicicletas == [] and _ids(destino) == [b1.id, b2.id]
    assert b1.estacao is destino and b2.estacao is destino
    assert b1.status == StatusBicicleta.DISPONIVEL
    assert isinstance(r.data_hora, datetime)
    assert (origem.vagas_disponiveis, destino.vagas_disponiveis) == (5, 3)


def test_bicicleta_repetida_no_lote_e_400():
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b)
    assert _codigo(r.adicionarBicicleta, b) == 400


def test_bicicleta_fora_da_origem_e_409():
    origem, destino, outra = _estacao("A"), _estacao("B"), _estacao("C")
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    assert _codigo(r.adicionarBicicleta, _bicicleta(outra)) == 409


@pytest.mark.parametrize(
    "status", [StatusBicicleta.EM_USO, StatusBicicleta.EM_MANUTENCAO, StatusBicicleta.BLOQUEADA]
)
def test_bicicleta_que_nao_esta_disponivel_e_409(status):
    origem, destino = _estacao("A"), _estacao("B")
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    assert _codigo(r.adicionarBicicleta, _bicicleta(origem, status)) == 409


def test_lote_vazio_e_400():
    r = RedistribuicaoFrota(OPERADOR, _estacao("A"), _estacao("B"))
    assert _codigo(r.executarTransferencia) == 400


def test_executar_duas_vezes_e_409():
    origem, destino = _estacao("A"), _estacao("B")
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(_bicicleta(origem))
    r.executarTransferencia()
    assert _codigo(r.executarTransferencia) == 409
    assert _codigo(r.adicionarBicicleta, _bicicleta(destino)) == 409


def test_bicicleta_que_mudou_depois_de_entrar_no_lote_barra_o_lote_inteiro():
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b1)
    r.adicionarBicicleta(b2)
    b2.set_status(StatusBicicleta.BLOQUEADA)

    assert _codigo(r.executarTransferencia) == 409
    assert _ids(origem) == [b1.id, b2.id] and destino.bicicletas == []
    assert r.data_hora is None


def test_destino_sem_vaga_para_o_lote_inteiro_nao_move_nenhuma():
    origem, destino = _estacao("A"), _estacao("B", capacidade=1)
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b1)
    r.adicionarBicicleta(b2)

    assert _codigo(r.executarTransferencia) == 409
    assert _ids(origem) == [b1.id, b2.id] and destino.bicicletas == []


@pytest.mark.parametrize("qual", ["origem", "destino"])
@pytest.mark.parametrize("status", [StatusEstacao.BLOQUEADA, StatusEstacao.EM_MANUTENCAO])
def test_estacao_nao_operacional_nao_move_nenhuma(qual, status):
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b)
    (origem if qual == "origem" else destino).set_status(status)

    assert _codigo(r.executarTransferencia) == 409
    assert _ids(origem) == [b.id] and destino.bicicletas == []


# --- Repositório e REDISTRIBUICAO_ITEM --------------------------------------
def test_salvar_gera_id_e_grava_um_item_por_bicicleta():
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    r = RedistribuicaoFrota(OPERADOR, origem, destino)
    r.adicionarBicicleta(b1)
    r.adicionarBicicleta(b2)
    r.executarTransferencia()

    repository_redistribuicao.padrao.salvar(r)
    repository_redistribuicao.padrao.salvar(r)  # de novo: não duplica

    assert r.id_redistribuicao == 1
    assert repository_redistribuicao.get_by_id(1) is r
    assert repository_redistribuicao.list_all() == [r]
    assert memoria.redistribuicao_itens == {(1, b1.id), (1, b2.id)}


def test_fabrica_entrega_o_repositorio_de_redistribuicao():
    assert fabrica.repositorios().redistribuicao is repository_redistribuicao.padrao


# --- Service ----------------------------------------------------------------
def test_service_move_salva_e_registra_quem_quando_e_quais():
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)

    r = redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b1.id, b2.id])

    salvo = fabrica.repositorios().redistribuicao.get_by_id(r.id)
    assert salvo is r and r.operador is OPERADOR and r.data_hora is not None
    assert (r.estacao_origem, r.estacao_destino) == (origem, destino)
    assert [b.id for b in r.bicicletas] == [b1.id, b2.id]
    assert estacao_service.vagas_disponiveis(origem) == 5
    assert estacao_service.vagas_disponiveis(destino) == 3


def test_service_mover_nao_gera_evento_de_auditoria():
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    memoria.eventos_auditoria.clear()
    redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b.id])
    assert memoria.eventos_auditoria == {}


def test_service_bicicleta_inexistente_e_404_sem_mover():
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    codigo = _codigo(redistribuicao_service.redistribuir, OPERADOR, origem.id, destino.id, [b.id, 999])
    assert codigo == 404
    assert _ids(origem) == [b.id] and redistribuicao_service.listar() == []


def test_service_estacao_inexistente_e_404():
    origem = _estacao("A")
    b = _bicicleta(origem)
    assert _codigo(redistribuicao_service.redistribuir, OPERADOR, origem.id, 999, [b.id]) == 404
    assert _codigo(redistribuicao_service.redistribuir, OPERADOR, 999, origem.id, [b.id]) == 404


def test_service_lote_recusado_nao_salva_nada():
    origem, destino = _estacao("A"), _estacao("B")
    ok, ruim = _bicicleta(origem), _bicicleta(origem, StatusBicicleta.EM_MANUTENCAO)
    codigo = _codigo(redistribuicao_service.redistribuir, OPERADOR, origem.id, destino.id, [ok.id, ruim.id])
    assert codigo == 409
    assert _ids(origem) == [ok.id, ruim.id] and destino.bicicletas == []
    assert redistribuicao_service.listar() == [] and memoria.redistribuicao_itens == set()


def test_listar_traz_as_mais_recentes_primeiro():
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    primeira = redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b1.id])
    segunda = redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b2.id])
    primeira.data_hora = datetime(2026, 1, 1, tzinfo=UTC)
    assert redistribuicao_service.listar() == [segunda, primeira]


# --- Rotas ------------------------------------------------------------------
@pytest.fixture
def api():
    return TestClient(app)


def _entrar(api, caminho, email):
    r = api.post(caminho, data={"username": email, "password": "123456"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def tokens(api):
    """Administrador, operador e ciclista logados."""
    api.post(
        "/adminweb/register",
        json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
        headers={"X-Admin-Secret": adminweb.ADMIN_SECRET},
    )
    admin = _entrar(api, "/adminweb/login", "ana@x.com")
    r = api.post(
        "/adminweb/operadores",
        json={"nome": "Olga", "email": "olga@x.com", "senha": "123456"},
        headers=admin,
    )
    assert r.status_code == 201, r.text
    r = api.post(
        "/webclient/register",
        json={"nome": "Cid", "email": "cid@x.com", "senha": "123456",
              "cpf": "529.982.247-25", "telefone": "(48) 99999-8888"},
    )
    assert r.status_code == 201, r.text
    return {
        "admin": admin,
        "operador": _entrar(api, "/adminweb/login", "olga@x.com"),
        "ciclista": _entrar(api, "/webclient/login", "cid@x.com"),
    }


def _corpo(origem, destino, *bicicletas):
    return {
        "estacao_origem_id": origem.id,
        "estacao_destino_id": destino.id,
        "bicicleta_ids": [b.id for b in bicicletas],
    }


@pytest.mark.parametrize("quem", ["admin", "ciclista"])
def test_post_so_o_operador_pode(api, tokens, quem):
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    r = api.post("/adminweb/redistribuicoes", json=_corpo(origem, destino, b), headers=tokens[quem])
    assert r.status_code == 403
    assert _ids(origem) == [b.id]


def test_post_sem_login_e_401(api):
    assert api.post("/adminweb/redistribuicoes", json={}).status_code == 401


def test_post_do_operador_move_e_devolve_o_registro(api, tokens):
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)
    r = api.post(
        "/adminweb/redistribuicoes", json=_corpo(origem, destino, b1, b2), headers=tokens["operador"]
    )
    assert r.status_code == 201, r.text
    corpo = r.json()
    assert corpo["operador_email"] == "olga@x.com"
    assert (corpo["estacao_origem_id"], corpo["estacao_destino_id"]) == (origem.id, destino.id)
    assert corpo["bicicleta_ids"] == [b1.id, b2.id] and corpo["data_hora"]

    estacoes = {e["id"]: e for e in api.get("/adminweb/estacoes", headers=tokens["operador"]).json()}
    assert estacoes[origem.id]["vagas_disponiveis"] == 5
    assert estacoes[destino.id]["vagas_disponiveis"] == 3


def test_post_lote_recusado_inteiro(api, tokens):
    origem, destino = _estacao("A"), _estacao("B")
    ok, em_uso = _bicicleta(origem), _bicicleta(origem, StatusBicicleta.EM_USO)
    r = api.post(
        "/adminweb/redistribuicoes", json=_corpo(origem, destino, ok, em_uso), headers=tokens["operador"]
    )
    assert r.status_code == 409 and r.json()["detail"]
    assert _ids(origem) == [ok.id, em_uso.id] and destino.bicicletas == []


def test_post_lote_vazio_e_422(api, tokens):
    origem, destino = _estacao("A"), _estacao("B")
    r = api.post("/adminweb/redistribuicoes", json=_corpo(origem, destino), headers=tokens["operador"])
    assert r.status_code == 422


@pytest.mark.parametrize("quem, codigo", [("admin", 200), ("operador", 200), ("ciclista", 403)])
def test_get_historico_da_equipe(api, tokens, quem, codigo):
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b.id])
    r = api.get("/adminweb/redistribuicoes", headers=tokens[quem])
    assert r.status_code == codigo
    if codigo == 200:
        assert [i["bicicleta_ids"] for i in r.json()] == [[b.id]]
