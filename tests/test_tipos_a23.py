"""
tests/test_tipos_a23.py
-------------------------
[A23] Identificadores, datas, valores e fuso, como no mapeamento
OO-relacional entregue (Classes-bike-rent.pdf):
- USUARIO.ID e CARTAO.ID gerados ao salvar;
- CARTAO.VALIDADE é DATE (a API segue com MM/AA);
- NUMERIC(10,2) vira Decimal com 2 casas (a API segue com número JSON);
- toda data/hora do sistema é UTC, vinda de uma função única `agora()`.
"""

import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dominio.avaria.reporte_avaria import ReporteAvaria
from dominio.bicicleta import service as bicicleta_service
from dominio.bicicleta.schemas import BicicletaCreate
from dominio.dinheiro import dinheiro
from dominio.estacao import service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.locacao import service as locacao_service
from dominio.locacao.locacao import Locacao
from dominio.pacote.schemas import PagamentoPacoteResponse
from dominio.pagamento import service as pagamento_service
from dominio.pagamento.cartao import Cartao
from dominio.pagamento.pagamento import Pagamento
from dominio.pagamento.schemas import CartaoCreate
from dominio.tempo import UTC, agora, como_utc
from dominio.usuario import service as usuario_service
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import memoria, repository_usuario
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento
from servicos_tecnicos.iot import definir_trava
from servicos_tecnicos.iot.mock import ModoTrava, TravaInteligenteMock

RAIZ = Path(__file__).resolve().parent.parent
EMAIL = "cid@x.com"
COLECOES = (
    "usuarios", "estacoes", "bicicletas", "locacoes", "pacotes",
    "avarias", "eventos_auditoria", "pagamentos", "comprovantes",
    "redistribuicoes", "redistribuicao_itens",
)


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


def _cartao_create(validade="12/99", **extra):
    return CartaoCreate(
        numero_cartao="4111111111111111", nome_titular="Cid", validade=validade,
        cvv="123", **extra,
    )


def _arquivos_py(*pastas):
    for pasta in pastas:
        yield from (RAIZ / pasta).rglob("*.py")


# --- 1. Identificadores -------------------------------------------------------
def test_id_usuario_gerado_ao_salvar():
    ana, bia = Usuario("Ana", "ana@x.com"), Usuario("Bia", "bia@x.com")
    assert ana.id_usuario is None
    repository_usuario.padrao.salvar(ana)
    repository_usuario.padrao.salvar(bia)
    repository_usuario.padrao.salvar(ana)  # atualizar não troca o id
    assert (ana.id_usuario, bia.id_usuario) == (1, 2)


def test_id_cartao_gerado_ao_vincular():
    memoria.usuarios[EMAIL] = Usuario("Cid", EMAIL)
    c1 = pagamento_service.vincular_cartao(EMAIL, _cartao_create())
    c2 = pagamento_service.vincular_cartao(EMAIL, _cartao_create())
    assert (c1.id_cartao, c2.id_cartao) == (1, 2)


def test_id_mandado_na_requisicao_nao_tem_efeito():
    api = TestClient(app)
    r = api.post(
        "/webclient/register",
        json={"nome": "Cid", "email": EMAIL, "senha": "123456", "cpf": "529.982.247-25",
              "telefone": "(48) 99999-8888", "id_usuario": 999},
    )
    assert r.status_code == 201, r.text
    assert memoria.usuarios[EMAIL].id_usuario == 1

    login = api.post("/webclient/login", data={"username": EMAIL, "password": "123456"})
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
    r = api.post(
        "/webclient/pagamentos",
        json={"numero_cartao": "4111111111111111", "nome_titular": "Cid", "validade": "12/30",
              "cvv": "123", "id_cartao": 999},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    assert memoria.usuarios[EMAIL].cartoes[0].id_cartao == 1


# --- 2. Cartao.validade como data ---------------------------------------------
def test_validade_e_date_no_dominio_e_mm_aa_na_api():
    api = TestClient(app)
    api.post(
        "/webclient/register",
        json={"nome": "Cid", "email": EMAIL, "senha": "123456", "cpf": "529.982.247-25",
              "telefone": "(48) 99999-8888"},
    )
    login = api.post("/webclient/login", data={"username": EMAIL, "password": "123456"})
    auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

    r = api.post(
        "/webclient/pagamentos",
        json={"numero_cartao": "4111111111111111", "nome_titular": "Cid", "validade": "02/28",
              "cvv": "123"},
        headers=auth,
    )
    assert r.status_code == 201 and r.json()["validade"] == "02/28"
    assert memoria.usuarios[EMAIL].cartoes[0].validade == date(2028, 2, 29)  # último dia do mês
    assert api.get("/webclient/pagamentos", headers=auth).json()[0]["validade"] == "02/28"


@pytest.mark.parametrize("validade", ["01/20", "13/30", "00/30"])
def test_cartao_vencido_ou_mes_invalido_continua_recusado(validade):
    memoria.usuarios[EMAIL] = Usuario("Cid", EMAIL)
    with pytest.raises(Exception) as erro:
        pagamento_service.vincular_cartao(EMAIL, _cartao_create(validade))
    assert erro.value.status_code == 400
    assert memoria.usuarios[EMAIL].cartoes == []


def test_cartao_vale_ate_o_ultimo_dia_do_mes():
    cartao = Cartao(token="t", ultimos_digitos="1111", bandeira="VISA", nome_titular="Cid",
                    validade=date(2026, 11, 30), tipo="CARTAO_CREDITO")
    assert not cartao.vencido(date(2026, 11, 30))
    assert cartao.vencido(date(2026, 12, 1))


# --- 3. Valores em Decimal ------------------------------------------------------
def test_dinheiro_tem_duas_casas_e_arredonda_meio_para_cima():
    assert dinheiro(0.1) == Decimal("0.10")
    assert dinheiro("2.125") == Decimal("2.13")
    assert dinheiro(Decimal("2.124")) == Decimal("2.12")
    assert str(dinheiro(15)) == "15.00"


def test_pagamento_valor_e_decimal_com_duas_casas():
    pagamento = Pagamento(10.5, TipoPagamento.CARTAO_CREDITO)
    assert pagamento.valor == Decimal("10.50") and isinstance(pagamento.valor, Decimal)


def _corrida_encerrada(segundos=125):
    origem = estacao_service.criar_estacao(
        EstacaoCreate(nome="A", endereco="Rua", latitude=0, longitude=0, capacidade_total=5))
    destino = estacao_service.criar_estacao(
        EstacaoCreate(nome="B", endereco="Rua", latitude=0.01, longitude=0, capacidade_total=5))
    b = bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=origem.id))
    memoria.usuarios[EMAIL] = Usuario("Cid", EMAIL)
    pagamento_service.vincular_cartao(EMAIL, _cartao_create())
    locacao = locacao_service.iniciar_locacao(EMAIL, b.qr_code)
    locacao.data_hora_inicio = agora() - timedelta(seconds=segundos)
    locacao_service.encerrar_locacao(EMAIL, destino.id)
    return locacao


