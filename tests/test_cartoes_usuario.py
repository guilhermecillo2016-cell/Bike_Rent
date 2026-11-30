"""
tests/test_cartoes_usuario.py
-------------------------------
[C15] Cartao ligado ao Usuario por objeto: `Usuario.cartoes` é a única fonte
dos cartões (mesmo padrão de Estacao.bicicletas); o repositório de cartões
delega para o dono.
"""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from dominio.pagamento import service as pagamento_service
from dominio.pagamento.schemas import CartaoCreate
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import memoria, repository_cartao
from servicos_tecnicos.banco_de_dados.enums import TipoPagamento

ANA, BIA = "ana@x.com", "bia@x.com"


@pytest.fixture(autouse=True)
def _limpa():
    memoria.usuarios.clear()
    memoria._contadores.clear()
    memoria.usuarios[ANA] = Usuario("Ana", ANA)
    memoria.usuarios[BIA] = Usuario("Bia", BIA)
    yield
    memoria.usuarios.clear()


def _vincular(email, tipo="credito", numero="4111111111111111"):
    return pagamento_service.vincular_cartao(
        email, CartaoCreate(numero_cartao=numero, nome_titular="X", validade="12/99",
                            cvv="123", tipo=tipo)
    )


def test_memoria_cartoes_deixou_de_existir():
    assert not hasattr(memoria, "cartoes")


def test_vincular_poe_o_cartao_na_lista_do_usuario():
    cartao = _vincular(ANA)
    assert memoria.usuarios[ANA].cartoes == [cartao]
    assert repository_cartao.list_cartoes(ANA) == [cartao]
    assert memoria.usuarios[BIA].cartoes == []


def test_adicionar_cartao_e_idempotente_e_remover_tira_da_lista():
    ana = memoria.usuarios[ANA]
    cartao = _vincular(ANA)
    ana.adicionar_cartao(cartao)
    repository_cartao.add_cartao(ANA, cartao)
    assert ana.cartoes == [cartao]
    assert pagamento_service.remover_cartao(ANA, cartao.token) is True
    assert ana.cartoes == [] and repository_cartao.list_all() == []


def test_cartao_de_credito_e_possui_cartao_valido():
    ana = memoria.usuarios[ANA]
    assert ana.cartao_de_credito() is None and not ana.possui_cartao_valido()
    debito = _vincular(ANA, "debito", "5555555555554444")
    assert ana.cartao_de_credito() is None and not ana.possui_cartao_valido()
    credito = _vincular(ANA)
    assert ana.cartao_de_credito() is credito and ana.possui_cartao_valido()
    assert repository_cartao.get_debito_by_email(ANA) is debito
    assert pagamento_service.PagamentoService().exigir_cartao_debito(ANA) is debito
    assert credito.tipo == TipoPagamento.CARTAO_CREDITO


def test_cartao_de_outro_usuario_nunca_e_visivel():
    cartao_da_ana = _vincular(ANA)
    assert pagamento_service.listar_cartoes(BIA) == []
    assert repository_cartao.get_cartao(BIA, cartao_da_ana.token) is None
    assert pagamento_service.remover_cartao(BIA, cartao_da_ana.token) is False
    assert memoria.usuarios[ANA].cartoes == [cartao_da_ana]


def test_remover_o_usuario_nao_deixa_cartao_orfao():
    _vincular(ANA)
    _vincular(BIA)
    del memoria.usuarios[ANA]
    assert [c for c in repository_cartao.list_all()] == memoria.usuarios[BIA].cartoes
    assert repository_cartao.list_cartoes(ANA) == []


def test_vincular_para_quem_nao_esta_cadastrado_e_404():
    with pytest.raises(HTTPException) as erro:
        _vincular("ninguem@x.com")
    assert erro.value.status_code == 404
    with pytest.raises(HTTPException) as erro:
        pagamento_service.listar_cartoes("ninguem@x.com")
    assert erro.value.status_code == 404


def test_exigir_cartao_sem_cartao_continua_400():
    with pytest.raises(HTTPException) as erro:
        pagamento_service.PagamentoService().exigir_cartao_credito(ANA)
    assert erro.value.status_code == 400


def test_api_de_cartoes_responde_igual():
    memoria.usuarios.clear()
    api = TestClient(app)
    api.post("/webclient/register", json={"nome": "Cid", "email": "cid@x.com", "senha": "123456",
                                          "cpf": "529.982.247-25", "telefone": "48999999999"})
    token = api.post("/webclient/login", data={"username": "cid@x.com", "password": "123456"})
    auth = {"Authorization": f"Bearer {token.json()['access_token']}"}
    r = api.post("/webclient/pagamentos", json={"numero_cartao": "4111111111111111",
                 "nome_titular": "Cid", "validade": "12/30", "cvv": "123", "apelido": "pessoal"},
                 headers=auth)
    assert r.status_code == 201
    assert set(r.json()) == {"token", "bandeira", "ultimos_digitos", "nome_titular",
                             "validade", "apelido", "tipo"}
    assert api.get("/webclient/pagamentos", headers=auth).json() == [r.json()]
    assert api.delete(f"/webclient/pagamentos/{r.json()['token']}", headers=auth).status_code == 204
    assert memoria.usuarios["cid@x.com"].cartoes == []
