from datetime import datetime

from pydantic import BaseModel, ConfigDict

from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento


class ItemCatalogo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    minutos: int
    preco: float
    validade_dias: int


class CompraPacoteRequest(BaseModel):
    item_id: int
    # Mantém compatibilidade com clientes antigos que não enviam `metodo`.
    metodo: TipoPagamento = TipoPagamento.CARTAO_CREDITO


class PacoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    minutos_totais: int
    minutos_restantes: int
    data_validade: datetime
    ativo: bool
    pagamento_status: StatusPagamento | None = None


class PacoteCompradoResponse(BaseModel):
    pacote: PacoteResponse
    pagamento_id: int
    pagamento_status: StatusPagamento
    valor: float
    qr_code_pix: str | None = None
    expira_em: datetime | None = None


class PagamentoPacoteResponse(BaseModel):
    pagamento_id: int
    valor: float
    tipo: TipoPagamento
    pagamento_status: StatusPagamento
    qr_code_pix: str | None = None
    expira_em: datetime | None = None

