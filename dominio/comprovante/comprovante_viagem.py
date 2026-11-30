"""
dominio/comprovante/comprovante_viagem.py
-------------------------------------------------
Classe `ComprovanteViagem` do diagrama: comprovante digital da corrida
(RF-13). `gerar_extrato_formatado()` ([B21]) devolve o extrato em texto, só
com os dados do comprovante e dos objetos ligados a ele (sem repositório).
Nunca mostra o número completo do cartão (RNF-09).
"""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from dominio.dinheiro import dinheiro
from dominio.tempo import agora, no_fuso_local
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento

_TIPO_DO_CARTAO = {TipoPagamento.CARTAO_CREDITO: "crédito", "credito": "crédito", TipoPagamento.CARTAO_DEBITO: "débito"}
_SITUACAO = {
    StatusPagamento.PENDENTE: "pendente",
    StatusPagamento.APROVADO: "aprovado",
    StatusPagamento.RECUSADO: "recusado",
    StatusPagamento.CANCELADO: "cancelado",
}


def _reais(valor: Decimal) -> str:
    """Decimal(1234.5) -> "R$ 1.234,50"."""
    texto = f"{dinheiro(valor):,.2f}"
    return "R$ " + texto.replace(",", "_").replace(".", ",").replace("_", ".")

if TYPE_CHECKING:
    from dominio.locacao.locacao import Locacao
    from dominio.pagamento.pagamento import Pagamento


class ComprovanteViagem:
    """Construtor do diagrama: ComprovanteViagem(locacao, pagamento).

    O resumo do trajeto e a tarifa aplicada saem da própria locação
    (que já deve estar encerrada). `pagamento` é None quando o pacote
    cobriu a corrida inteira ou quando a cobrança não pôde ser feita. O
    id (`id_comprovante`) é dado pelo repositório.
    """

    def __init__(
        self,
        locacao: "Locacao",
        pagamento: Optional["Pagamento"] = None,
        *,
        id_comprovante: Optional[int] = None,
    ):
        self.id_comprovante = id_comprovante
        self.locacao = locacao
        self.pagamento = pagamento
        self.data_emissao = agora()
        self.resumo_trajeto = f"{locacao.estacao_origem.nome} → {locacao.estacao_destino.nome}"
        self.tarifa_aplicada = dinheiro(locacao.valor_total or 0)
        # Entra nas listas da locação e do pagamento ([A21]).
        locacao._registrar_comprovante(self)
        if pagamento is not None:
            pagamento._registrar_comprovante(self)

    def __repr__(self) -> str:
        return (
            f"ComprovanteViagem(id_comprovante={self.id_comprovante!r}, "
            f"locacao_id={self.locacao_id!r}, pagamento_id={self.pagamento_id!r})"
        )

    # --- Forma de pagamento e extrato -------------------------------------
    @property
    def pago_com_pacote(self) -> bool:
        """O pacote cobriu a corrida inteira: nada foi cobrado."""
        return self.tarifa_aplicada == 0

    def _descricao_do_cartao(self) -> str:
        """"Visa crédito final 1111", pelos cartões do próprio usuário ([C15])."""
        for c in self.locacao.usuario.cartoes:
            if c.token == self.pagamento.token_cartao:
                return f"{c.bandeira} {_TIPO_DO_CARTAO.get(c.tipo, 'débito')} final {c.ultimos_digitos}"
        return "Cartão"

    def forma_de_pagamento(self) -> str:
        """Como a corrida foi paga (mesmo texto que a API devolve)."""
        if self.pago_com_pacote:
            return "Pago com pacote de minutos"
        if self.pagamento is None:
            return "Cobrança pendente"
        cartao = self._descricao_do_cartao()
        return f"Pacote de minutos + {cartao}" if self.locacao.minutos_pacote else cartao

    def gerar_extrato_formatado(self) -> str:
        """Extrato do comprovante em texto (método do diagrama, RF-13): emissão,
        trajeto, duração, minutos do pacote, tarifa e pagamento."""
        emissao = no_fuso_local(self.data_emissao).strftime("%d/%m/%Y %H:%M")
        linhas = [
            "BIKE RENT - COMPROVANTE DE VIAGEM"
            + (f" Nº {self.id_comprovante}" if self.id_comprovante is not None else ""),
            f"Emitido em: {emissao} (horário de Brasília)",
            f"Trajeto: {self.resumo_trajeto}",
            f"Duração: {self.locacao.duracao_minutos or 0} min",
            f"Minutos do pacote usados: {self.locacao.minutos_pacote} min",
            f"Tarifa aplicada: {_reais(self.tarifa_aplicada)}",
            f"Pagamento: {self.forma_de_pagamento()}",
        ]
        if self.pagamento is not None:
            linhas.append(f"Situação do pagamento: {_SITUACAO.get(self.pagamento.status, str(self.pagamento.status))}")
        return "\n".join(linhas)

    # --- nomes antigos, só leitura ----------------------------------------
    @property
    def id(self) -> Optional[int]:
        return self.id_comprovante

    @property
    def locacao_id(self) -> Optional[int]:
        return self.locacao.id_locacao

    @property
    def pagamento_id(self) -> Optional[int]:
        return getattr(self.pagamento, "id", None)
