"""
dominio/relatorio/relatorio_analitico.py
------------------------------------------
Classe `RelatorioAnalitico` do diagrama de classes (UC3, RF-17, RN-11, [A19]).

Construtor do diagrama: RelatorioAnalitico(inicio, fim). Atributos do
diagrama: id_relatorio, data_geracao, receita_total, taxa_ociosidade,
indice_quebras. Método do diagrama: consolidar_metricas().

"Calculado sob demanda a partir das locações, pagamentos e avarias; não é
persistido" (nota do diagrama): `consolidar_metricas()` pede os números já
agregados a uma `FonteDeMetricas` (o repositório de relatório, em memória ou
PostgreSQL) e aplica aqui as regras do relatório: receita total, as razões
(ociosidade e quebras) e o horário de pico de cada estação.
"""

import itertools
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from dominio.dinheiro import ZERO, dinheiro
from dominio.erros import RequisicaoInvalida
from dominio.tempo import agora


@dataclass(frozen=True)
class ContagemPorHora:
    """Quantas corridas começaram numa estação numa hora do dia (Brasília)."""
    estacao_id: int
    estacao_nome: str
    hora: int
    locacoes: int


@dataclass
class NumerosDoPeriodo:
    """O que a fonte devolve, já agregado (somas e contagens)."""
    receita_corridas: Decimal = ZERO
    receita_pacotes: Decimal = ZERO
    total_locacoes: int = 0
    bicicletas_total: int = 0
    bicicletas_ociosas: int = 0
    total_avarias: int = 0
    locacoes_por_hora: list[ContagemPorHora] = field(default_factory=list)
    frota_por_status: dict[str, int] = field(default_factory=dict)
    avarias_pendentes: int = 0


class FonteDeMetricas(ABC):
    """Contrato que o repositório de relatório cumpre (memória ou SQL)."""

    @abstractmethod
    def numeros(
        self, inicio: Optional[date], fim: Optional[date], estacao_id: Optional[int],
    ) -> NumerosDoPeriodo: ...


@dataclass(frozen=True)
class HorarioDePico:
    estacao_id: int
    estacao_nome: str
    total_locacoes: int
    hora_pico: int
    locacoes_na_hora_pico: int


class RelatorioAnalitico:
    """Não é persistido: `id_relatorio` identifica o relatório gerado
    enquanto a aplicação roda."""

    _ids = itertools.count(1)

    def __init__(
        self,
        inicio: Optional[date],
        fim: Optional[date],
        *,
        estacao_id: Optional[int] = None,
        fonte: Optional[FonteDeMetricas] = None,
    ):
        if inicio is not None and fim is not None and inicio > fim:
            raise RequisicaoInvalida("O início do período não pode ser depois do fim")
        self.id_relatorio = next(RelatorioAnalitico._ids)
        self.inicio, self.fim, self.estacao_id = inicio, fim, estacao_id
        self._fonte = fonte
        self.data_geracao: Optional[datetime] = None
        self.receita_total: Decimal = ZERO
        self.taxa_ociosidade = 0.0
        self.indice_quebras = 0.0
        # detalhamento mostrado na tela (RF-17, RN-11)
        self.receita_corridas: Decimal = ZERO
        self.receita_pacotes: Decimal = ZERO
        self.total_locacoes = 0
        self.bicicletas_total = 0
        self.bicicletas_ociosas = 0
        self.total_avarias = 0
        self.horarios_pico: list[HorarioDePico] = []
        self.frota_por_status: dict[str, int] = {}
        self.avarias_pendentes = 0

    def consolidar_metricas(self) -> "RelatorioAnalitico":
        """Preenche os atributos a partir dos números da fonte."""
        if self._fonte is None:
            raise RuntimeError("RelatorioAnalitico precisa de uma fonte de métricas")
        n = self._fonte.numeros(self.inicio, self.fim, self.estacao_id)

        self.receita_corridas = dinheiro(n.receita_corridas)
        self.receita_pacotes = dinheiro(n.receita_pacotes)
        self.receita_total = dinheiro(self.receita_corridas + self.receita_pacotes)

        self.total_locacoes = n.total_locacoes
        self.bicicletas_total, self.bicicletas_ociosas = n.bicicletas_total, n.bicicletas_ociosas
        self.taxa_ociosidade = self._razao(n.bicicletas_ociosas, n.bicicletas_total)
        self.total_avarias = n.total_avarias
        self.indice_quebras = self._razao(n.total_avarias, n.total_locacoes)  # avarias por corrida

        self.horarios_pico = self._horarios_de_pico(n.locacoes_por_hora)
        self.frota_por_status = dict(n.frota_por_status)
        self.avarias_pendentes = n.avarias_pendentes
        self.data_geracao = agora()
        return self

    @staticmethod
    def _razao(parte: int, todo: int) -> float:
        return round(parte / todo, 4) if todo else 0.0

    @staticmethod
    def _horarios_de_pico(contagens: list[ContagemPorHora]) -> list[HorarioDePico]:
        """Por estação: a hora com mais corridas; empate fica com a mais cedo."""
        por_estacao: dict[int, list[ContagemPorHora]] = {}
        for c in contagens:
            por_estacao.setdefault(c.estacao_id, []).append(c)
        picos = []
        for estacao_id in sorted(por_estacao):
            horas = por_estacao[estacao_id]
            pico = min(horas, key=lambda c: (-c.locacoes, c.hora))
            picos.append(HorarioDePico(
                estacao_id=estacao_id,
                estacao_nome=pico.estacao_nome,
                total_locacoes=sum(c.locacoes for c in horas),
                hora_pico=pico.hora,
                locacoes_na_hora_pico=pico.locacoes,
            ))
        return picos
