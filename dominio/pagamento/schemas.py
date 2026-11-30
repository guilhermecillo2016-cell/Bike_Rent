"""
dominio/pagamento/schemas.py
------------------------------
Schemas do domínio Pagamento — História "Vincular Método de
Pagamento" (3).

CartaoCreate é o que o cliente envia (inclui dados sensíveis que
nunca são armazenados). CartaoPublic é o que a API devolve/lista —
só dados tokenizados e não sensíveis.
"""

import calendar
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from dominio import tamanhos


class CartaoCreate(BaseModel):
    numero_cartao: str = Field(min_length=12, max_length=19)
    nome_titular: str = Field(max_length=tamanhos.CARTAO_NOME_TITULAR)
    validade: str = Field(pattern=r"^\d{2}/\d{2}$", description="Formato MM/AA")
    cvv: str = Field(min_length=3, max_length=4)
    apelido: Optional[str] = Field(default=None, max_length=tamanhos.CARTAO_APELIDO)
    tipo: str = Field(default="crédito", description="crédito ou débito")

    def validade_como_data(self) -> Optional[date]:
        """MM/AA -> último dia do mês (Cartao.validade); None se o mês é inválido."""
        mes, ano = (int(p) for p in self.validade.split("/"))
        if not 1 <= mes <= 12:
            return None
        ano += 2000
        return date(ano, mes, calendar.monthrange(ano, mes)[1])

class CartaoPublic(BaseModel):
    token: str
    bandeira: str
    ultimos_digitos: str
    nome_titular: str
    validade: str
    apelido: Optional[str] = None
    tipo: str

    @field_validator("validade", mode="before")
    @classmethod
    def _validade_mm_aa(cls, valor):
        """No domínio é date; na API continua MM/AA."""
        return valor.strftime("%m/%y") if isinstance(valor, date) else valor
