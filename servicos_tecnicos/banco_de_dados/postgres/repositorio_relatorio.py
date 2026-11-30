"""
servicos_tecnicos/banco_de_dados/postgres/repositorio_relatorio.py
--------------------------------------------------------------------
Fonte PostgreSQL dos números do relatório analítico ([A19]): cada número é
uma consulta agregada (SUM, count, GROUP BY, EXTRACT(hour ...)); nenhuma
soma em Python sobre as linhas. Mesmos filtros da versão em memória
(repository_relatorio.py):

- período: dia de Brasília (AT TIME ZONE 'America/Sao_Paulo') entre inicio e
  fim, inclusivos; sem data = sem limite;
- estação: corrida pela estação de origem; pacote fica fora do filtro;
  avaria, ociosidade e frota pela estação atual da bicicleta;
- frota por status e avarias pendentes: retrato do momento (sem período).
"""

from sqlalchemy import text

from dominio.relatorio.relatorio_analitico import ContagemPorHora, NumerosDoPeriodo
from dominio.tempo import FUSO_LOCAL
from servicos_tecnicos.banco_de_dados.enums import StatusBicicleta
from servicos_tecnicos.banco_de_dados.postgres.conexao import unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioRelatorio

_FUSO = FUSO_LOCAL.key  # America/Sao_Paulo


def _periodo(coluna: str) -> str:
    dia = f"({coluna} AT TIME ZONE '{_FUSO}')::date"
    return (f"(CAST(:inicio AS date) IS NULL OR {dia} >= CAST(:inicio AS date)) "
            f"AND (CAST(:fim AS date) IS NULL OR {dia} <= CAST(:fim AS date))")


def _estacao(coluna: str) -> str:
    return f"(CAST(:estacao AS integer) IS NULL OR {coluna} = CAST(:estacao AS integer))"


RECEITA = f"""
SELECT
  COALESCE(SUM(p.valor) FILTER (
    WHERE p.locacao_id IS NOT NULL AND {_estacao('l.estacao_origem_id')}), 0) AS corridas,
  COALESCE(SUM(p.valor) FILTER (
    WHERE p.pacote_id IS NOT NULL AND CAST(:estacao AS integer) IS NULL), 0) AS pacotes
FROM pagamento p
LEFT JOIN locacao l ON l.id = p.locacao_id
WHERE p.status = 'APROVADO' AND {_periodo('p.data_hora')}
"""

TOTAL_LOCACOES = f"""
SELECT count(*) FROM locacao
WHERE {_periodo('data_hora_inicio')} AND {_estacao('estacao_origem_id')}
"""

OCIOSIDADE = f"""
SELECT
  count(*) AS total,
  count(*) FILTER (WHERE NOT EXISTS (
    SELECT 1 FROM locacao l
    WHERE l.bicicleta_id = b.id AND {_periodo('l.data_hora_inicio')}
  )) AS ociosas
FROM bicicleta b
WHERE {_estacao('b.estacao_id')}
"""

AVARIAS = f"""
SELECT
  count(*) FILTER (WHERE {_periodo('a.data_hora')}) AS no_periodo,
  count(*) FILTER (WHERE a.status = 'PENDENTE') AS pendentes
FROM reporte_avaria a
JOIN bicicleta b ON b.id = a.bicicleta_id
WHERE {_estacao('b.estacao_id')}
"""

POR_HORA = f"""
SELECT l.estacao_origem_id AS estacao_id, e.nome AS estacao_nome,
       EXTRACT(HOUR FROM l.data_hora_inicio AT TIME ZONE '{_FUSO}')::int AS hora,
       count(*) AS locacoes
FROM locacao l
JOIN estacao e ON e.id = l.estacao_origem_id
WHERE {_periodo('l.data_hora_inicio')} AND {_estacao('l.estacao_origem_id')}
GROUP BY l.estacao_origem_id, e.nome, hora
ORDER BY l.estacao_origem_id, hora
"""

FROTA = f"""
SELECT status, count(*) FROM bicicleta
WHERE {_estacao('estacao_id')}
GROUP BY status
"""


class RepositorioRelatorioPostgres(RepositorioRelatorio):
    def numeros(self, inicio, fim, estacao_id) -> NumerosDoPeriodo:
        params = {"inicio": inicio, "fim": fim, "estacao": estacao_id}
        with unidade_de_trabalho() as c:
            receita = c.execute(text(RECEITA), params).one()
            total_locacoes = c.execute(text(TOTAL_LOCACOES), params).scalar_one()
            ociosidade = c.execute(text(OCIOSIDADE), params).one()
            avarias = c.execute(text(AVARIAS), params).one()
            por_hora = c.execute(text(POR_HORA), params).all()
            frota = dict(c.execute(text(FROTA), params).all())
        return NumerosDoPeriodo(
            receita_corridas=receita.corridas,
            receita_pacotes=receita.pacotes,
            total_locacoes=total_locacoes,
            bicicletas_total=ociosidade.total,
            bicicletas_ociosas=ociosidade.ociosas,
            total_avarias=avarias.no_periodo,
            locacoes_por_hora=[
                ContagemPorHora(l.estacao_id, l.estacao_nome, l.hora, l.locacoes) for l in por_hora
            ],
            frota_por_status={str(s): frota.get(str(s), 0) for s in StatusBicicleta},
            avarias_pendentes=avarias.pendentes,
        )
