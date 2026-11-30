"""
tests/test_relatorio_analitico.py
-----------------------------------
[A19] Classe RelatorioAnalitico do diagrama (RelatorioAnalitico(inicio, fim)
e consolidar_metricas()) sobre um repositório de relatório em memória ou
PostgreSQL (consultas agregadas). O mesmo cenário dá o mesmo relatório nas
duas implementações, com e sem filtros.
"""

import dataclasses
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException

from dominio.avaria.reporte_avaria import ReporteAvaria
from dominio.relatorio import service as relatorio_service
from dominio.relatorio.relatorio_analitico import (
    ContagemPorHora,
    FonteDeMetricas,
    NumerosDoPeriodo,
    RelatorioAnalitico,
)
from dominio.tempo import FUSO_LOCAL
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados import fabrica, memoria
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusAvaria,
    StatusBicicleta,
    StatusPagamento,
    TipoPagamento,
)

COLECOES = ("usuarios", "estacoes", "bicicletas", "locacoes", "pacotes", "avarias",
            "eventos_auditoria", "pagamentos", "comprovantes", "redistribuicoes",
            "redistribuicao_itens")


@pytest.fixture(autouse=True)
def _limpa():
    for nome in COLECOES:
        getattr(memoria, nome).clear()
    memoria._contadores.clear()
    fabrica.definir_repositorios(None)
    yield
    fabrica.definir_repositorios(None)
    for nome in COLECOES:
        getattr(memoria, nome).clear()


class FonteFixa(FonteDeMetricas):
    def __init__(self, numeros):
        self.n, self.pedidos = numeros, []

    def numeros(self, inicio, fim, estacao_id):
        self.pedidos.append((inicio, fim, estacao_id))
        return self.n


# --- A classe ----------------------------------------------------------------
def test_construtor_do_diagrama_e_atributos():
    r = RelatorioAnalitico(date(2026, 10, 1), date(2026, 10, 31))
    outro = RelatorioAnalitico(None, None)
    assert (r.inicio, r.fim) == (date(2026, 10, 1), date(2026, 10, 31))
    assert outro.id_relatorio == r.id_relatorio + 1
    assert r.data_geracao is None and r.receita_total == Decimal("0.00")
    assert (r.taxa_ociosidade, r.indice_quebras) == (0.0, 0.0)


def test_inicio_depois_do_fim_e_400():
    with pytest.raises(HTTPException) as erro:
        RelatorioAnalitico(date(2026, 10, 2), date(2026, 10, 1))
    assert erro.value.status_code == 400


def test_consolidar_metricas_aplica_as_regras_aos_numeros_da_fonte():
    fonte = FonteFixa(NumerosDoPeriodo(
        receita_corridas=Decimal("10.505"), receita_pacotes=Decimal("27"),
        total_locacoes=3, bicicletas_total=4, bicicletas_ociosas=1, total_avarias=1,
        locacoes_por_hora=[ContagemPorHora(1, "A", 18, 1), ContagemPorHora(1, "A", 7, 1),
                           ContagemPorHora(2, "B", 9, 1)],
        frota_por_status={"DISPONIVEL": 4}, avarias_pendentes=1,
    ))
    r = RelatorioAnalitico(None, None, estacao_id=None, fonte=fonte)
    assert r.consolidar_metricas() is r
    assert fonte.pedidos == [(None, None, None)]
    assert r.receita_total == Decimal("37.51")
    assert (r.taxa_ociosidade, r.indice_quebras) == (0.25, 0.3333)
    assert [(p.estacao_id, p.hora_pico, p.total_locacoes) for p in r.horarios_pico] == [(1, 7, 2), (2, 9, 1)]
    assert r.data_geracao is not None


# --- Mesmo cenário nas duas implementações ------------------------------------
def _em(dia, hora, minuto=0):
    return datetime(2026, 10, dia, hora, minuto, tzinfo=FUSO_LOCAL)


def _montar_cenario(repos):
    """Duas estações, quatro bicicletas, corridas em dias e horas variados,
    pagamentos aprovados e recusados, um pacote, avarias pendente e resolvida.
    Usa só as interfaces dos repositórios (serve para memória e PostgreSQL)."""
    cid = repos.usuario.create(Usuario("Cid", "cid@x.com", "52998224725"))
    centro = repos.estacao.create("Centro", "Rua A", -27.6, -48.5, 10)
    praia = repos.estacao.create("Praia", "Rua B", -27.5, -48.4, 10)
    b1, b2, b3 = (repos.bicicleta.create(centro) for _ in range(3))
    b4 = repos.bicicleta.create(praia)

    def corrida(bike, origem, destino, inicio, valor, status):
        loc = repos.locacao.create(cid, bike, origem)
        loc.data_hora_inicio = inicio
        loc.encerrar_locacao(destino, agora=inicio + timedelta(minutes=10))
        loc.valor_total = Decimal(valor)
        repos.locacao.salvar(loc)
        p = repos.pagamento.create(Decimal(valor), TipoPagamento.CARTAO_CREDITO, locacao=loc)
        p.status, p.data_hora = status, inicio + timedelta(minutes=10)
        repos.pagamento.salvar(p)

    aprovado, recusado = StatusPagamento.APROVADO, StatusPagamento.RECUSADO
    corrida(b1, centro, centro, _em(1, 8, 10), "4.00", aprovado)
    corrida(b1, centro, centro, _em(1, 8, 40), "6.00", aprovado)
    corrida(b2, centro, centro, _em(1, 17, 5), "2.00", aprovado)
    corrida(b4, praia, praia, _em(2, 17, 30), "10.00", recusado)
    corrida(b4, praia, praia, _em(2, 17, 45), "5.00", aprovado)
    corrida(b4, praia, praia, _em(3, 23, 30), "3.00", aprovado)  # 02:30 UTC do dia 4

    pacote = repos.pacote.create(cid, 60, _em(30, 12))
    pp = repos.pagamento.create(Decimal("27.00"), TipoPagamento.PIX, pacote=pacote)
    pp.status, pp.data_hora = aprovado, _em(2, 10)
    repos.pagamento.salvar(pp)

    b3.set_status(StatusBicicleta.EM_MANUTENCAO)
    repos.bicicleta.salvar(b3)
    for bike, status, quando in ((b3, StatusAvaria.PENDENTE, _em(2, 9)),
                                 (b4, StatusAvaria.RESOLVIDO, _em(3, 9))):
        a = repos.avaria.create(bike, cid, "defeito")
        a.status, a.data_hora = status, quando
        repos.avaria.salvar(a)
    return centro, praia


