"""
tests/test_postgres_usuarios.py
---------------------------------
[C16] Tabelas e repositórios PostgreSQL de Usuario, Cartao, PacoteMinutos e
Pagamento (banco bike_rent_test; ignorados sem DATABASE_URL).
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from dominio import tamanhos
from dominio.pagamento.cartao import Cartao
from dominio.tempo import UTC, agora
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import fabrica
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario, StatusPagamento, TipoPagamento
from tests.test_postgres_frota import _recarregar, pg  # noqa: F401

COLUNAS = {
    "usuario": {
        "id": ("INTEGER", None), "nome": ("VARCHAR", tamanhos.USUARIO_NOME),
        "email": ("VARCHAR", tamanhos.USUARIO_EMAIL), "cpf": ("CHAR", tamanhos.USUARIO_CPF),
        "telefone": ("VARCHAR", tamanhos.USUARIO_TELEFONE),
        "endereco": ("VARCHAR", tamanhos.USUARIO_ENDERECO),
        "senha_hash": ("VARCHAR", tamanhos.USUARIO_SENHA_HASH),
        "papel": ("VARCHAR", tamanhos.USUARIO_PAPEL),
    },
    "cartao": {
        "id": ("INTEGER", None), "token": ("VARCHAR", tamanhos.CARTAO_TOKEN),
        "ultimos_digitos": ("CHAR", tamanhos.CARTAO_ULTIMOS_DIGITOS),
        "bandeira": ("VARCHAR", tamanhos.CARTAO_BANDEIRA), "tipo": ("VARCHAR", tamanhos.CARTAO_TIPO),
        "validade": ("DATE", None), "nome_titular": ("VARCHAR", tamanhos.CARTAO_NOME_TITULAR),
        "apelido": ("VARCHAR", tamanhos.CARTAO_APELIDO), "usuario_id": ("INTEGER", None),
    },
    "pacote_minutos": {
        "id": ("INTEGER", None), "minutos_totais": ("INTEGER", None),
        "minutos_restantes": ("INTEGER", None), "data_validade": ("TIMESTAMP", None),
        "ativo": ("BOOLEAN", None), "usuario_id": ("INTEGER", None),
    },
    "pagamento": {
        "id": ("INTEGER", None), "valor": ("NUMERIC(10, 2)", None),
        "tipo": ("VARCHAR", tamanhos.PAGAMENTO_TIPO), "status": ("VARCHAR", tamanhos.PAGAMENTO_STATUS),
        "token_cartao": ("VARCHAR", tamanhos.PAGAMENTO_TOKEN_CARTAO), "qr_code_pix": ("TEXT", None),
        "expira_em": ("TIMESTAMP", None), "data_hora": ("TIMESTAMP", None),
        "locacao_id": ("INTEGER", None), "pacote_id": ("INTEGER", None),
    },
}


def _cid(repos, email="cid@x.com", cpf="52998224725"):
    u = Usuario("Cid", email, cpf, PapelUsuario.CICLISTA, telefone="48999999999")
    u.definir_senha("123456")
    return repos.usuario.create(u)


def _cartao(token="tok_1", tipo="CARTAO_CREDITO"):
    return Cartao(token=token, ultimos_digitos="1111", bandeira="Visa", nome_titular="Cid",
                  validade=date(2030, 12, 31), tipo=tipo, apelido="pessoal")


# --- Esquema ----------------------------------------------------------------
@pytest.mark.parametrize("tabela", sorted(COLUNAS))
def test_colunas_tipos_e_tamanhos_iguais_ao_pdf(banco_teste, tabela):
    colunas = {c["name"]: c["type"] for c in inspect(banco_teste).get_columns(tabela)}
    assert set(colunas) == set(COLUNAS[tabela])
    for nome, (tipo, tamanho) in COLUNAS[tabela].items():
        assert str(colunas[nome]).startswith(tipo), (nome, str(colunas[nome]))
        if tamanho is not None:
            assert colunas[nome].length == tamanho, nome


def test_nenhum_numero_completo_nem_cvv_no_esquema(banco_teste):
    insp = inspect(banco_teste)
    todas = {c["name"] for t in insp.get_table_names() for c in insp.get_columns(t)}
    assert not {"numero_cartao", "numero", "cvv"} & todas


def test_chaves_e_restricoes(banco_teste):
    insp = inspect(banco_teste)
    assert {tuple(u["column_names"]) for u in insp.get_unique_constraints("usuario")} == {("email",), ("cpf",)}
    assert {tuple(u["column_names"]) for u in insp.get_unique_constraints("cartao")} == {("token",)}
    fks = {(t, tuple(fk["constrained_columns"]), fk["referred_table"])
           for t in COLUNAS for fk in insp.get_foreign_keys(t)}
    assert fks == {
        ("cartao", ("usuario_id",), "usuario"),
        ("pacote_minutos", ("usuario_id",), "usuario"),
        ("pagamento", ("pacote_id",), "pacote_minutos"),
    }  # pagamento.locacao_id -> locacao entra com a tabela LOCACAO ([B19])


# --- Usuario ----------------------------------------------------------------
def test_email_e_cpf_duplicados_sao_recusados_pelo_banco_com_400(pg):
    _cid(pg)
    with pytest.raises(HTTPException) as erro:
        _cid(pg, cpf="11144477735")  # mesmo e-mail
    assert (erro.value.status_code, erro.value.detail) == (400, "Já existe uma conta com esse e-mail")
    with pytest.raises(HTTPException) as erro:
        _cid(pg, email="outro@x.com")  # mesmo CPF
    assert (erro.value.status_code, erro.value.detail) == (400, "Já existe uma conta com esse CPF")


def test_cpf_nulo_para_a_equipe_pode_repetir(pg):
    pg.usuario.create(Usuario("Ana", "ana@x.com", papel=PapelUsuario.ADMINISTRADOR))
    pg.usuario.create(Usuario("Bia", "bia@x.com", papel=PapelUsuario.OPERADOR_CAMPO))
    equipe = [u for u in _recarregar().usuario.list_all() if u.email in ("ana@x.com", "bia@x.com")]
    assert [u.cpf for u in equipe] == [None, None]


def test_papel_invalido_e_recusado_pelo_banco(banco_teste, pg):
    with pytest.raises(IntegrityError):
        with banco_teste.begin() as c:
            c.execute(text("INSERT INTO usuario (nome, email, papel) VALUES ('X', 'x@x.com', 'CHEFE')"))


def test_usuario_recarregado_com_senha_e_dados(pg):
    cid = _cid(pg)
    recarregado = _recarregar().usuario.get_by_email("cid@x.com")
    assert recarregado is not cid and recarregado.id_usuario == cid.id_usuario
    assert recarregado.autenticar("123456") and recarregado.cpf == "52998224725"
    assert _recarregar().usuario.get_by_cpf("52998224725").email == "cid@x.com"
    assert _recarregar().usuario.get_by_id(cid.id_usuario).email == "cid@x.com"


# --- Cartao (lista Usuario.cartoes) -----------------------------------------
def test_cartoes_voltam_na_lista_do_usuario(pg):
    _cid(pg)
    pg.cartao.add_cartao("cid@x.com", _cartao("tok_c"))
    pg.cartao.add_cartao("cid@x.com", _cartao("tok_d", "CARTAO_DEBITO"))
    repos = _recarregar()
    cid = repos.usuario.get_by_email("cid@x.com")
    assert [c.token for c in cid.cartoes] == ["tok_c", "tok_d"]
    assert cid.cartao_de_credito().token == "tok_c"
    assert cid.cartoes[0].validade == date(2030, 12, 31) and cid.cartoes[0].id_cartao == 1
    assert repos.cartao.get_debito_by_email("cid@x.com").token == "tok_d"
    repos.cartao.remover_cartao("cid@x.com", cid.cartoes[0])
    assert [c.token for c in _recarregar().usuario.get_by_email("cid@x.com").cartoes] == ["tok_d"]


# --- PacoteMinutos e Pagamento ----------------------------------------------
def test_pacote_e_pagamentos_voltam_com_as_listas(pg):
    cid = _cid(pg)
    validade = agora() + timedelta(days=7)
    pacote = pg.pacote.create(cid, 30, validade)
    pix = pg.pagamento.create(Decimal("15.00"), TipoPagamento.PIX, pacote=pacote)
    pix.expira_em = agora() + timedelta(minutes=15)
    pix.qr_code_pix = "BIKERENT-PIX|ABC"
    pix.aprovar()
    pg.pagamento.salvar(pix)
    pacote.ativar()
    pg.pacote.salvar(pacote)
    pacote.consumir(10, agora())
    pg.pacote.salvar(pacote)

    repos = _recarregar()
    cid2 = repos.usuario.get_by_email("cid@x.com")
    [pacote2] = cid2.pacotes
    assert (pacote2.minutos_totais, pacote2.minutos_restantes, pacote2.ativo) == (30, 20, True)
    assert pacote2.usuario is cid2 and cid2.tem_pacote_minutos_ativo()
    [pagamento2] = pacote2.pagamentos
    assert pagamento2.status == StatusPagamento.APROVADO and pagamento2.valor == Decimal("15.00")
    assert pagamento2.pacote is pacote2 and pagamento2.qr_code_pix == "BIKERENT-PIX|ABC"
    assert pagamento2.expira_em.utcoffset() == timedelta(0)
    assert repos.pagamento.get_by_id(pix.id) is pagamento2
    assert repos.pacote.get_by_id(pacote.id) is pacote2
    assert repos.pacote.list_by_email("cid@x.com") == [pacote2]


def test_pagamento_com_locacao_e_pacote_ou_sem_nenhum_e_recusado_pelo_banco(banco_teste, pg):
    cid = _cid(pg)
    pacote = pg.pacote.create(cid, 30, agora() + timedelta(days=7))
    agora_sql = "now()"
    for locacao_id, pacote_id in ((None, None), (1, pacote.id)):
        with pytest.raises(IntegrityError):
            with banco_teste.begin() as c:
                c.execute(text(
                    "INSERT INTO pagamento (valor, tipo, status, data_hora, locacao_id, pacote_id) "
                    f"VALUES (10, 'PIX', 'PENDENTE', {agora_sql}, :l, :p)"
                ), {"l": locacao_id, "p": pacote_id})


# --- Pela API ----------------------------------------------------------------
def test_ciclista_cartao_e_pacote_pela_api_no_postgres(pg):
    from fastapi.testclient import TestClient

    from main import app

    api = TestClient(app)
    r = api.post("/webclient/register", json={"nome": "Cid", "email": "cid@x.com", "senha": "123456",
                                              "cpf": "529.982.247-25", "telefone": "48999999999"})
    assert r.status_code == 201, r.text
    duplicado = api.post("/webclient/register", json={"nome": "Cid", "email": "cid@x.com", "senha": "123456",
                                                      "cpf": "111.444.777-35", "telefone": "48999999999"})
    assert duplicado.status_code == 400
    token = api.post("/webclient/login", data={"username": "cid@x.com", "password": "123456"})
    auth = {"Authorization": f"Bearer {token.json()['access_token']}"}
    cartao = api.post("/webclient/pagamentos", json={"numero_cartao": "4111111111111111",
                      "nome_titular": "Cid", "validade": "12/30", "cvv": "123"}, headers=auth)
    assert cartao.status_code == 201, cartao.text
    compra = api.post("/webclient/pacotes", json={"item_id": 1}, headers=auth)
    assert compra.status_code == 201 and compra.json()["pagamento_status"] == "APROVADO"

    _recarregar()  # como depois de reiniciar: tudo vem do banco
    token = api.post("/webclient/login", data={"username": "cid@x.com", "password": "123456"})
    auth = {"Authorization": f"Bearer {token.json()['access_token']}"}
    assert api.get("/webclient/pagamentos", headers=auth).json() == [cartao.json()]
    [pacote] = api.get("/webclient/pacotes", headers=auth).json()
    assert pacote["ativo"] and pacote["minutos_restantes"] == 30
