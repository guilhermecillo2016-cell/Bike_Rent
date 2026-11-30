"""
dominio/locacao/schemas.py
----------------------------
Schemas do domínio Locacao — início de corrida (B3).
"""
from typing import Optional

from datetime import datetime
from pydantic import BaseModel, Field

from dominio import tamanhos

from servicos_tecnicos.banco_de_dados.enums import StatusPagamento


class LocacaoCreate(BaseModel):
    qr_code: str = Field(min_length=1, max_length=tamanhos.BICICLETA_QR_CODE)


class LocacaoPublic(BaseModel):
    id: int
    bicicleta_id: int
    estacao_origem_id: int
    data_hora_inicio: datetime
    em_andamento: bool

class LocacaoAndamento(BaseModel):
    locacao_id: int
    bicicleta_id: int
    estacao_origem_id: int
    estacao_origem_nome: str
    data_hora_inicio: datetime
    duracao_segundos: int
    duracao_minutos: int          # minutos iniciados (teto), base da tarifa
    minutos_pacote: int           # quanto do saldo do pacote cobriria a corrida
    custo_estimado: float         # só o excedente, já descontado o pacote

class HistoricoCorrida(BaseModel):
    """Item do histórico de corridas do ciclista (HU 4, [B14])."""
    locacao_id: int
    data_hora_inicio: datetime
    data_hora_fim: Optional[datetime] = None      # None enquanto a corrida não termina
    em_andamento: bool
    estacao_origem_nome: str
    estacao_destino_nome: Optional[str] = None
    duracao_minutos: Optional[int] = None
    valor_total: Optional[float] = None            # só o excedente (RN-04/RN-05)
    pagamento_status: Optional[StatusPagamento] = None
    cobranca_pendente: bool
    comprovante_id: Optional[int] = None


class EncerrarLocacaoRequest(BaseModel):
    estacao_id: int = Field(gt=0)
    descricao_avaria: Optional[str] = Field(default=None, max_length=tamanhos.AVARIA_DESCRICAO)

class LocacaoEncerrada(BaseModel):
    locacao_id: int
    bicicleta_id: int
    estacao_origem_id: int
    estacao_destino_id: int
    data_hora_inicio: datetime
    data_hora_fim: datetime
    duracao_segundos: int
    duracao_minutos: int
    minutos_pacote: int            # minutos abatidos do pacote
    valor_total: float             # só o excedente (RN-04/RN-05)
    pagamento_status: Optional[StatusPagamento] = None  # None = nada cobrado/cobrança não feita
    cobranca_pendente: bool        # True se havia valor a cobrar e não foi aprovado
    bicicleta_em_manutencao: bool  # bloqueio agendado foi aplicado
    avaria_reportada: bool = False
    comprovante_id: Optional[int] = None