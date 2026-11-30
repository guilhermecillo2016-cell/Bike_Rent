"""
tests/test_relatorio_frota.py
-------------------------------
[C17] Relatório com o status de manutenção da frota (RN-11, RF-17):
contagem de bicicletas por status e avarias pendentes, com o filtro de
estação; o período não se aplica (retrato do momento).
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from apresentacao import adminweb
from dominio.avaria.reporte_avaria import ReporteAvaria
from dominio.relatorio import service as relatorio_service
from dominio.usuario.usuario import Usuario
from main import app
from servicos_tecnicos.banco_de_dados import (
    memoria,
    repository_avaria,
    repository_bicicleta,
    repository_estacao,
)
from servicos_tecnicos.banco_de_dados.enums import StatusAvaria, StatusBicicleta

COLECOES = ("usuarios", "estacoes", "bicicletas", "locacoes", "pacotes", "avarias",
            "eventos_auditoria", "pagamentos", "comprovantes")


@pytest.fixture(autouse=True)
def _limpa():
    for nome in COLECOES:
        getattr(memoria, nome).clear()
    memoria._contadores.clear()
    yield
    for nome in COLECOES:
        getattr(memoria, nome).clear()


def _frota():
    """Centro: 2 disponíveis, 1 em manutenção e 1 bloqueada; Praia: 1
    disponível; 1 bicicleta em uso (sem estação). Avarias: 2 pendentes (uma
    no Centro, uma na Praia), 1 em reparo e 1 resolvida."""
    centro = repository_estacao.create("Centro", "Rua A", 0, 0, 10)
    praia = repository_estacao.create("Praia", "Rua B", 0, 0, 10)
    status_centro = [StatusBicicleta.DISPONIVEL, StatusBicicleta.DISPONIVEL,
                     StatusBicicleta.EM_MANUTENCAO, StatusBicicleta.BLOQUEADA]
    bikes_centro = []
    for status in status_centro:
        b = repository_bicicleta.create(centro)
        b.set_status(status)
        bikes_centro.append(b)
    na_praia = repository_bicicleta.create(praia)
    em_uso = repository_bicicleta.create(None)
    em_uso.set_status(StatusBicicleta.EM_USO)

    cid = Usuario("Cid", "cid@x.com")
    for bike, status in ((bikes_centro[2], StatusAvaria.PENDENTE), (na_praia, StatusAvaria.PENDENTE),
                         (bikes_centro[3], StatusAvaria.EM_REPARO), (bikes_centro[0], StatusAvaria.RESOLVIDO)):
        avaria = ReporteAvaria(bike, cid, "defeito")
        avaria.status = status
        repository_avaria.padrao.salvar(avaria)
    return centro, praia


def test_frota_inteira_por_status_e_avarias_pendentes():
    _frota()
    r = relatorio_service.gerar_relatorio()
    assert r.frota_por_status == {"DISPONIVEL": 3, "EM_USO": 1, "EM_MANUTENCAO": 1, "BLOQUEADA": 1}
    assert r.avarias_pendentes == 2


def test_filtro_de_estacao_conta_so_as_bicicletas_que_estao_nela():
    centro, praia = _frota()
    r = relatorio_service.gerar_relatorio(estacao_id=centro.id)
    assert r.frota_por_status == {"DISPONIVEL": 2, "EM_USO": 0, "EM_MANUTENCAO": 1, "BLOQUEADA": 1}
    assert r.avarias_pendentes == 1
    r = relatorio_service.gerar_relatorio(estacao_id=praia.id)
    assert r.frota_por_status == {"DISPONIVEL": 1, "EM_USO": 0, "EM_MANUTENCAO": 0, "BLOQUEADA": 0}
    assert r.avarias_pendentes == 1


def test_periodo_nao_se_aplica_ao_retrato_da_frota():
    _frota()
    r = relatorio_service.gerar_relatorio(date(2020, 1, 1), date(2020, 1, 31))
    assert sum(r.frota_por_status.values()) == 6 and r.avarias_pendentes == 2


def test_sem_frota_todos_os_status_aparecem_zerados():
    r = relatorio_service.gerar_relatorio()
    assert r.frota_por_status == {"DISPONIVEL": 0, "EM_USO": 0, "EM_MANUTENCAO": 0, "BLOQUEADA": 0}
    assert r.avarias_pendentes == 0


def test_so_o_administrador_ve_o_relatorio_com_o_novo_bloco():
    _frota()
    api = TestClient(app)
    api.post("/adminweb/register", json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
             headers={"X-Admin-Secret": adminweb.ADMIN_SECRET})
    adm = {"Authorization": "Bearer " + api.post("/adminweb/login", data={
        "username": "ana@x.com", "password": "123456"}).json()["access_token"]}
    api.post("/adminweb/operadores", json={"nome": "Op", "email": "op@x.com", "senha": "123456"}, headers=adm)
    op = {"Authorization": "Bearer " + api.post("/adminweb/login", data={
        "username": "op@x.com", "password": "123456"}).json()["access_token"]}

    r = api.get("/adminweb/relatorios", headers=adm)
    assert r.status_code == 200
    assert r.json()["frota_por_status"]["DISPONIVEL"] == 3 and r.json()["avarias_pendentes"] == 2
    assert api.get("/adminweb/relatorios", headers=op).status_code == 403
