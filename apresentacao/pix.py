"""Endpoint de simulação de confirmação de pagamento PIX."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from dominio.pagamento import service as pagamento_service
from dominio.pacote.schemas import PagamentoPacoteResponse
from dominio.usuario.usuario import Usuario
from dominio.usuario import service as usuario_service


router = APIRouter(prefix="/pix", tags=["PIX"])


class ConfirmacaoPixRequest(BaseModel):
    pagamento_id: int = Field(gt=0)


def _para_resposta(pagamento):
    pagamento_id = getattr(
        pagamento, "id", getattr(pagamento, "id_pagamento", None)
    )
    return PagamentoPacoteResponse(
        pagamento_id=pagamento_id,
        valor=pagamento.valor,
        tipo=pagamento.tipo,
        pagamento_status=pagamento.status,
        qr_code_pix=getattr(pagamento, "qr_code_pix", None),
        expira_em=getattr(pagamento, "expira_em", None),
    )


@router.post("/confirmacao", response_model=PagamentoPacoteResponse)
def confirmar_pix(
    dados: ConfirmacaoPixRequest,
    usuario: Usuario = Depends(usuario_service.get_current_user),
):
    pagamento = pagamento_service.confirmar_pix(
        usuario.email, dados.pagamento_id
    )
    return _para_resposta(pagamento)
