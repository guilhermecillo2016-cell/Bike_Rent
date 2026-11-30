"""
tests/dubles.py
-----------------
Objetos de domínio reais para os dublês dos testes ([A21]). Desde que as
classes filhas se registram nas listas das classes pai (Pagamento entra em
Locacao.pagamentos / PacoteMinutos.pagamentos; ComprovanteViagem entra em
Locacao.comprovante / Pagamento.comprovantes), um dublê não pode mais ser um
SimpleNamespace sem esses métodos: ele passa a ser o objeto de verdade.
"""

from datetime import datetime

from dominio.bicicleta.bicicleta import Bicicleta
from dominio.estacao.estacao import Estacao
from dominio.locacao.locacao import Locacao
from dominio.pacote.pacote_minutos import PacoteMinutos
from dominio.pagamento.pagamento import Pagamento
from dominio.tempo import UTC
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento


def locacao(id_locacao: int) -> Locacao:
    return Locacao(
        Usuario("Teste", "teste@x.com"), Bicicleta(1, "QR-TESTE"), Estacao(1, "E", "Rua", 5),
        id_locacao=id_locacao,
    )


def pacote(id_pacote: int) -> PacoteMinutos:
    return PacoteMinutos(30, datetime(2099, 1, 1, tzinfo=UTC), id_pacote=id_pacote)


def pagamento_com_status(valor, status: StatusPagamento) -> Pagamento:
    """Pagamento de corrida já no `status` pedido (dublê de cobrar_corrida)."""
    pagamento = Pagamento(valor, TipoPagamento.CARTAO_CREDITO)
    pagamento.status = StatusPagamento(status)
    return pagamento
