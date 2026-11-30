"""
dominio/dinheiro.py
---------------------
Valores monetários ([A23]): `Decimal` com 2 casas e arredondamento
ROUND_HALF_UP, como as colunas NUMERIC(10,2) do mapeamento
(Classes-bike-rent.pdf). Na API o valor continua saindo como número JSON.
"""

from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")
ZERO = Decimal("0.00")


def dinheiro(valor) -> Decimal:
    """Converte para Decimal com 2 casas. Float passa por str para não
    carregar o erro binário (0.1 -> Decimal("0.10"))."""
    if not isinstance(valor, Decimal):
        valor = Decimal(str(valor))
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)
