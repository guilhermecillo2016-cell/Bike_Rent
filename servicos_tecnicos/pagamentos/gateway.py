"""Gateway de pagamento SIMULADO (RF-12).

Não faz chamada de rede. Corrida e compra de pacote usam o mesmo gateway;
crédito e débito são identificados pelo token recebido, sem lógica específica
por bandeira ou modalidade neste serviço técnico.

Para testar o fluxo de recusa, use o cartão de teste cujo token é
`TOKEN_CARTAO_RECUSADO`: toda cobrança nele é RECUSADA. Qualquer outro token
válido é APROVADO.
"""

from servicos_tecnicos.banco_de_dados.enums import StatusPagamento

TOKEN_CARTAO_RECUSADO = "tok_test_recusado"


class GatewayPagamento:
    """Classe `GatewayPagamento` do diagrama (serviço técnico simulado)."""

    def cobrar(self, token: str, valor: float) -> StatusPagamento:
        """Simula a cobrança de `valor` no cartão identificado por `token`.

        O gateway atende tanto cartões de crédito quanto de débito.

        Devolve APROVADO ou RECUSADO; nunca levanta exceção por recusa.
        """
        if not token or token == TOKEN_CARTAO_RECUSADO:
            return StatusPagamento.RECUSADO
        return StatusPagamento.APROVADO


# Instância padrão; a função de módulo abaixo continua valendo para quem já
# a importava.
gateway_padrao = GatewayPagamento()


def cobrar(token: str, valor: float) -> StatusPagamento:
    return gateway_padrao.cobrar(token, valor)
