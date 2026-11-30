"""
servicos_tecnicos/mapas/rota.py
---------------------------------
Rota até a estação (HU 3, RF-05, [B16]): interface `ProvedorRota` e a
implementação simulada, sem internet nem chave de API.

`ProvedorRotaSimulado`: distância em linha reta pela Haversine da própria
Geolocalizacao, tempo pela velocidade média (ROTA_VELOCIDADE_KMH, padrão
15 km/h) e geometria como lista de pontos [latitude, longitude]. Um provedor
real (por exemplo, OSRM) entraria como outra implementação da mesma
interface, sem mudar `Mapas` nem a rota da API.
"""

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from dominio.geolocalizacao.geolocalizacao import Geolocalizacao


@dataclass(frozen=True)
class Rota:
    """Resposta de qualquer provedor de rota."""
    distancia_metros: float
    tempo_estimado_segundos: int
    geometria: list[tuple[float, float]]  # pontos (latitude, longitude), da origem ao destino


class ProvedorRota(ABC):
    @abstractmethod
    def calcular(self, origem: Geolocalizacao, destino: Geolocalizacao) -> Rota: ...


class ProvedorRotaSimulado(ProvedorRota):
    def __init__(self, velocidade_kmh: float | None = None, pontos: int = 10):
        if velocidade_kmh is None:
            velocidade_kmh = float(os.getenv("ROTA_VELOCIDADE_KMH", "15"))
        if velocidade_kmh <= 0:
            raise ValueError("A velocidade média precisa ser maior que zero")
        self.velocidade_kmh = velocidade_kmh
        self.pontos = max(2, pontos)

    def calcular(self, origem: Geolocalizacao, destino: Geolocalizacao) -> Rota:
        distancia = origem.calcular_distancia_em_metros(destino)
        segundos = round(distancia / (self.velocidade_kmh / 3.6))
        passos = self.pontos - 1
        geometria = [
            (
                origem.latitude + (destino.latitude - origem.latitude) * i / passos,
                origem.longitude + (destino.longitude - origem.longitude) * i / passos,
            )
            for i in range(self.pontos)
        ]
        return Rota(distancia_metros=round(distancia, 1), tempo_estimado_segundos=segundos,
                    geometria=geometria)
