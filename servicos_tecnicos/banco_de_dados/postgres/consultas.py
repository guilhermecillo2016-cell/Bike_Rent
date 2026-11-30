"""
servicos_tecnicos/banco_de_dados/postgres/consultas.py
--------------------------------------------------------
Provedor PostgreSQL dos atributos derivados ([A21]): cada coleção é um
`SELECT … LIMIT/OFFSET` sobre os ids (e `count(*)` para contar), sem trazer o
histórico inteiro; só os itens da página viram objetos, pelo repositório
dono deles.

Relações com consulta SQL: as que leem tabelas que já existem no PostgreSQL.
As demais usam o provedor em memória enquanto a tabela delas não existe
(locacao e reporte_avaria: [B19]).
"""

from typing import Callable, Optional

from sqlalchemy import func, select

from dominio.consultas import ColecaoConsultavel, ProvedorDeConsultas
from servicos_tecnicos.banco_de_dados.postgres.conexao import unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.postgres.tabelas import (
    redistribuicao_frota as t_redistribuicao,
    redistribuicao_item as t_item,
)


class ColecaoSQL(ColecaoConsultavel):
    """`ids`: SELECT de uma coluna de id já filtrado; `ordem`: a coluna."""

    def __init__(self, ids, ordem, carregar: Callable[[int], object]):
        self._ids, self._ordem, self._carregar = ids, ordem, carregar

    def contar(self) -> int:
        with unidade_de_trabalho() as c:
            return c.execute(select(func.count()).select_from(self._ids.subquery())).scalar_one()

    def listar(self, limite: Optional[int] = None, deslocamento: int = 0) -> list:
        consulta = self._ids.order_by(self._ordem).offset(deslocamento)
        if limite is not None:
            consulta = consulta.limit(limite)
        with unidade_de_trabalho() as c:
            ids = c.execute(consulta).scalars().all()
        return [self._carregar(i) for i in ids]


class ConsultasPostgres(ProvedorDeConsultas):
    def __init__(self, redistribuicoes, reserva: ProvedorDeConsultas):
        """`redistribuicoes`: repositório PostgreSQL de RedistribuicaoFrota;
        `reserva`: provedor das relações que ainda não estão no banco."""
        self._reserva = reserva
        carregar = redistribuicoes.get_by_id
        self._sql: dict[str, Callable[[object], ColecaoConsultavel]] = {
            "Estacao.redistribuicoes_origem": lambda e: ColecaoSQL(
                select(t_redistribuicao.c.id).where(t_redistribuicao.c.estacao_origem_id == e.id),
                t_redistribuicao.c.id, carregar,
            ),
            "Estacao.redistribuicoes_destino": lambda e: ColecaoSQL(
                select(t_redistribuicao.c.id).where(t_redistribuicao.c.estacao_destino_id == e.id),
                t_redistribuicao.c.id, carregar,
            ),
            "Usuario.redistribuicoes": lambda u: ColecaoSQL(
                select(t_redistribuicao.c.id).where(t_redistribuicao.c.operador_id == u.id_usuario),
                t_redistribuicao.c.id, carregar,
            ),
            "Bicicleta.redistribuicoes": lambda b: ColecaoSQL(
                select(t_item.c.redistribuicao_id).where(t_item.c.bicicleta_id == b.id),
                t_item.c.redistribuicao_id, carregar,
            ),
        }

    def colecao(self, dono, relacao: str) -> ColecaoConsultavel:
        consulta = self._sql.get(relacao)
        return consulta(dono) if consulta is not None else self._reserva.colecao(dono, relacao)
