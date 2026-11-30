"""
dominio/pagamento/cartao.py
-----------------------------------
Classe `Cartao` do diagrama: cartão tokenizado do usuário.
Nunca guarda número completo nem CVV.

`id_cartao` é dado pelo repositório ao salvar ([A23]). `validade` é uma
data (CARTAO.VALIDADE é DATE): o último dia do mês impresso no cartão. O
formato MM/AA existe só na API (schemas).
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional

from dominio.tempo import agora


@dataclass
class Cartao:
    token: str
    ultimos_digitos: str
    bandeira: str
    nome_titular: str
    validade: date
    tipo: str
    apelido: Optional[str] = None
    id_cartao: Optional[int] = None

    def vencido(self, hoje: Optional[date] = None) -> bool:
        """Vale até o último dia do mês da validade."""
        return self.validade < (hoje or agora().date())
