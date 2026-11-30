"""
dominio/estacao/schemas.py
----------------------------
Schemas do domínio Estacao — História "Criar Estação" (2).
"""

from pydantic import BaseModel, Field

from dominio import tamanhos
from servicos_tecnicos.banco_de_dados.enums import StatusEstacao


class EstacaoCreate(BaseModel):
    nome: str = Field(max_length=tamanhos.ESTACAO_NOME)
    endereco: str = Field(max_length=tamanhos.ESTACAO_ENDERECO)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    capacidade_total: int = Field(gt=0)


class StatusEstacaoUpdate(BaseModel):
    status: StatusEstacao


class EstacaoPublic(BaseModel):
    id: int
    nome: str
    endereco: str
    latitude: float
    longitude: float
    capacidade_total: int
    vagas_disponiveis: int
    status: StatusEstacao
    bicicletas_disponiveis: int
