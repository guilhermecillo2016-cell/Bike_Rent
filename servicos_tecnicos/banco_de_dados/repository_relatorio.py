"""
servicos_tecnicos/banco_de_dados/repository_relatorio.py
-----------------------------------------------------------
Fonte em memória dos números do relatório analítico ([A19]): a mesma lógica
de antes, agora atrás da interface `RepositorioRelatorio`. As regras do
relatório (razões, receita total, horário de pico) ficam na classe
RelatorioAnalitico; aqui só se filtra, soma e conta.

Filtros (os mesmos da versão PostgreSQL):
- período: dia de Brasília entre inicio e fim (inclusivos); sem data = sem limite.
- estação: corrida conta na estação onde começou; pacote não pertence a
  nenhuma estação; avaria conta pela estação atual da bicicleta; ociosidade
  e frota: as bicicletas que estão hoje na estação.
- frota por status e avarias pendentes: retrato do momento (sem período).
"""

from collections import Counter
from datetime import date, datetime
from typing import Optional

from dominio.relatorio.relatorio_analitico import ContagemPorHora, NumerosDoPeriodo
from dominio.tempo import hoje_local, no_fuso_local
from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.banco_de_dados.enums import StatusAvaria, StatusBicicleta, StatusPagamento
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioRelatorio
from dominio.dinheiro import ZERO


def _no_periodo(momento: datetime, inicio: Optional[date], fim: Optional[date]) -> bool:
    dia = hoje_local(momento)
    return (inicio is None or dia >= inicio) and (fim is None or dia <= fim)


def _estacao_da_bicicleta(bicicleta_id: int) -> Optional[int]:
    bicicleta = memoria.bicicletas.get(bicicleta_id)
    return bicicleta.estacao_id if bicicleta else None


class RepositorioRelatorioMemoria(RepositorioRelatorio):
    def numeros(self, inicio, fim, estacao_id) -> NumerosDoPeriodo:
        todas = list(memoria.locacoes.values())
        locacoes_periodo = [l for l in todas if _no_periodo(l.data_hora_inicio, inicio, fim)]
        locacoes = [
            l for l in locacoes_periodo
            if estacao_id is None or l.estacao_origem_id == estacao_id
        ]

        corridas = pacotes = ZERO
        da_estacao = (
            None if estacao_id is None
            else {l.id for l in todas if l.estacao_origem_id == estacao_id}
        )
        for p in memoria.pagamentos.values():
            if p.status != StatusPagamento.APROVADO or not _no_periodo(p.data_hora, inicio, fim):
                continue
            if p.locacao_id is not None and (da_estacao is None or p.locacao_id in da_estacao):
                corridas += p.valor
            elif p.pacote_id is not None and da_estacao is None:
                pacotes += p.valor

        bicicletas = [
            b for b in memoria.bicicletas.values()
            if estacao_id is None or b.estacao_id == estacao_id
        ]
        usadas = {l.bicicleta_id for l in locacoes_periodo}

        avarias = [
            a for a in memoria.avarias.values()
            if estacao_id is None or _estacao_da_bicicleta(a.bicicleta_id) == estacao_id
        ]

        por_hora = Counter(
            (l.estacao_origem_id, no_fuso_local(l.data_hora_inicio).hour) for l in locacoes
        )
        frota = Counter(b.status for b in bicicletas)
        return NumerosDoPeriodo(
            receita_corridas=corridas,
            receita_pacotes=pacotes,
            total_locacoes=len(locacoes),
            bicicletas_total=len(bicicletas),
            bicicletas_ociosas=sum(1 for b in bicicletas if b.id not in usadas),
            total_avarias=sum(1 for a in avarias if _no_periodo(a.data_hora, inicio, fim)),
            locacoes_por_hora=[
                ContagemPorHora(e, memoria.estacoes[e].nome, hora, n)
                for (e, hora), n in sorted(por_hora.items())
            ],
            frota_por_status={str(s): frota.get(s, 0) for s in StatusBicicleta},
            avarias_pendentes=sum(1 for a in avarias if a.status == StatusAvaria.PENDENTE),
        )


padrao = RepositorioRelatorioMemoria()