def test_locacao_comprovante_e_pagamento_da_corrida_sao_decimal():
    locacao = _corrida_encerrada(125)  # 3 minutos iniciados
    esperado = dinheiro(Locacao.VALOR_BASE + 3 * Locacao.VALOR_POR_MINUTO)
    assert isinstance(locacao.valor_total, Decimal) and locacao.valor_total == esperado
    comprovante = next(iter(memoria.comprovantes.values()))
    assert isinstance(comprovante.tarifa_aplicada, Decimal)
    assert comprovante.tarifa_aplicada == esperado
    pagamento = next(iter(memoria.pagamentos.values()))
    assert isinstance(pagamento.valor, Decimal) and pagamento.valor == esperado


def test_tarifa_zero_e_decimal():
    assert Locacao.valor_por_minutos(0) == Decimal("0.00")
    assert isinstance(Locacao.valor_por_minutos(0), Decimal)


def test_api_continua_devolvendo_numero_json():
    corpo = json.loads(
        PagamentoPacoteResponse(
            pagamento_id=1, valor=Decimal("27.00"), tipo=TipoPagamento.PIX,
            pagamento_status=StatusPagamento.PENDENTE,
        ).model_dump_json()
    )
    assert corpo["valor"] == 27.0 and isinstance(corpo["valor"], float)


# --- 4. UTC por uma função única ----------------------------------------------
def test_agora_e_utc_e_como_utc_interpreta_sem_fuso_como_utc():
    assert agora().tzinfo is not None and agora().utcoffset() == timedelta(0)
    assert como_utc(datetime(2026, 1, 1, 12)) == datetime(2026, 1, 1, 12, tzinfo=UTC)
    assert como_utc(None) is None


def test_nenhum_datetime_now_sem_fuso_no_codigo():
    proibido = re.compile(r"datetime\.now\b|\.utcnow\b|date\.today\(")
    achados = [
        f"{arquivo.relative_to(RAIZ).as_posix()}:{n}"
        for arquivo in _arquivos_py("dominio", "servicos_tecnicos", "apresentacao")
        if arquivo.name != "tempo.py"
        for n, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1)
        if proibido.search(linha)
    ]
    assert achados == []


def test_datas_criadas_pelo_sistema_sao_utc():
    locacao = _corrida_encerrada()
    comprovante = next(iter(memoria.comprovantes.values()))
    pagamento = next(iter(memoria.pagamentos.values()))
    avaria = ReporteAvaria(locacao.bicicleta, Usuario("Cid", EMAIL), "Freio")
    momentos = [
        locacao.data_hora_inicio, locacao.data_hora_fim, comprovante.data_emissao,
        pagamento.data_hora, avaria.data_hora,
        *(e.data_hora for e in memoria.eventos_auditoria.values()),
    ]
    assert momentos and all(m.utcoffset() == timedelta(0) for m in momentos)


def test_token_expira_em_utc():
    from jose import jwt

    token = usuario_service.create_access_token({"sub": EMAIL})
    exp = jwt.get_unverified_claims(token)["exp"]
    assert exp > agora().timestamp()


# --- 5. O domínio não importa SQLAlchemy ---------------------------------------
def test_dominio_nao_importa_sqlalchemy():
    achados = [
        arquivo.relative_to(RAIZ).as_posix()
        for arquivo in _arquivos_py("dominio")
        if "sqlalchemy" in arquivo.read_text(encoding="utf-8").lower()
    ]
    assert achados == []
