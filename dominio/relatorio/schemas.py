"""
dominio/relatorio/schemas.py
------------------------------
Saída da API do relatório analítico (UC3, RF-17), montada a partir da classe
RelatorioAnalitico do diagrama (relatorio_analitico.py, [A19]). Nada disso é
guardado: o relatório é calculado a cada pedido.
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class HorarioPico(BaseModel):
    estacao_id: int
    estacao_nome: str
    total_locacoes: int
    hora_pico: int  # 0 a 23
    locacoes_na_hora_pico: int


class RelatorioAnaliticoPublic(BaseModel):
    data_geracao: datetime

    # filtros aplicados (None = sem filtro)
    inicio: Optional[date] = None
    fim: Optional[date] = None
    estacao_id: Optional[int] = None

    receita_total: float
    receita_corridas: float
    receita_pacotes: float

    total_locacoes: int

    bicicletas_total: int
    bicicletas_ociosas: int
    taxa_ociosidade: float  # 0 a 1

    total_avarias: int
    indice_quebras: float  # avarias por locação

    horarios_pico: list[HorarioPico]

    # Status de manutenção da frota (RN-11, [C17]): retrato do momento.
    frota_por_status: dict[str, int]  # DISPONIVEL, EM_USO, EM_MANUTENCAO, BLOQUEADA
    avarias_pendentes: int
