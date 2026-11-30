"""
servicos_tecnicos/banco_de_dados/repository_redistribuicao.py
----------------------------------------------------------------
Armazenamento em memória das redistribuições de frota ([A8]).

`RepositorioRedistribuicaoMemoria` implementa a interface
`RepositorioRedistribuicao` ([A13]). Além da redistribuição em si
(REDISTRIBUICAO_FROTA), `salvar` grava um item por bicicleta do lote em
`memoria.redistribuicao_itens`, que faz o papel da tabela de associação
REDISTRIBUICAO_ITEM (chave composta: redistribuição + bicicleta).
"""

from contextlib import nullcontext
from typing import Optional

from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioRedistribuicao
from dominio.redistribuicao.redistribuicao_frota import RedistribuicaoFrota


class RepositorioRedistribuicaoMemoria(memoria.ColecaoPorId, RepositorioRedistribuicao):
    colecao = "redistribuicoes"
    atributo_id = "id_redistribuicao"

    def salvar(self, redistribuicao: RedistribuicaoFrota) -> RedistribuicaoFrota:
        super().salvar(redistribuicao)
        id_ = redistribuicao.id_redistribuicao
        memoria.redistribuicao_itens.difference_update(
            {item for item in memoria.redistribuicao_itens if item[0] == id_}
        )
        memoria.redistribuicao_itens.update((id_, b.id) for b in redistribuicao.bicicletas)
        return redistribuicao

    def transacao(self, estacao_ids, bicicleta_ids):
        """Em memória não há o que desfazer: RedistribuicaoFrota confere tudo
        antes de mover a primeira bicicleta."""
        return nullcontext()


padrao = RepositorioRedistribuicaoMemoria()


# --- Fachada de módulo (mesmo padrão dos outros repositórios) --------------
def get_by_id(redistribuicao_id: int) -> Optional[RedistribuicaoFrota]:
    return padrao.get_by_id(redistribuicao_id)


def list_all() -> list[RedistribuicaoFrota]:
    return padrao.list_all()


def salvar(redistribuicao: RedistribuicaoFrota) -> RedistribuicaoFrota:
    return padrao.salvar(redistribuicao)
