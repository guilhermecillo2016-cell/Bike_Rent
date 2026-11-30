"""
apresentacao/saude.py
-----------------------
GET /health ([B13], RNF-05): público, sem autenticação. Responde se a API
está no ar e qual persistência está em uso (memoria ou postgres), para
monitoramento de disponibilidade.
"""

from fastapi import APIRouter

from servicos_tecnicos.banco_de_dados import fabrica

router = APIRouter(tags=["Saúde"])


@router.get("/health")
def saude() -> dict:
    return {"status": "ok", "persistencia": fabrica.persistencia()}
