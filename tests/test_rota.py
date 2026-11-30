"""
tests/test_rota.py
--------------------
[B16] HU 3 (RF-05): rota até a estação. ProvedorRota (interface) com o
ProvedorRotaSimulado (sem internet), Mapas.rota e
GET /webclient/estacoes/{id}/rota.
"""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from dominio.estacao import disponibilidade, service as estacao_service
from dominio.estacao.schemas import EstacaoCreate
from dominio.geolocalizacao.geolocalizacao import Geolocalizacao
from main import app
from servicos_tecnicos import mapas
from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.banco_de_dados.enums import StatusEstacao
from servicos_tecnicos.mapas import Mapas, ProvedorRota, ProvedorRotaSimulado, Rota

PAULISTA = Geolocalizacao(-23.5614, -46.6559)
SE = Geolocalizacao(-23.5505, -46.6333)


@pytest.fixture(autouse=True)
def _limpa():
    memoria.estacoes.clear()
    memoria._contadores.clear()
    yield
    memoria.estacoes.clear()
    mapas.definir_provedor_rota(None)


def _estacao(lat=-23.5505, lng=-46.6333, status=None):
    e = estacao_service.criar_estacao(EstacaoCreate(nome="Sé", endereco="Praça da Sé", latitude=lat,
                                                    longitude=lng, capacidade_total=10))
    if status:
        e.set_status(status)
    return e


# --- Provedor simulado ------------------------------------------------------------
def test_distancia_e_a_haversine_da_geolocalizacao():
    rota = ProvedorRotaSimulado().calcular(PAULISTA, SE)
    esperada = PAULISTA.calcular_distancia_em_metros(SE)
    assert rota.distancia_metros == pytest.approx(esperada, abs=0.1)
    assert 2_400 < rota.distancia_metros < 2_700  # Paulista -> Sé, em linha reta


def test_tempo_pela_velocidade_media():
    rota = ProvedorRotaSimulado(velocidade_kmh=15).calcular(PAULISTA, SE)
    assert rota.tempo_estimado_segundos == round(rota.distancia_metros / (15 / 3.6))
    mais_rapido = ProvedorRotaSimulado(velocidade_kmh=30).calcular(PAULISTA, SE)
    assert mais_rapido.tempo_estimado_segundos == pytest.approx(rota.tempo_estimado_segundos / 2, abs=1)


def test_velocidade_padrao_configuravel(monkeypatch):
    assert ProvedorRotaSimulado().velocidade_kmh == 15
    monkeypatch.setenv("ROTA_VELOCIDADE_KMH", "20")
    assert ProvedorRotaSimulado().velocidade_kmh == 20
    with pytest.raises(ValueError):
        ProvedorRotaSimulado(velocidade_kmh=0)


def test_geometria_vai_da_origem_ate_a_estacao():
    rota = ProvedorRotaSimulado().calcular(PAULISTA, SE)
    assert rota.geometria[0] == (PAULISTA.latitude, PAULISTA.longitude)
    assert rota.geometria[-1] == pytest.approx((SE.latitude, SE.longitude))
    assert len(rota.geometria) >= 2


def test_mesmo_ponto_da_distancia_e_tempo_zero():
    rota = ProvedorRotaSimulado().calcular(SE, SE)
    assert (rota.distancia_metros, rota.tempo_estimado_segundos) == (0, 0)


# --- Mapas e a troca de provedor ----------------------------------------------------
class ProvedorFalso(ProvedorRota):
    def __init__(self):
        self.pedidos = []

    def calcular(self, origem, destino):
        self.pedidos.append((origem, destino))
        return Rota(distancia_metros=123.0, tempo_estimado_segundos=45, geometria=[(0.0, 0.0), (1.0, 1.0)])


def test_mapas_rota_usa_o_provedor_recebido():
    falso = ProvedorFalso()
    estacao = _estacao()
    rota = Mapas(falso).rota(PAULISTA, estacao)
    assert rota.distancia_metros == 123.0
    assert falso.pedidos == [(PAULISTA, Geolocalizacao(estacao.latitude, estacao.longitude))]


def test_trocar_o_provedor_nao_muda_o_mapas_nem_a_rota_da_api():
    estacao = _estacao()
    mapas.definir_provedor_rota(ProvedorFalso())
    r = TestClient(app).get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": 0, "lng": 0})
    assert r.status_code == 200
    assert r.json() == {"distancia_metros": 123.0, "tempo_estimado_segundos": 45,
                        "geometria": [[0.0, 0.0], [1.0, 1.0]]}


# --- Service (ConsultaEstacoes) e rota da API -----------------------------------------
def test_service_devolve_a_rota():
    estacao = _estacao()
    rota = disponibilidade.rota_ate_estacao(PAULISTA.latitude, PAULISTA.longitude, estacao.id)
    assert 2_400 < rota.distancia_metros < 2_700 and rota.tempo_estimado_segundos > 0


@pytest.mark.parametrize("status", [StatusEstacao.BLOQUEADA, StatusEstacao.EM_MANUTENCAO])
def test_estacao_nao_operacional_e_409(status):
    estacao = _estacao(status=status)
    with pytest.raises(HTTPException) as erro:
        disponibilidade.rota_ate_estacao(PAULISTA.latitude, PAULISTA.longitude, estacao.id)
    assert erro.value.status_code == 409


def test_rota_da_api_codigos():
    estacao = _estacao()
    api = TestClient(app)
    ok = api.get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": PAULISTA.latitude, "lng": PAULISTA.longitude})
    assert ok.status_code == 200
    assert set(ok.json()) == {"distancia_metros", "tempo_estimado_segundos", "geometria"}
    assert api.get("/webclient/estacoes/999/rota", params={"lat": 0, "lng": 0}).status_code == 404
    assert api.get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": 91, "lng": 0}).status_code == 400
    assert api.get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": 0, "lng": -181}).status_code == 400
    assert api.get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": 0}).status_code == 422  # falta lng
    estacao.set_status(StatusEstacao.BLOQUEADA)
    assert api.get(f"/webclient/estacoes/{estacao.id}/rota", params={"lat": 0, "lng": 0}).status_code == 409


def test_estacao_lotada_ainda_oferece_rota():
    estacao = estacao_service.criar_estacao(EstacaoCreate(nome="Cheia", endereco="Rua", latitude=0,
                                                          longitude=0, capacidade_total=1))
    from dominio.bicicleta import service as bicicleta_service
    from dominio.bicicleta.schemas import BicicletaCreate
    bicicleta_service.cadastrar_bicicleta(BicicletaCreate(estacao_id=estacao.id))
    assert disponibilidade.rota_ate_estacao(0.001, 0, estacao.id).distancia_metros > 0
