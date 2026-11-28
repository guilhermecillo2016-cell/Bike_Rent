from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from dominio.pagamento.metodos_pagamento import (
    PagamentoCartaoCredito,
    PagamentoCartaoDebito,
    PagamentoPix,
)
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento


@pytest.mark.parametrize(
    ("estrategia_cls", "metodo_busca", "tipo"),
    [
        (
            PagamentoCartaoCredito,
            "get_credito_by_email",
            TipoPagamento.CARTAO_CREDITO,
        ),
        (
            PagamentoCartaoDebito,
            "get_debito_by_email",
            TipoPagamento.CARTAO_DEBITO,
        ),
    ],
)
def test_estrategia_busca_cartao_do_tipo_correto(
    estrategia_cls, metodo_busca, tipo
):
    cartao_repo = Mock()
    cartao_repo.get_credito_by_email.return_value = SimpleNamespace(token="tok_123")
    cartao_repo.get_debito_by_email.return_value = SimpleNamespace(token="tok_456")
    gateway = Mock()

    estrategia = estrategia_cls(cartao_repo, gateway)

    token = estrategia.obter_token_cartao("usuario@exemplo.com")

    assert token == ("tok_123" if tipo == TipoPagamento.CARTAO_CREDITO else "tok_456")
    getattr(cartao_repo, metodo_busca).assert_called_once_with("usuario@exemplo.com")

    outro_metodo = (
        "get_debito_by_email"
        if metodo_busca == "get_credito_by_email"
        else "get_credito_by_email"
    )
    getattr(cartao_repo, outro_metodo).assert_not_called()


@pytest.mark.parametrize(
    ("estrategia_cls", "metodo_busca", "tipo"),
    [
        (
            PagamentoCartaoCredito,
            "get_credito_by_email",
            TipoPagamento.CARTAO_CREDITO,
        ),
        (
            PagamentoCartaoDebito,
            "get_debito_by_email",
            TipoPagamento.CARTAO_DEBITO,
        ),
    ],
)
def test_estrategia_sem_cartao_lanca_http_400(estrategia_cls, metodo_busca, tipo):
    cartao_repo = Mock()
    getattr(cartao_repo, metodo_busca).return_value = None
    gateway = Mock()
    estrategia = estrategia_cls(cartao_repo, gateway)

    with pytest.raises(HTTPException) as exc:
        estrategia.obter_token_cartao("usuario@exemplo.com")

    assert exc.value.status_code == 400
    gateway.cobrar.assert_not_called()


@pytest.mark.parametrize(
    ("estrategia_cls", "tipo"),
    [
        (PagamentoCartaoCredito, TipoPagamento.CARTAO_CREDITO),
        (PagamentoCartaoDebito, TipoPagamento.CARTAO_DEBITO),
    ],
)
@pytest.mark.parametrize("resultado_gateway", [StatusPagamento.APROVADO, StatusPagamento.RECUSADO])
def test_estrategia_de_cartao_devolve_resultado_do_gateway(
    estrategia_cls, tipo, resultado_gateway
):
    cartao_repo = Mock()
    gateway = Mock()
    gateway.cobrar.return_value = resultado_gateway
    estrategia = estrategia_cls(cartao_repo, gateway)
    pagamento = SimpleNamespace(
        tipo=tipo,
        token_cartao="tok_cartao",
        valor=39.90,
    )

    resultado = estrategia.processar(pagamento, usuario=None)

    assert resultado == resultado_gateway
    gateway.cobrar.assert_called_once_with("tok_cartao", 39.90)


def test_pix_gera_codigo_e_retorna_pendente():
    agora = datetime(2026, 11, 28, 12, 0, 0)
    estrategia = PagamentoPix(relogio=lambda: agora)
    pagamento = SimpleNamespace(
        tipo=TipoPagamento.PIX,
        valor=25.50,
        qr_code_pix=None,
        expira_em=None,
    )

    resultado = estrategia.processar(pagamento, usuario=None)

    assert resultado == StatusPagamento.PENDENTE
    assert pagamento.qr_code_pix.startswith("BIKERENT-PIX|")
    assert pagamento.expira_em == datetime(2026, 11, 28, 12, 15, 0)
