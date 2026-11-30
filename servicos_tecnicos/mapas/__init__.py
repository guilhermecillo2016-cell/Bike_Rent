"""
servicos_tecnicos/mapas
------------------------
Stub para o serviço técnico "Mapas" do diagrama de arquitetura.
Futuramente: geocodificação de endereço, cálculo de distância/rota
entre estações, usado pelos domínios Estacao e Geolocalizacao.
"""
from servicos_tecnicos.mapas.mapas import Mapas, definir_provedor_rota, estacoes_mais_proximas, rota
from servicos_tecnicos.mapas.rota import ProvedorRota, ProvedorRotaSimulado, Rota