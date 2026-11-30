"""
tests/test_postgres_frota.py
------------------------------
[A17] Tabelas e repositórios PostgreSQL de Estacao, Bicicleta,
EventoAuditoria, RedistribuicaoFrota e REDISTRIBUICAO_ITEM, no banco
bike_rent_test (ignorados sem DATABASE_URL).

"Recarregar" = um conjunto novo de repositórios (mapa de identidade vazio),
como depois de reiniciar a aplicação: tudo vem do banco.
"""

import dataclasses
from datetime import timedelta

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from dominio import tamanhos
from dominio.auditoria import service as auditoria_service
from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.bicicleta import Bicicleta
from dominio.bicicleta.estados_bicicleta import (
    Bloqueada,
    Disponivel,
    EmManutencao,
    EmUso,
)
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.redistribuicao import service as redistribuicao_service
from dominio.tempo import agora
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import fabrica, memoria
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusBicicleta,
    StatusEstacao,
)
from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

TABELAS_A = ("redistribuicao_item", "redistribuicao_frota", "evento_auditoria",
             "bicicleta", "estacao", "pagamento", "pacote_minutos", "cartao", "usuario",
             "comprovante_viagem", "reporte_avaria", "locacao")
OPERADOR = Usuario("Olga", "olga@x.com", papel=PapelUsuario.OPERADOR_CAMPO)


def _limpar_banco(engine):
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {', '.join(TABELAS_A)} RESTART IDENTITY CASCADE"))


def _usar_postgres():
    """Repositórios da trilha A no PostgreSQL (mapa novo), o resto em memória."""
    repos = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())
    fabrica.definir_repositorios(repos)
    return repos


@pytest.fixture
def pg(banco_teste):
    _limpar_banco(banco_teste)
    memoria.usuarios.clear()
    memoria._contadores.clear()
    repos = _usar_postgres()
    OPERADOR.id_usuario = None
    repos.usuario.salvar(OPERADOR)  # USUARIO no PostgreSQL ([C16]): ganha id_usuario
    yield repos
    fabrica.definir_repositorios(None)
    memoria.usuarios.clear()
    _limpar_banco(banco_teste)


def _recarregar():
    return _usar_postgres()


def _estacao(nome="Centro", capacidade=5):
    return estacao_service.criar_estacao(
        EstacaoCreate(nome=nome, endereco="Rua A", latitude=-27.6, longitude=-48.5,
                      capacidade_total=capacidade)
    )


def _bicicleta(estacao):
    return bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=estacao.id))


# --- Esquema igual ao PDF ----------------------------------------------------
COLUNAS = {
    "estacao": {
        "id": ("INTEGER", None), "nome": ("VARCHAR", tamanhos.ESTACAO_NOME),
        "endereco": ("VARCHAR", tamanhos.ESTACAO_ENDERECO), "capacidade_total": ("INTEGER", None),
        "status": ("VARCHAR", tamanhos.ESTACAO_STATUS),
        "latitude": ("DOUBLE PRECISION", None), "longitude": ("DOUBLE PRECISION", None),
    },
    "bicicleta": {
        "id": ("INTEGER", None), "qr_code": ("VARCHAR", tamanhos.BICICLETA_QR_CODE),
        "status": ("VARCHAR", tamanhos.BICICLETA_STATUS), "bloqueio_pendente": ("BOOLEAN", None),
        "estacao_id": ("INTEGER", None),
    },
    "evento_auditoria": {
        "id": ("INTEGER", None), "data_hora": ("TIMESTAMP", None),
        "usuario_email": ("VARCHAR", tamanhos.AUDITORIA_USUARIO_EMAIL),
        "tipo_entidade": ("VARCHAR", tamanhos.AUDITORIA_TIPO_ENTIDADE),
        "entidade_id": ("INTEGER", None),
        "status_anterior": ("VARCHAR", tamanhos.AUDITORIA_STATUS),
        "status_novo": ("VARCHAR", tamanhos.AUDITORIA_STATUS),
    },
    "redistribuicao_frota": {
        "id": ("INTEGER", None), "data_hora": ("TIMESTAMP", None), "operador_id": ("INTEGER", None),
        "estacao_origem_id": ("INTEGER", None), "estacao_destino_id": ("INTEGER", None),
    },
    "redistribuicao_item": {"redistribuicao_id": ("INTEGER", None), "bicicleta_id": ("INTEGER", None)},
}


