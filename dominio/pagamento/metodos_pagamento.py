"""
Estratégias para as formas de pagamento (RF-12, RN-07).

Cada estratégia sabe preparar e processar um pagamento do seu TipoPagamento.
O resultado pode ser imediato (APROVADO/RECUSADO) ou assíncrono (PENDENTE),
como no PIX.

    MetodoPagamento (ABC)
      |-- PagamentoCartaoCredito   localiza o crédito e cobra no gateway
      |-- PagamentoCartaoDebito    localiza o débito e cobra no gateway
      `-- PagamentoPix             gera o código "copia e cola" e fica PENDENTE

A estratégia não altera o status do pagamento: devolve o resultado e quem
chama aplica a transição. O gateway é injetado e só precisa implementar
`cobrar(token, valor)`.
"""

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Callable, ClassVar, Optional, Protocol

from fastapi import HTTPException, status

from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento

if TYPE_CHECKING:
    from dominio.pagamento.pagamento import Pagamento
    from dominio.usuario.usuario import Usuario


class GatewayCobranca(Protocol):
    """Contrato mínimo exigido pelas estratégias de cartão."""

    def cobrar(self, token: str, valor: float) -> StatusPagamento: ...


class MetodoPagamento(ABC):
    """Interface comum das estratégias de pagamento.

    `obter_token_cartao` é uma etapa de preparação. Por padrão, não há cartão
    (caso do PIX). As estratégias de cartão sobrescrevem esse método para
    localizar o cartão do tipo correto do usuário.
    """

    tipo: ClassVar[TipoPagamento]

    def obter_token_cartao(self, email_usuario: str) -> Optional[str]:
        """Prepara o pagamento; retorna None para métodos sem cartão."""
        return None

    @abstractmethod
    def processar(
        self, pagamento: "Pagamento", usuario: Optional["Usuario"]
    ) -> StatusPagamento:
        """Processa e retorna APROVADO, RECUSADO ou PENDENTE.

        O contrato aceita PENDENTE para métodos assíncronos, cuja confirmação
        ocorre posteriormente (por exemplo, o PIX).
        """

    def _conferir_tipo(self, pagamento: "Pagamento") -> None:
        if pagamento.tipo != self.tipo:
            raise ValueError(
                f"{type(self).__name__} atende {self.tipo}, não {pagamento.tipo}"
            )


class _PagamentoCartao(MetodoPagamento):
    """Comportamento compartilhado pelas estratégias de crédito e débito."""

    mensagem_cartao_ausente: ClassVar[str]

    def __init__(self, cartao_repo, gateway: GatewayCobranca):
        self.cartao_repo = cartao_repo
        self.gateway = gateway

    @abstractmethod
    def _buscar_cartao(self, email_usuario: str):
        """Busca o cartão específico desta estratégia."""

    def obter_token_cartao(self, email_usuario: str) -> str:
        cartao = self._buscar_cartao(email_usuario)
        if cartao is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=self.mensagem_cartao_ausente,
            )
        return cartao.token

    def processar(
        self, pagamento: "Pagamento", usuario: Optional["Usuario"]
    ) -> StatusPagamento:
        self._conferir_tipo(pagamento)
        return self.gateway.cobrar(pagamento.token_cartao, pagamento.valor)


class PagamentoCartaoCredito(_PagamentoCartao):
    tipo = TipoPagamento.CARTAO_CREDITO
    mensagem_cartao_ausente = "Usuário não possui cartão de crédito cadastrado"

    def _buscar_cartao(self, email_usuario: str):
        return self.cartao_repo.get_credito_by_email(email_usuario)


class PagamentoCartaoDebito(_PagamentoCartao):
    tipo = TipoPagamento.CARTAO_DEBITO
    mensagem_cartao_ausente = "Usuário não possui cartão de débito cadastrado"

    def _buscar_cartao(self, email_usuario: str):
        return self.cartao_repo.get_debito_by_email(email_usuario)


class PagamentoPix(MetodoPagamento):
    """PIX simulado: gera o código e deixa o pagamento PENDENTE.

    A confirmação e o cancelamento por vencimento (`verificar_status_pix`)
    são tratados à parte, na [C13].
    """

    tipo = TipoPagamento.PIX

    def __init__(
        self,
        validade_minutos: int = 15,
        relogio: Callable[[], datetime] = datetime.now,
    ):
        self.validade_minutos = validade_minutos
        self.relogio = relogio

    def gerar_codigo(self, valor: float, validade: datetime) -> str:
        """Código simulado: identificador único, valor e validade."""
        return (
            f"BIKERENT-PIX|{uuid.uuid4().hex[:16].upper()}"
            f"|{valor:.2f}|{validade:%Y%m%d%H%M%S}"
        )

    def processar(
        self, pagamento: "Pagamento", usuario: Optional["Usuario"]
    ) -> StatusPagamento:
        self._conferir_tipo(pagamento)
        validade = self.relogio() + timedelta(minutes=self.validade_minutos)
        pagamento.qr_code_pix = self.gerar_codigo(pagamento.valor, validade)
        pagamento.expira_em = validade
        return StatusPagamento.PENDENTE
