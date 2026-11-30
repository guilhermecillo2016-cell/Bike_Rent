"""
dominio/relatorio/service.py
------------------------------
Relatório analítico (UC3, RF-17, RN-11). O service é fino ([A19]): cria a
classe RelatorioAnalitico(inicio, fim) do diagrama, que valida o período, e
pede `consolidar_metricas()`, que busca os números agregados no repositório
de relatório (memória ou PostgreSQL) e aplica as regras.

Os filtros (período em dias de Brasília, estação, retrato da frota) estão
descritos nos repositórios: repository_relatorio.py e
postgres/repositorio_relatorio.py.
"""

from datetime import date
from typing import Optional

from dominio.estacao import service as estacao_service
from dominio.relatorio.relatorio_analitico import RelatorioAnalitico
from dominio.relatorio.schemas import HorarioPico, RelatorioAnaliticoPublic
from servicos_tecnicos.banco_de_dados.fabrica import repositorios


def to_public(relatorio: RelatorioAnalitico) -> RelatorioAnaliticoPublic:
    return RelatorioAnaliticoPublic(
        data_geracao=relatorio.data_geracao,
        inicio=relatorio.inicio,
        fim=relatorio.fim,
        estacao_id=relatorio.estacao_id,
        receita_total=relatorio.receita_total,
        receita_corridas=relatorio.receita_corridas,
        receita_pacotes=relatorio.receita_pacotes,
        total_locacoes=relatorio.total_locacoes,
        bicicletas_total=relatorio.bicicletas_total,
        bicicletas_ociosas=relatorio.bicicletas_ociosas,
        taxa_ociosidade=relatorio.taxa_ociosidade,
        total_avarias=relatorio.total_avarias,
        indice_quebras=relatorio.indice_quebras,
        horarios_pico=[HorarioPico(**vars(p)) for p in relatorio.horarios_pico],
        frota_por_status=relatorio.frota_por_status,
        avarias_pendentes=relatorio.avarias_pendentes,
    )


def gerar_relatorio(
    inicio: Optional[date] = None,
    fim: Optional[date] = None,
    estacao_id: Optional[int] = None,
) -> RelatorioAnaliticoPublic:
    """400 se o início é depois do fim; 404 se a estação não existe."""
    relatorio = RelatorioAnalitico(
        inicio, fim, estacao_id=estacao_id, fonte=repositorios().relatorio,
    )
    if estacao_id is not None:
        estacao_service.obter_estacao(estacao_id)
    relatorio.consolidar_metricas()
    return to_public(relatorio)
