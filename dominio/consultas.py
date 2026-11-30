"""
dominio/consultas.py
----------------------
Atributos derivados do diagrama (os que têm "/" no nome, [A21]):
`/locacoes`, `/reportes_avaria`, `/redistribuicoes` etc. Não são listas
guardadas na classe: cada um é uma `ColecaoConsultavel`, uma consulta com
`contar()` e `listar(limite, deslocamento)`, que não carrega o histórico
inteiro.

Quem responde as consultas é um `ProvedorDeConsultas` registrado pela
camada de persistência (memória ou PostgreSQL) com `definir_provedor`. O
domínio só conhece este contrato; não importa repositório nem banco.
"""

from abc import ABC, abstractmethod
from typing import Generic, Optional, TypeVar

T = TypeVar("T")


class ColecaoConsultavel(ABC, Generic[T]):
    """Coleção derivada, lida sob demanda e em páginas."""

    @abstractmethod
    def contar(self) -> int:
        """Quantos itens a coleção tem."""

    @abstractmethod
    def listar(self, limite: Optional[int] = None, deslocamento: int = 0) -> list[T]:
        """Até `limite` itens (todos se None), pulando os `deslocamento`
        primeiros, em ordem de id (do mais antigo para o mais recente)."""


class ProvedorDeConsultas(ABC):
    """Fornece a coleção derivada `relacao` do objeto `dono`.

    Relações (nome da classe + atributo do diagrama, sem a barra):
    Usuario.locacoes, Usuario.reportes_avaria, Usuario.redistribuicoes,
    Estacao.locacoes_origem, Estacao.locacoes_destino,
    Estacao.redistribuicoes_origem, Estacao.redistribuicoes_destino,
    Bicicleta.locacoes, Bicicleta.reportes_avaria, Bicicleta.redistribuicoes.
    """

    @abstractmethod
    def colecao(self, dono, relacao: str) -> ColecaoConsultavel: ...


_provedor: Optional[ProvedorDeConsultas] = None


def definir_provedor(provedor: Optional[ProvedorDeConsultas]) -> None:
    global _provedor
    _provedor = provedor


def colecao(dono, relacao: str) -> ColecaoConsultavel:
    """Usado pelas propriedades derivadas das classes de domínio."""
    if _provedor is None:
        raise RuntimeError(
            "Nenhum provedor de consultas registrado (a fábrica de repositórios registra um)"
        )
    return _provedor.colecao(dono, relacao)
