"""
servicos_tecnicos/banco_de_dados/postgres/repositorio_redistribuicao.py
-------------------------------------------------------------------------
Repositório PostgreSQL de RedistribuicaoFrota ([A17]): a linha em
REDISTRIBUICAO_FROTA e um item por bicicleta do lote em REDISTRIBUICAO_ITEM
(tabela de associação, PK composta).

As estações e bicicletas vêm do mesmo mapa de identidade dos outros
repositórios. O operador é procurado pelo id no repositório de usuários em uso:
enquanto USUARIO não está no PostgreSQL ([C16]), os usuários ficam em memória
e somem quando a aplicação reinicia.
"""

from contextlib import contextmanager
from typing import Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from dominio.erros import ConflitoDeRegra

from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota
from dominio.tempo import como_utc
from servicos_tecnicos.banco_de_dados.postgres.conexao import ao_desfazer, unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.postgres.repositorios_frota import MapaDeIdentidade
from servicos_tecnicos.banco_de_dados.postgres.tabelas import (
    bicicleta as t_bicicleta,
    estacao as t_estacao,
    redistribuicao_frota as t_redistribuicao,
    redistribuicao_item as t_item,
)
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioRedistribuicao


class OperadorNaoEncontrado(LookupError):
    """OPERADOR_ID sem usuário correspondente no repositório de usuários."""


class RepositorioRedistribuicaoPostgres(RepositorioRedistribuicao):
    def __init__(self, mapa: MapaDeIdentidade):
        self._mapa = mapa

    @contextmanager
    def transacao(self, estacao_ids, bicicleta_ids):
        """Uma transação para a transferência inteira ([A18]).

        1. SELECT ... FOR UPDATE nas estações e nas bicicletas do lote, sempre
           em ordem de id (duas transferências não se travam mutuamente).
           Outra transferência que toque as mesmas linhas espera esta terminar.
        2. Relê essas linhas dentro da transação, para as regras da
           RedistribuicaoFrota valerem sobre o estado atual do banco.
        3. Commit no fim; qualquer erro desfaz tudo e os objetos voltam ao que
           está no banco. Violação de integridade vira 409, como na memória.
        """
        estacoes, bicicletas = sorted(set(estacao_ids)), sorted(set(bicicleta_ids))
        try:
            with unidade_de_trabalho() as c:
                ao_desfazer(self._mapa.recarregar_tudo)
                c.execute(
                    select(t_estacao.c.id).where(t_estacao.c.id.in_(estacoes))
                    .order_by(t_estacao.c.id).with_for_update()
                ).all()
                c.execute(
                    select(t_bicicleta.c.id).where(t_bicicleta.c.id.in_(bicicletas))
                    .order_by(t_bicicleta.c.id).with_for_update()
                ).all()
                self._mapa.recarregar(estacoes, bicicletas, conexao=c)
                yield
        except IntegrityError as erro:
            raise ConflitoDeRegra(
                "A redistribuição conflita com o estado atual da frota; nenhuma bicicleta foi movida"
            ) from erro

    def salvar(self, redistribuicao: RedistribuicaoFrota) -> RedistribuicaoFrota:
        operador_id = getattr(redistribuicao.operador, "id_usuario", None)
        if operador_id is None:
            raise ValueError("O operador precisa ter id_usuario (usuário salvo) para gravar a redistribuição")
        valores = {
            "data_hora": redistribuicao.data_hora,
            "operador_id": operador_id,
            "estacao_origem_id": redistribuicao.estacao_origem.id,
            "estacao_destino_id": redistribuicao.estacao_destino.id,
        }
        with unidade_de_trabalho() as c:
            if redistribuicao.id_redistribuicao is None:
                redistribuicao.id_redistribuicao = c.execute(
                    insert(t_redistribuicao).values(**valores).returning(t_redistribuicao.c.id)
                ).scalar_one()
            else:
                c.execute(
                    update(t_redistribuicao)
                    .where(t_redistribuicao.c.id == redistribuicao.id_redistribuicao)
                    .values(**valores)
                )
                c.execute(delete(t_item).where(t_item.c.redistribuicao_id == redistribuicao.id_redistribuicao))
            if redistribuicao.bicicletas:
                c.execute(
                    insert(t_item),
                    [
                        {"redistribuicao_id": redistribuicao.id_redistribuicao, "bicicleta_id": b.id}
                        for b in redistribuicao.bicicletas
                    ],
                )
        return redistribuicao

    def get_by_id(self, redistribuicao_id: int) -> Optional[RedistribuicaoFrota]:
        with unidade_de_trabalho() as c:
            linha = c.execute(
                select(t_redistribuicao).where(t_redistribuicao.c.id == redistribuicao_id)
            ).first()
            if linha is None:
                return None
            ids_bicicletas = c.execute(
                select(t_item.c.bicicleta_id)
                .where(t_item.c.redistribuicao_id == redistribuicao_id)
                .order_by(t_item.c.bicicleta_id)
            ).scalars().all()
        redistribuicao = RedistribuicaoFrota(
            self._operador(linha.operador_id),
            self._mapa.estacao(linha.estacao_origem_id),
            self._mapa.estacao(linha.estacao_destino_id),
            id_redistribuicao=linha.id,
        )
        # Reconstrução: a transferência já foi executada, então o objeto
        # recebe direto o que está guardado (sem repetir as regras do lote).
        redistribuicao.data_hora = como_utc(linha.data_hora)
        redistribuicao.bicicletas = [self._mapa.bicicleta(i) for i in ids_bicicletas]
        return redistribuicao

    def list_all(self) -> list[RedistribuicaoFrota]:
        with unidade_de_trabalho() as c:
            ids = c.execute(
                select(t_redistribuicao.c.id).order_by(t_redistribuicao.c.id)
            ).scalars().all()
        return [self.get_by_id(i) for i in ids]

    @staticmethod
    def _operador(operador_id: int):
        from servicos_tecnicos.banco_de_dados.fabrica import repositorios

        for usuario in repositorios().usuario.list_all():
            if usuario.id_usuario == operador_id:
                return usuario
        raise OperadorNaoEncontrado(
            f"Usuário {operador_id} não encontrado: a tabela USUARIO ainda não está "
            "no PostgreSQL ([C16]) e os usuários em memória somem ao reiniciar"
        )