@pytest.mark.parametrize("tabela", sorted(COLUNAS))
def test_colunas_tipos_e_tamanhos_iguais_ao_pdf(banco_teste, tabela):
    colunas = {c["name"]: c["type"] for c in inspect(banco_teste).get_columns(tabela)}
    assert set(colunas) == set(COLUNAS[tabela])
    for nome, (tipo, tamanho) in COLUNAS[tabela].items():
        assert str(colunas[nome]).startswith(tipo), (nome, str(colunas[nome]))
        if tamanho is not None:
            assert colunas[nome].length == tamanho, nome


def test_horarios_sao_timestamptz(banco_teste):
    for tabela in ("evento_auditoria", "redistribuicao_frota"):
        tipo = {c["name"]: c["type"] for c in inspect(banco_teste).get_columns(tabela)}["data_hora"]
        assert tipo.timezone is True


def test_chaves_como_no_pdf(banco_teste):
    insp = inspect(banco_teste)
    for tabela in COLUNAS:
        if tabela != "redistribuicao_item":
            assert insp.get_pk_constraint(tabela)["constrained_columns"] == ["id"]
    assert sorted(insp.get_pk_constraint("redistribuicao_item")["constrained_columns"]) == [
        "bicicleta_id", "redistribuicao_id"]
    fks = {
        (t, tuple(fk["constrained_columns"]), fk["referred_table"])
        for t in COLUNAS for fk in insp.get_foreign_keys(t)
    }
    assert fks == {
        ("bicicleta", ("estacao_id",), "estacao"),
        ("redistribuicao_frota", ("estacao_origem_id",), "estacao"),
        ("redistribuicao_frota", ("estacao_destino_id",), "estacao"),
        ("redistribuicao_item", ("redistribuicao_id",), "redistribuicao_frota"),
        ("redistribuicao_item", ("bicicleta_id",), "bicicleta"),
        ("redistribuicao_frota", ("operador_id",), "usuario"),  # desde a [C16]
    }


# --- Estacao ----------------------------------------------------------------
def test_estacao_gravada_e_recarregada_com_geolocalizacao(pg):
    criada = _estacao()
    assert criada.id == 1
    recarregada = _recarregar().estacao.get_by_id(1)
    assert recarregada is not criada
    assert (recarregada.nome, recarregada.endereco, recarregada.capacidade_total,
            recarregada.status) == ("Centro", "Rua A", 5, StatusEstacao.OPERACIONAL)
    assert (recarregada.latitude, recarregada.longitude) == (-27.6, -48.5)


def test_estacao_com_bicicletas_e_vagas_corretas_depois_de_recarregar(pg):
    centro, praia = _estacao("Centro", 5), _estacao("Praia", 3)
    b1, b2, b3 = _bicicleta(centro), _bicicleta(centro), _bicicleta(praia)
    estacao_service.remover_bicicleta(b2.id)  # b2 sai (em corrida)

    repos = _recarregar()
    centro2, praia2 = repos.estacao.get_by_id(centro.id), repos.estacao.get_by_id(praia.id)
    assert [b.id for b in centro2.bicicletas] == [b1.id]
    assert [b.id for b in praia2.bicicletas] == [b3.id]
    assert (centro2.vagas_disponiveis, praia2.vagas_disponiveis) == (4, 2)
    assert repos.bicicleta.get_by_id(b1.id).estacao is centro2  # associação nos dois lados
    assert repos.bicicleta.get_by_id(b2.id).estacao is None


def test_mesmo_objeto_enquanto_a_aplicacao_roda(pg):
    centro = _estacao()
    b = _bicicleta(centro)
    repos = fabrica.repositorios()
    assert repos.estacao.get_by_id(centro.id) is centro
    assert repos.bicicleta.get_by_id(b.id) is b
    assert repos.bicicleta.get_by_qr(b.qr_code) is b
    assert repos.bicicleta.list_by_estacao(centro.id) == [b]


