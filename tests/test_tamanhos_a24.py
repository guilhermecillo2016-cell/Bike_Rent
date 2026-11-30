"""
tests/test_tamanhos_a24.py
----------------------------
[A24] Limites de tamanho do Classes-bike-rent.pdf (dominio/tamanhos.py).

Campo que vem do cliente: aceito no limite exato, 422 um caractere acima.
Campo gerado pelo sistema (hash, token, status...): o valor gerado cabe.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apresentacao import adminweb
from dominio import tamanhos
from dominio.bicicleta.schemas import QrValidarRequest
from dominio.estacao.schemas import EstacaoCreate
from dominio.locacao.schemas import EncerrarLocacaoRequest, LocacaoCreate
from dominio.pagamento.schemas import CartaoCreate
from dominio.pagamento.service import _normalizar_tipo
from dominio.usuario.schemas import AdminCreate, OperadorCreate, UsuarioCreate
from main import app
from servicos_tecnicos.banco_de_dados import memoria, repository_bicicleta
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusAvaria,
    StatusBicicleta,
    StatusEstacao,
    StatusPagamento,
    TipoPagamento,
)
from servicos_tecnicos.pagamentos import tokenizador
from servicos_tecnicos.seguranca import gerar_hash

USUARIO = {"nome": "Cid", "email": "cid@x.com", "senha": "123456",
           "cpf": "529.982.247-25", "telefone": "(48) 99999-8888"}
CARTAO = {"numero_cartao": "4111111111111111", "nome_titular": "Cid",
          "validade": "12/30", "cvv": "123"}
ESTACAO = {"nome": "Centro", "endereco": "Rua A", "latitude": 0, "longitude": 0,
           "capacidade_total": 5}

# (schema, corpo válido, campo, limite)
CAMPOS = [
    (UsuarioCreate, USUARIO, "nome", tamanhos.USUARIO_NOME),
    (UsuarioCreate, USUARIO, "telefone", tamanhos.USUARIO_TELEFONE),
    (UsuarioCreate, USUARIO, "endereco", tamanhos.USUARIO_ENDERECO),
    (AdminCreate, USUARIO, "nome", tamanhos.USUARIO_NOME),
    (OperadorCreate, USUARIO, "nome", tamanhos.USUARIO_NOME),
    (CartaoCreate, CARTAO, "nome_titular", tamanhos.CARTAO_NOME_TITULAR),
    (CartaoCreate, CARTAO, "apelido", tamanhos.CARTAO_APELIDO),
    (EstacaoCreate, ESTACAO, "nome", tamanhos.ESTACAO_NOME),
    (EstacaoCreate, ESTACAO, "endereco", tamanhos.ESTACAO_ENDERECO),
    (LocacaoCreate, {}, "qr_code", tamanhos.BICICLETA_QR_CODE),
    (QrValidarRequest, {}, "qr_code", tamanhos.BICICLETA_QR_CODE),
    (EncerrarLocacaoRequest, {"estacao_id": 1}, "descricao_avaria", tamanhos.AVARIA_DESCRICAO),
]


def _id(param):
    schema, _, campo, _ = param
    return f"{schema.__name__}.{campo}"


@pytest.mark.parametrize("schema, corpo, campo, limite", CAMPOS, ids=[_id(c) for c in CAMPOS])
def test_campo_aceito_no_limite_e_recusado_acima(schema, corpo, campo, limite):
    schema(**{**corpo, campo: "x" * limite})
    with pytest.raises(ValidationError):
        schema(**{**corpo, campo: "x" * (limite + 1)})


def _email(tamanho):
    """E-mail válido com exatamente `tamanho` caracteres."""
    local = "a" * 64
    resto = tamanho - len(local) - 1 - len(".com")
    rotulos = []
    while resto > 0:
        n = min(62, resto)
        rotulos.append("b" * n)
        resto -= n + 1
    return f"{local}@{'.'.join(rotulos)}.com"


@pytest.mark.parametrize("schema", [UsuarioCreate, AdminCreate, OperadorCreate])
def test_email_aceito_com_254_e_recusado_com_255(schema):
    assert len(_email(254)) == tamanhos.USUARIO_EMAIL
    schema(**{**USUARIO, "email": _email(254)})
    with pytest.raises(ValidationError):
        schema(**{**USUARIO, "email": _email(255)})


def test_cpf_com_11_digitos_aceito_e_com_mais_recusado():
    UsuarioCreate(**{**USUARIO, "cpf": "52998224725"})
    UsuarioCreate(**{**USUARIO, "cpf": "529.982.247-25"})
    with pytest.raises(ValidationError):
        UsuarioCreate(**{**USUARIO, "cpf": "529.982.247-251"})


# --- Pela API: o erro é 422 ---------------------------------------------------
@pytest.fixture
def api():
    memoria.usuarios.clear()
    memoria.estacoes.clear()
    yield TestClient(app)
    memoria.usuarios.clear()
    memoria.estacoes.clear()


def test_api_devolve_422_no_cadastro_do_ciclista(api):
    r = api.post("/webclient/register", json={**USUARIO, "nome": "x" * (tamanhos.USUARIO_NOME + 1)})
    assert r.status_code == 422
    r = api.post("/webclient/register", json={**USUARIO, "cpf": "5299822472511"})
    assert r.status_code == 422
    r = api.post("/webclient/register", json={**USUARIO, "nome": "x" * tamanhos.USUARIO_NOME})
    assert r.status_code == 201, r.text


def test_api_devolve_422_na_criacao_de_estacao(api):
    api.post(
        "/adminweb/register",
        json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
        headers={"X-Admin-Secret": adminweb.ADMIN_SECRET},
    )
    token = api.post("/adminweb/login", data={"username": "ana@x.com", "password": "123456"})
    auth = {"Authorization": f"Bearer {token.json()['access_token']}"}
    r = api.post("/adminweb/estacoes", json={**ESTACAO, "endereco": "x" * (tamanhos.ESTACAO_ENDERECO + 1)}, headers=auth)
    assert r.status_code == 422
    r = api.post("/adminweb/estacoes", json={**ESTACAO, "endereco": "x" * tamanhos.ESTACAO_ENDERECO}, headers=auth)
    assert r.status_code == 201, r.text


# --- Valores gerados pelo sistema cabem nas colunas ----------------------------
def test_senha_hash_cabe():
    assert len(gerar_hash("uma senha bem comprida " * 3)) <= tamanhos.USUARIO_SENHA_HASH


@pytest.mark.parametrize("numero", ["4111111111111111", "5555555555554444", "378282246310005", "6011111111111117"])
def test_token_ultimos_digitos_bandeira_e_tipo_do_cartao_cabem(numero):
    dados = tokenizador.tokenizar(numero)
    assert len(dados["token"]) <= min(tamanhos.CARTAO_TOKEN, tamanhos.PAGAMENTO_TOKEN_CARTAO)
    assert len(dados["ultimos_digitos"]) == tamanhos.CARTAO_ULTIMOS_DIGITOS
    assert len(dados["bandeira"]) <= tamanhos.CARTAO_BANDEIRA
    for tipo in ("credito", "débito"):
        assert len(_normalizar_tipo(tipo)) <= tamanhos.CARTAO_TIPO


def test_qr_code_da_bicicleta_cabe():
    assert len(repository_bicicleta.padrao._novo_qr_code()) <= tamanhos.BICICLETA_QR_CODE


@pytest.mark.parametrize(
    "enum, limite",
    [
        (StatusPagamento, tamanhos.PAGAMENTO_STATUS),
        (TipoPagamento, tamanhos.PAGAMENTO_TIPO),
        (StatusBicicleta, tamanhos.BICICLETA_STATUS),
        (StatusEstacao, tamanhos.ESTACAO_STATUS),
        (StatusAvaria, tamanhos.AVARIA_STATUS),
        (PapelUsuario, tamanhos.USUARIO_PAPEL),
    ],
)
def test_status_gerados_cabem(enum, limite):
    assert max(len(str(v.value)) for v in enum) <= limite


def test_campos_da_auditoria_cabem():
    for tipo in ("BICICLETA", "ESTACAO"):
        assert len(tipo) <= tamanhos.AUDITORIA_TIPO_ENTIDADE
    valores = [str(s) for s in (*StatusBicicleta, *StatusEstacao)] + ["EM_MANUTENCAO (agendado)"]
    assert max(len(v) for v in valores) <= tamanhos.AUDITORIA_STATUS
