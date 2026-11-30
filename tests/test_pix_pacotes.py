"""Testes da compra de pacotes por cartão/PIX e da confirmação simulada.

Os testes de serviço usam repositórios em memória falsos. Os testes de rota
chamam os handlers diretamente, sem depender de servidor HTTP.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from apresentacao import pix as pix_router
from apresentacao import webclient
from dominio.pagamento.pagamento import Pagamento
from dominio.pagamento.service import PagamentoService
from dominio.pacote.service import PacoteService
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento
from dominio.tempo import UTC, agora


EMAIL = "ciclista@exemplo.com"
OUTRO_EMAIL = "outro@exemplo.com"
AGORA = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)


class RelogioFalso:
    def __init__(self):
        self.agora = AGORA

    def __call__(self):
        return self.agora


class PacoteFalso:
    def __init__(self, pacote_id, usuario, minutos, validade):
        self.id = pacote_id
        self.id_pacote = pacote_id
        self.usuario = usuario
        self.minutos_totais = minutos
        self.minutos_restantes = 0
        self.data_validade = validade
        self.ativo = False
        self.pagamentos = []

    def _registrar_pagamento(self, pagamento):
        if not any(p is pagamento for p in self.pagamentos):
            self.pagamentos.append(pagamento)

    def ativar(self):
        self.ativo = True
        self.minutos_restantes = self.minutos_totais

    def atualizar_situacao(self, agora):
        if self.ativo and (agora >= self.data_validade or self.minutos_restantes <= 0):
            self.ativo = False

    def consumir(self, minutos, agora):
        usados = min(minutos, self.minutos_restantes)
        self.minutos_restantes -= usados
        if self.minutos_restantes == 0:
            self.ativo = False
        return usados


class FakePacoteRepo:
    def __init__(self):
        self.itens = {}

    def create(self, usuario, minutos, validade):
        pacote = PacoteFalso(len(self.itens) + 1, usuario, minutos, validade)
        self.itens[pacote.id] = pacote
        return pacote

    def get_by_id(self, pacote_id):
        return self.itens.get(pacote_id)

    def list_by_email(self, email):
        return [p for p in self.itens.values() if p.usuario.email == email]

    def salvar(self, pacote):
        self.itens[pacote.id] = pacote


class FakePagamentoRepo:
    def __init__(self):
        self.itens = {}

    def create(self, valor, tipo, locacao=None, pacote=None, token_cartao=None):
        pagamento = Pagamento(
            valor,
            tipo,
            locacao=locacao,
            pacote=pacote,
            token_cartao=token_cartao,
            id_pagamento=len(self.itens) + 1,
        )
        self.itens[pagamento.id] = pagamento
        return pagamento

    def get_by_id(self, pagamento_id):
        return self.itens.get(pagamento_id)

    def list_all(self):
        return list(self.itens.values())

    def salvar(self, pagamento):
        self.itens[pagamento.id] = pagamento


class FakeCartaoRepo:
    def get_credito_by_email(self, email):
        return SimpleNamespace(token="tok_credito")

    def get_debito_by_email(self, email):
        return SimpleNamespace(token="tok_debito")


class GatewayFalso:
    def __init__(self, resultado=StatusPagamento.APROVADO):
        self.resultado = resultado
        self.chamadas = []

    def cobrar(self, token, valor):
        self.chamadas.append((token, valor))
        return self.resultado


def criar_servicos(monkeypatch, resultado_cartao=StatusPagamento.APROVADO):
    relogio = RelogioFalso()
    usuario = SimpleNamespace(email=EMAIL)
    monkeypatch.setattr(
        "dominio.pacote.service.usuario_service.obter_usuario",
        lambda email: usuario,
    )
    pacote_repo = FakePacoteRepo()
    pagamento_repo = FakePagamentoRepo()
    gateway = GatewayFalso(resultado_cartao)
    pagamento_service = PagamentoService(
        pagamento_repo=pagamento_repo,
        cartao_repo=FakeCartaoRepo(),
        pacote_repo=pacote_repo,
        gateway=gateway,
        usuario_repo=SimpleNamespace(get_by_email=lambda email: usuario),
        validade_minutos_pix=15,
        relogio=relogio,
    )
    pacote_service = PacoteService(
        pagamento_service,
        pacote_repo=pacote_repo,
        relogio=relogio,
    )
    return pacote_service, pagamento_service, pacote_repo, pagamento_repo, gateway, relogio


@pytest.mark.parametrize(
    "metodo",
    [TipoPagamento.CARTAO_CREDITO, TipoPagamento.CARTAO_DEBITO],
)
def test_compra_com_cartao_aprova_e_ativa_pacote(monkeypatch, metodo):
    pacote_service, _, _, _, gateway, _ = criar_servicos(monkeypatch)

    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 1, metodo)

    assert pagamento.status == StatusPagamento.APROVADO
    assert pacote.ativo is True
    assert pacote.minutos_restantes == pacote.minutos_totais
    assert len(gateway.chamadas) == 1


def test_cartao_recusado_nao_ativa_nem_credita_pacote(monkeypatch):
    pacote_service, _, _, _, _, _ = criar_servicos(
        monkeypatch, resultado_cartao=StatusPagamento.RECUSADO
    )

    pacote, pagamento = pacote_service.comprar_pacote(
        EMAIL, 1, TipoPagamento.CARTAO_CREDITO
    )

    assert pagamento.status == StatusPagamento.RECUSADO
    assert pacote.ativo is False
    assert pacote.minutos_restantes == 0


def test_compra_pix_cria_pagamento_pendente_e_pacote_inativo(monkeypatch):
    pacote_service, _, _, _, gateway, relogio = criar_servicos(monkeypatch)

    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 2, TipoPagamento.PIX)

    assert pagamento.status == StatusPagamento.PENDENTE
    assert pacote.ativo is False
    assert pacote.minutos_restantes == 0
    assert pagamento.qr_code_pix is not None
    assert "27.00" in pagamento.qr_code_pix
    assert pagamento.expira_em == relogio() + timedelta(minutes=15)
    assert gateway.chamadas == []


def test_confirmar_pix_aprova_pagamento_e_ativa_pacote(monkeypatch):
    pacote_service, pagamento_service, _, _, _, _ = criar_servicos(monkeypatch)
    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 2, TipoPagamento.PIX)

    confirmado = pagamento_service.confirmar_pix(EMAIL, pagamento.id)

    assert confirmado.status == StatusPagamento.APROVADO
    assert pacote.ativo is True
    assert pacote.minutos_restantes == pacote.minutos_totais


def test_pix_expirado_e_cancelado_e_nao_ativa_pacote(monkeypatch):
    pacote_service, pagamento_service, _, _, _, relogio = criar_servicos(monkeypatch)
    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 1, TipoPagamento.PIX)
    relogio.agora += timedelta(minutes=16)

    with pytest.raises(HTTPException) as erro:
        pagamento_service.confirmar_pix(EMAIL, pagamento.id)

    assert erro.value.status_code == 409
    assert pagamento.status == StatusPagamento.CANCELADO
    assert pacote.ativo is False
    assert pacote.minutos_restantes == 0


def test_consulta_e_confirmacao_nao_permitem_acesso_a_outro_usuario(monkeypatch):
    pacote_service, pagamento_service, _, _, _, _ = criar_servicos(monkeypatch)
    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 1, TipoPagamento.PIX)

    with pytest.raises(HTTPException) as consulta:
        pacote_service.obter_pagamento_do_pacote(OUTRO_EMAIL, pacote.id)
    assert consulta.value.status_code == 404

    with pytest.raises(HTTPException) as confirmacao:
        pagamento_service.confirmar_pix(OUTRO_EMAIL, pagamento.id)
    assert confirmacao.value.status_code == 404


def test_listagem_atualiza_pix_vencido_e_exibe_status(monkeypatch):
    pacote_service, _, _, _, _, relogio = criar_servicos(monkeypatch)
    pacote, pagamento = pacote_service.comprar_pacote(EMAIL, 1, TipoPagamento.PIX)
    relogio.agora += timedelta(minutes=16)

    listados = pacote_service.listar_pacotes_com_status(EMAIL)

    assert pagamento.status == StatusPagamento.CANCELADO
    assert pacote.ativo is False
    assert listados[0].pagamento_status == StatusPagamento.CANCELADO


# --- Handlers da API: testes unitários sem iniciar servidor HTTP --------

def test_rota_confirmacao_pix_devolve_status(monkeypatch):
    usuario = SimpleNamespace(email=EMAIL)
    pagamento = SimpleNamespace(
        id=12,
        valor=15.0,
        tipo=TipoPagamento.PIX,
        status=StatusPagamento.APROVADO,
        qr_code_pix="BIKERENT-PIX|TESTE|15.00|20261129121500",
        expira_em=AGORA + timedelta(minutes=15),
    )
    monkeypatch.setattr(
        pix_router.pagamento_service,
        "confirmar_pix",
        lambda email, pagamento_id: pagamento,
    )

    resposta = pix_router.confirmar_pix(
        pix_router.ConfirmacaoPixRequest(pagamento_id=12), usuario
    )

    assert resposta.pagamento_id == 12
    assert resposta.pagamento_status == StatusPagamento.APROVADO


def test_rota_consulta_pagamento_do_pacote(monkeypatch):
    usuario = SimpleNamespace(email=EMAIL)
    pagamento = SimpleNamespace(
        id=13,
        valor=27.0,
        tipo=TipoPagamento.PIX,
        status=StatusPagamento.PENDENTE,
        qr_code_pix="BIKERENT-PIX|TESTE|27.00|20261129121500",
        expira_em=AGORA + timedelta(minutes=15),
    )
    monkeypatch.setattr(
        webclient.pacote_service,
        "obter_pagamento_do_pacote",
        lambda email, pacote_id: pagamento,
    )

    resposta = webclient.pagamento_do_pacote(7, usuario)

    assert resposta.pagamento_id == 13
    assert resposta.pagamento_status == StatusPagamento.PENDENTE
    assert resposta.valor == 27.0