FILTROS = [
    {},
    {"inicio": date(2026, 10, 1), "fim": date(2026, 10, 1)},
    {"inicio": date(2026, 10, 2)},
    {"fim": date(2026, 10, 2)},
    {"inicio": date(2026, 10, 3), "fim": date(2026, 10, 3)},
    {"estacao_id": 1},
    {"estacao_id": 2, "inicio": date(2026, 10, 2), "fim": date(2026, 10, 31)},
]


def _relatorios():
    return [relatorio_service.gerar_relatorio(**f).model_dump(exclude={"data_geracao"}) for f in FILTROS]


def test_memoria_e_postgres_dao_o_mesmo_relatorio(banco_teste):
    from sqlalchemy import text

    from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

    _montar_cenario(fabrica.repositorios())
    em_memoria = _relatorios()

    with banco_teste.begin() as c:
        c.execute(text(
            "TRUNCATE comprovante_viagem, reporte_avaria, pagamento, locacao, pacote_minutos, cartao, "
            "redistribuicao_item, redistribuicao_frota, evento_auditoria, bicicleta, estacao, usuario "
            "RESTART IDENTITY CASCADE"))
    repos = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())
    fabrica.definir_repositorios(repos)
    _montar_cenario(repos)
    no_postgres = _relatorios()

    assert no_postgres == em_memoria
    tudo = em_memoria[0]  # sanidade do cenário
    assert (tudo["receita_corridas"], tudo["receita_pacotes"], tudo["total_locacoes"]) == (20.0, 27.0, 6)
    assert tudo["frota_por_status"]["EM_MANUTENCAO"] == 1 and tudo["avarias_pendentes"] == 1
    assert em_memoria[4]["total_locacoes"] == 1  # 23:30 de Brasília fica no dia 3

    with banco_teste.begin() as c:
        c.execute(text(
            "TRUNCATE comprovante_viagem, reporte_avaria, pagamento, locacao, pacote_minutos, cartao, "
            "redistribuicao_item, redistribuicao_frota, evento_auditoria, bicicleta, estacao, usuario "
            "RESTART IDENTITY CASCADE"))


def test_postgres_nao_agrega_em_python(banco_teste, monkeypatch):
    """A fonte PostgreSQL não percorre os repositórios: só consultas SQL."""
    from servicos_tecnicos.banco_de_dados.postgres import repositorio_relatorio
    from servicos_tecnicos.banco_de_dados.postgres.repositorios import implementacoes

    repos = dataclasses.replace(fabrica.repositorios_em_memoria(), **implementacoes())

    def proibido(*_args, **_kwargs):
        raise AssertionError("agregação em Python sobre as linhas")

    for campo in ("locacao", "pagamento", "avaria", "bicicleta", "estacao"):
        monkeypatch.setattr(getattr(repos, campo), "list_all", proibido)
    fabrica.definir_repositorios(repos)
    numeros = repos.relatorio.numeros(None, None, None)
    assert isinstance(numeros, NumerosDoPeriodo)
    for sql in (repositorio_relatorio.RECEITA, repositorio_relatorio.POR_HORA, repositorio_relatorio.FROTA):
        assert "SUM(" in sql or "count(*)" in sql
    assert "GROUP BY" in repositorio_relatorio.POR_HORA and "EXTRACT(HOUR" in repositorio_relatorio.POR_HORA


def test_api_nao_muda_de_formato():
    from fastapi.testclient import TestClient

    from apresentacao import adminweb
    from main import app

    api = TestClient(app)
    api.post("/adminweb/register", json={"nome": "Ana", "email": "ana@x.com", "senha": "123456"},
             headers={"X-Admin-Secret": adminweb.ADMIN_SECRET})
    adm = {"Authorization": "Bearer " + api.post("/adminweb/login", data={
        "username": "ana@x.com", "password": "123456"}).json()["access_token"]}
    corpo = api.get("/adminweb/relatorios", headers=adm).json()
    assert set(corpo) == {
        "data_geracao", "inicio", "fim", "estacao_id", "receita_total", "receita_corridas",
        "receita_pacotes", "total_locacoes", "bicicletas_total", "bicicletas_ociosas",
        "taxa_ociosidade", "total_avarias", "indice_quebras", "horarios_pico",
        "frota_por_status", "avarias_pendentes",
    }
    assert isinstance(corpo["receita_total"], float)
