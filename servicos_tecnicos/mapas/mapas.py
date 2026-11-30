"""Serviço técnico de mapas (simulado, sem rede): estações mais próximas e
rota até a estação ([B16])."""

from typing import Optional

from dominio.geolocalizacao.geolocalizacao import Geolocalizacao
from servicos_tecnicos.banco_de_dados.fabrica import repositorios
from servicos_tecnicos.mapas.rota import ProvedorRota, ProvedorRotaSimulado, Rota


class Mapas:
    """Classe `Mapas` do diagrama (serviço técnico). A rota é calculada pelo
    `ProvedorRota` recebido (padrão: o simulado, sem internet)."""

    def __init__(self, provedor_rota: Optional[ProvedorRota] = None):
        self.provedor_rota = provedor_rota or ProvedorRotaSimulado()

    def rota(self, origem: Geolocalizacao, estacao) -> Rota:
        """Rota de `origem` até a estação, pelo provedor em uso."""
        return self.provedor_rota.calcular(origem, self._localizacao(estacao))

    @staticmethod
    def _localizacao(estacao) -> Geolocalizacao:
        # SUPOSIÇÃO: a estação guarda `latitude` e `longitude` como atributos.
        return Geolocalizacao(estacao.latitude, estacao.longitude)

    def estacoes_mais_proximas(self, lat: float, lng: float, n: int, estacoes=None):
        """As `n` estações mais próximas de (lat, lng), da mais perto para a mais longe.

        Devolve uma lista de pares (estacao, distancia_em_metros). Se `estacoes` não
        for informado, usa todas as estações do repositório. Quem chama decide quais
        estações são elegíveis (ex.: sem as BLOQUEADAS) e passa a lista já filtrada.
        """
        if n <= 0:
            return []
        if estacoes is None:
            estacoes = repositorios().estacao.list_all()
        origem = Geolocalizacao(lat, lng)
        pares = [(e, origem.calcular_distancia_em_metros(self._localizacao(e))) for e in estacoes]
        pares.sort(key=lambda par: par[1])
        return pares[:n]


mapas_padrao = Mapas()


def estacoes_mais_proximas(lat: float, lng: float, n: int, estacoes=None):
    return mapas_padrao.estacoes_mais_proximas(lat, lng, n, estacoes=estacoes)


def rota(origem: Geolocalizacao, estacao) -> Rota:
    return mapas_padrao.rota(origem, estacao)


def definir_provedor_rota(provedor: Optional[ProvedorRota]) -> None:
    """Troca o provedor de rota (testes, ou um real no futuro); None volta ao simulado."""
    mapas_padrao.provedor_rota = provedor or ProvedorRotaSimulado()
