"""
servicos_tecnicos/banco_de_dados/postgres/repositorio_auditoria.py
--------------------------------------------------------------------
Repositório PostgreSQL de EventoAuditoria ([A17]). Eventos só são
acrescentados; cada leitura monta o objeto a partir da linha.
"""

from typing import Literal, Optional

from sqlalchemy import insert, select, update

from dominio.auditoria.evento_auditoria import EventoAuditoria
from dominio.tempo import agora, como_utc
from servicos_tecnicos.banco_de_dados.postgres.conexao import unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.postgres.tabelas import evento_auditoria as t_evento
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioAuditoria

_CAMPOS = ("data_hora", "usuario_email", "tipo_entidade", "entidade_id",
           "status_anterior", "status_novo")


def _evento(linha) -> EventoAuditoria:
    return EventoAuditoria(
        id=linha.id,
        data_hora=como_utc(linha.data_hora),
        usuario_email=linha.usuario_email,
        tipo_entidade=linha.tipo_entidade,
        entidade_id=linha.entidade_id,
        status_anterior=linha.status_anterior,
        status_novo=linha.status_novo,
    )


class RepositorioAuditoriaPostgres(RepositorioAuditoria):
    def create(
        self,
        usuario_email: str,
        tipo_entidade: Literal["BICICLETA", "ESTACAO"],
        entidade_id: int,
        status_anterior: str,
        status_novo: str,
    ) -> EventoAuditoria:
        evento = EventoAuditoria(
            id=None, data_hora=agora(), usuario_email=usuario_email,
            tipo_entidade=tipo_entidade, entidade_id=entidade_id,
            status_anterior=status_anterior, status_novo=status_novo,
        )
        return self.salvar(evento)

    def get_by_id(self, auditoria_id: int) -> Optional[EventoAuditoria]:
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_evento).where(t_evento.c.id == auditoria_id)).first()
        return None if linha is None else _evento(linha)

    def list_all(self) -> list[EventoAuditoria]:
        with unidade_de_trabalho() as c:
            linhas = c.execute(select(t_evento).order_by(t_evento.c.id)).all()
        return [_evento(l) for l in linhas]

    def salvar(self, evento: EventoAuditoria) -> EventoAuditoria:
        valores = {campo: getattr(evento, campo) for campo in _CAMPOS}
        with unidade_de_trabalho() as c:
            if evento.id is None:
                evento.id = c.execute(
                    insert(t_evento).values(**valores).returning(t_evento.c.id)
                ).scalar_one()
            else:
                c.execute(update(t_evento).where(t_evento.c.id == evento.id).values(**valores))
        return evento