def test_status_manual_da_estacao_persiste_e_gera_auditoria(pg):
    centro = _estacao()
    estacao_service.alterar_status_manual(centro.id, StatusEstacao.BLOQUEADA, "adm@x.com")
    repos = _recarregar()
    assert repos.estacao.get_by_id(centro.id).status == StatusEstacao.BLOQUEADA
    [evento] = repos.auditoria.list_all()
    assert (evento.tipo_entidade, evento.entidade_id, evento.status_anterior,
            evento.status_novo) == ("ESTACAO", centro.id, "OPERACIONAL", "BLOQUEADA")


# --- Bicicleta e o padrão State --------------------------------------------
@pytest.mark.parametrize(
    "status, classe",
    [
        (StatusBicicleta.DISPONIVEL, Disponivel),
        (StatusBicicleta.EM_USO, EmUso),
        (StatusBicicleta.EM_MANUTENCAO, EmManutencao),
        (StatusBicicleta.BLOQUEADA, Bloqueada),
    ],
)
def test_bicicleta_recarregada_com_o_estado_certo(pg, status, classe):
    b = _bicicleta(_estacao())
    b.set_status(status)
    b.bloqueio_pendente = status == StatusBicicleta.EM_USO
    fabrica.repositorios().bicicleta.salvar(b)

    recarregada = _recarregar().bicicleta.get_by_id(b.id)
    assert recarregada.status == status
    assert isinstance(recarregada._estado, classe)  # State reconstruído pela coluna
    assert recarregada.bloqueio_pendente is (status == StatusBicicleta.EM_USO)
    assert recarregada.apta_para_locacao() is (status == StatusBicicleta.DISPONIVEL)


def test_transicao_do_state_depois_de_recarregar(pg):
    b = _bicicleta(_estacao())
    bicicleta_service.alterar_status_manual(b.id, StatusBicicleta.BLOQUEADA, "op@x.com")
    repos = _recarregar()
    recarregada = repos.bicicleta.get_by_id(b.id)
    assert recarregada.status == StatusBicicleta.BLOQUEADA
    bicicleta_service.alterar_status_manual(b.id, StatusBicicleta.DISPONIVEL, "op@x.com")
    assert _recarregar().bicicleta.get_by_id(b.id).status == StatusBicicleta.DISPONIVEL
    assert [(e.status_anterior, e.status_novo) for e in repos.auditoria.list_all()] == [
        ("DISPONIVEL", "BLOQUEADA"), ("BLOQUEADA", "DISPONIVEL")]


def test_qr_code_duplicado_e_recusado_pelo_banco(pg):
    centro = _estacao()
    b = _bicicleta(centro)
    copia = Bicicleta(None, b.qr_code)
    with pytest.raises(IntegrityError):
        fabrica.repositorios().bicicleta.salvar(copia)
    assert [x.id for x in _recarregar().bicicleta.list_all()] == [b.id]


def test_salvar_que_falha_devolve_o_objeto_ao_que_esta_no_banco(pg):
    centro = _estacao()
    b1, b2 = _bicicleta(centro), _bicicleta(centro)
    b2.qr_code = b1.qr_code  # vai violar o UNIQUE
    b2.set_status(StatusBicicleta.BLOQUEADA)
    with pytest.raises(IntegrityError):
        fabrica.repositorios().bicicleta.salvar(b2)
    assert b2.qr_code != b1.qr_code and b2.status == StatusBicicleta.DISPONIVEL


# --- EventoAuditoria --------------------------------------------------------
def test_evento_de_auditoria_gravado_com_horario_utc(pg):
    auditoria_service.registrar("op@x.com", "BICICLETA", 7, "DISPONIVEL", "BLOQUEADA")
    [evento] = _recarregar().auditoria.list_all()
    assert evento.id == 1 and evento.usuario_email == "op@x.com"
    assert evento.data_hora.utcoffset() == timedelta(0)
    assert abs(evento.data_hora - agora()) < timedelta(minutes=1)
    assert fabrica.repositorios().auditoria.get_by_id(1).entidade_id == 7


