"""
servicos_tecnicos/banco_de_dados/repository_cartao.py
-----------------------------------------------------------
Cartões (métodos de pagamento tokenizados). Nunca guarda número completo de
cartão nem CVV, só o que o tokenizador devolve (token, bandeira, últimos 4
dígitos).

Desde a [C15] o cartão pertence ao `Usuario` (`Usuario.cartoes` é a única
fonte): este repositório não tem coleção própria, ele delega para o dono,
achado pelo e-mail. `id_cartao` é gerado ao vincular ([A23]).

`RepositorioCartaoMemoria` implementa a interface `RepositorioCartao`
([A13]). As funções de módulo continuam existindo como fachada da instância
padrão (`padrao`).
"""

from typing import Optional

from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.banco_de_dados.enums import TipoPagamento
from servicos_tecnicos.banco_de_dados.repositorios import RepositorioCartao
from dominio.pagamento.cartao import Cartao


class RepositorioCartaoMemoria(RepositorioCartao):

    @staticmethod
    def _dono(email_usuario: str):
        return memoria.usuarios.get(email_usuario)

    def add_cartao(self, email_usuario: str, cartao: Cartao) -> Cartao:
        dono = self._dono(email_usuario)
        if dono is None:
            raise ValueError("Usuário não cadastrado: o cartão precisa de um dono")
        if cartao.id_cartao is None:
            cartao.id_cartao = memoria.proximo_id("cartoes")
        dono.adicionar_cartao(cartao)  # idempotente: não duplica
        return cartao

    def list_cartoes(self, email_usuario: str) -> list[Cartao]:
        dono = self._dono(email_usuario)
        return list(dono.cartoes) if dono is not None else []

    def remover_cartao(self, email_usuario: str, cartao: Cartao) -> None:
        dono = self._dono(email_usuario)
        if dono is not None:
            dono.remover_cartao(cartao)

    def get_cartao(self, email_usuario: str, token: str) -> Optional[Cartao]:
        return next((c for c in self.list_cartoes(email_usuario) if c.token == token), None)

    def get_credito_by_email(self, email_usuario: str) -> Optional[Cartao]:
        """O cartão de crédito do usuário, ou None (quem escolhe é o Usuario)."""
        dono = self._dono(email_usuario)
        return dono.cartao_de_credito() if dono is not None else None

    def get_debito_by_email(self, email_usuario: str) -> Optional[Cartao]:
        """O cartão de débito do usuário, ou None."""
        return next(
            (c for c in self.list_cartoes(email_usuario) if c.tipo == TipoPagamento.CARTAO_DEBITO),
            None,
        )

    def list_all(self) -> list[Cartao]:
        return [c for usuario in memoria.usuarios.values() for c in usuario.cartoes]

    def salvar(self, cartao: Cartao) -> Cartao:
        """Atualiza um cartão já vinculado (achado pelo token). Em memória o
        objeto vive na lista do dono: um objeto novo com o mesmo token toma o
        lugar do antigo. Para vincular um cartão novo use `add_cartao`."""
        for usuario in memoria.usuarios.values():
            for i, c in enumerate(usuario.cartoes):
                if c.token == cartao.token:
                    usuario.cartoes[i] = cartao
                    return cartao
        raise ValueError("Cartão não vinculado a nenhum usuário; use add_cartao")


padrao = RepositorioCartaoMemoria()


# --- Fachada de módulo (assinaturas de sempre) ---------------------------
def add_cartao(email_usuario: str, cartao: Cartao) -> Cartao:
    return padrao.add_cartao(email_usuario, cartao)


def list_cartoes(email_usuario: str) -> list[Cartao]:
    return padrao.list_cartoes(email_usuario)


def remover_cartao(email_usuario: str, cartao: Cartao) -> None:
    padrao.remover_cartao(email_usuario, cartao)


def get_cartao(email_usuario: str, token: str) -> Optional[Cartao]:
    return padrao.get_cartao(email_usuario, token)


def get_credito_by_email(email_usuario: str) -> Optional[Cartao]:
    """Retorna o cartão de crédito do usuário, ou None se não houver."""
    return padrao.get_credito_by_email(email_usuario)


def get_debito_by_email(email_usuario: str) -> Optional[Cartao]:
    """Retorna o cartão de débito do usuário, ou None se não houver."""
    return padrao.get_debito_by_email(email_usuario)


def list_all() -> list[Cartao]:
    return padrao.list_all()


def salvar(cartao: Cartao) -> Cartao:
    return padrao.salvar(cartao)
