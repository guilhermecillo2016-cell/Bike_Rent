"""
dominio/redistribuicao/service.py
-----------------------------------
Caso de uso da HU 1 ([A8]): o operador de campo move um lote de
bicicletas entre estações. O service é fino: busca os objetos, deixa a
`RedistribuicaoFrota` aplicar as regras e mover, e depois salva o que mudou.

Mover de estação não muda o status da bicicleta (continua DISPONIVEL), então
não gera EventoAuditoria; o registro de quem moveu, quando, de onde, para
onde e quais bicicletas é a própria redistribuição.
"""

from typing import Optional

from dominio.erros import RecursoNaoEncontrado
from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota
from dominio.redistribuicao.schemas import RedistribuicaoPublic
from servicos_tecnicos.banco_de_dados.fabrica import Repositorios, repositorios


class RedistribuicaoService:
    def __init__(self, repos: Optional[Repositorios] = None):
        self._repos = repos

    @property
    def repos(self) -> Repositorios:
        return self._repos or repositorios()

    def redistribuir(self, operador, estacao_origem_id: int, estacao_destino_id: int,
                     bicicleta_ids: list[int]) -> RedistribuicaoFrota:
        """404 se alguma estação ou bicicleta não existe; 400/409 conforme a
        regra violada. Tudo ou nada ([A18]): conferir, mover e gravar
        acontecem numa única transação; se algo falhar, nada fica gravado."""
        with self.repos.redistribuicao.transacao(
            [estacao_origem_id, estacao_destino_id], bicicleta_ids
        ):
            redistribuicao = RedistribuicaoFrota(
                operador,
                self._estacao(estacao_origem_id),
                self._estacao(estacao_destino_id),
            )
            for bicicleta_id in bicicleta_ids:
                redistribuicao.adicionarBicicleta(self._bicicleta(bicicleta_id))
            redistribuicao.executarTransferencia()

            self.repos.estacao.salvar(redistribuicao.estacao_origem)
            self.repos.estacao.salvar(redistribuicao.estacao_destino)
            for bicicleta in redistribuicao.bicicletas:
                self.repos.bicicleta.salvar(bicicleta)
            return self.repos.redistribuicao.salvar(redistribuicao)

    def listar(self) -> list[RedistribuicaoFrota]:
        """Histórico, mais recentes primeiro."""
        return sorted(
            self.repos.redistribuicao.list_all(),
            key=lambda r: (r.data_hora, r.id_redistribuicao),
            reverse=True,
        )

    @staticmethod
    def to_public(redistribuicao: RedistribuicaoFrota) -> RedistribuicaoPublic:
        return RedistribuicaoPublic(
            id=redistribuicao.id_redistribuicao,
            data_hora=redistribuicao.data_hora,
            operador_email=redistribuicao.operador.email,
            estacao_origem_id=redistribuicao.estacao_origem.id,
            estacao_destino_id=redistribuicao.estacao_destino.id,
            bicicleta_ids=[b.id for b in redistribuicao.bicicletas],
        )

    # --- Internos -----------------------------------------------------------
    def _estacao(self, estacao_id: int):
        estacao = self.repos.estacao.get_by_id(estacao_id)
        if estacao is None:
            raise RecursoNaoEncontrado(f"Estação {estacao_id} não encontrada")
        return estacao

    def _bicicleta(self, bicicleta_id: int):
        bicicleta = self.repos.bicicleta.get_by_id(bicicleta_id)
        if bicicleta is None:
            raise RecursoNaoEncontrado(f"Bicicleta {bicicleta_id} não encontrada")
        return bicicleta


# --- Fachada de módulo (como os outros services) ----------------------------
def redistribuir(operador, estacao_origem_id, estacao_destino_id, bicicleta_ids):
    return RedistribuicaoService().redistribuir(
        operador, estacao_origem_id, estacao_destino_id, bicicleta_ids
    )


def listar() -> list[RedistribuicaoFrota]:
    return RedistribuicaoService().listar()


def to_public(redistribuicao: RedistribuicaoFrota) -> RedistribuicaoPublic:
    return RedistribuicaoService.to_public(redistribuicao)