# --- RedistribuicaoFrota e REDISTRIBUICAO_ITEM ------------------------------
def test_redistribuicao_gravada_com_um_item_por_bicicleta(pg, banco_teste):
    origem, destino = _estacao("A"), _estacao("B")
    b1, b2 = _bicicleta(origem), _bicicleta(origem)

    r = redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b1.id, b2.id])

    with banco_teste.connect() as c:
        itens = c.execute(text("SELECT redistribuicao_id, bicicleta_id FROM redistribuicao_item "
                               "ORDER BY bicicleta_id")).all()
        linha = c.execute(text("SELECT operador_id, estacao_origem_id, estacao_destino_id "
                               "FROM redistribuicao_frota")).one()
    assert [tuple(i) for i in itens] == [(r.id, b1.id), (r.id, b2.id)]
    assert tuple(linha) == (OPERADOR.id_usuario, origem.id, destino.id)

    repos = _recarregar()
    [salva] = repos.redistribuicao.list_all()
    assert salva.operador.email == OPERADOR.email and salva.data_hora == r.data_hora
    assert (salva.estacao_origem.id, salva.estacao_destino.id) == (origem.id, destino.id)
    assert [b.id for b in salva.bicicletas] == [b1.id, b2.id]
    assert [b.id for b in repos.estacao.get_by_id(destino.id).bicicletas] == [b1.id, b2.id]
    assert repos.estacao.get_by_id(origem.id).bicicletas == []


def test_historico_pela_api_no_postgres(pg):
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    redistribuicao_service.redistribuir(OPERADOR, origem.id, destino.id, [b.id])
    _recarregar()
    [publica] = [redistribuicao_service.to_public(r) for r in redistribuicao_service.listar()]
    assert (publica.operador_email, publica.bicicleta_ids) == ("olga@x.com", [b.id])


def test_redistribuicao_sem_operador_salvo_e_erro(pg):
    origem, destino = _estacao("A"), _estacao("B")
    b = _bicicleta(origem)
    sem_id = Usuario("Sem id", "x@x.com", papel=PapelUsuario.OPERADOR_CAMPO)
    with pytest.raises(ValueError):
        redistribuicao_service.redistribuir(sem_id, origem.id, destino.id, [b.id])


# --- Pela API, com a trilha A no PostgreSQL ---------------------------------
def test_fluxo_da_gestao_pela_api_no_postgres(pg):
    from fastapi.testclient import TestClient

    from apresentacao import adminweb
    from main import app

    api = TestClient(app)

    def entrar(email):
        r = api.post("/adminweb/login", data={"username": email, "password": "123456"})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    api.post("/adminweb/register", json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
             headers={"X-Admin-Secret": adminweb.ADMIN_SECRET})
    admin = entrar("ana@x.com")
    api.post("/adminweb/operadores", json={"nome": "Op", "email": "op2@x.com", "senha": "123456"},
             headers=admin)
    op = entrar("op2@x.com")

    origem = api.post("/adminweb/estacoes", json={"nome": "A", "endereco": "Rua", "latitude": 0,
                      "longitude": 0, "capacidade_total": 3}, headers=admin).json()
    destino = api.post("/adminweb/estacoes", json={"nome": "B", "endereco": "Rua", "latitude": 0.01,
                       "longitude": 0, "capacidade_total": 3}, headers=admin).json()
    bike = api.post("/adminweb/bicicletas", json={"estacao_id": origem["id"]}, headers=admin).json()
    assert set(bike) == {"id", "qr_code", "status", "estacao_id", "bloqueio_pendente"}

    r = api.post("/adminweb/redistribuicoes", json={"estacao_origem_id": origem["id"],
                 "estacao_destino_id": destino["id"], "bicicleta_ids": [bike["id"]]}, headers=op)
    assert r.status_code == 201, r.text

    _recarregar()  # como se a aplicação tivesse reiniciado (usuários seguem em memória)
    estacoes = {e["id"]: e for e in api.get("/adminweb/estacoes", headers=op).json()}
    assert (estacoes[origem["id"]]["vagas_disponiveis"], estacoes[destino["id"]]["vagas_disponiveis"]) == (3, 2)
    [h] = api.get("/adminweb/redistribuicoes", headers=op).json()
    assert (h["operador_email"], h["bicicleta_ids"]) == ("op2@x.com", [bike["id"]])
