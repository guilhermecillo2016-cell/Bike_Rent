"""
dominio/redistribuicao/schemas.py
-----------------------------------
Entrada e saída da API de redistribuição de frota ([A8]).
"""

from datetime import datetime

from pydantic import BaseModel, Field


class RedistribuicaoCreate(BaseModel):
    estacao_origem_id: int
    estacao_destino_id: int
    bicicleta_ids: list[int] = Field(min_length=1)


class RedistribuicaoPublic(BaseModel):
    id: int
    data_hora: datetime
    operador_email: str
    estacao_origem_id: int
    estacao_destino_id: int
    bicicleta_ids: list[int]
