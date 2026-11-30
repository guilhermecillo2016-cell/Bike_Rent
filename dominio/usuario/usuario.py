"""
dominio/usuario/usuario.py
----------------------------------
Classe `Usuario` do diagrama: ciclista, operador de campo ou administrador.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from dominio.tempo import agora as agora_utc, como_utc
from servicos_tecnicos.banco_de_dados import memoria
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario, TipoPagamento
from servicos_tecnicos.seguranca import conferir_senha, gerar_hash

if TYPE_CHECKING:
    from dominio.pagamento.cartao import Cartao


class Usuario:
    """`id_usuario` é dado pelo repositório ao salvar ([A23]); o e-mail
    continua sendo a chave de busca (login, cartões, pacotes).

    Construtor do diagrama: Usuario(nome, email, cpf, papel). A senha não faz
    parte dele: entra por `definir_senha()` (ou, para quem já tem o hash
    pronto, pelo parâmetro opcional `senha_hash`).

    `cartoes` é a única fonte dos cartões do usuário ([C15]), mantida por
    `adicionar_cartao` / `remover_cartao` (mesmo padrão de Estacao.bicicletas).
    """

    def __init__(
        self,
        nome: str,
        email: str,
        cpf: Optional[str] = None,
        papel: PapelUsuario = PapelUsuario.CICLISTA,
        *,
        senha_hash: Optional[str] = None,
        telefone: Optional[str] = None,
        endereco: Optional[str] = None,
        id_usuario: Optional[int] = None,
    ):
        self.id_usuario = id_usuario
        self.nome = nome
        self.email = email
        # cpf/telefone só existem para ciclistas; administrador não os possui
        self.cpf = cpf
        self.papel = papel
        self.senha_hash = senha_hash
        self.telefone = telefone
        self.endereco = endereco
        self.cartoes: list["Cartao"] = []

    def __repr__(self) -> str:
        return f"Usuario(nome={self.nome!r}, email={self.email!r}, papel={self.papel!r})"

    def definir_senha(self, senha_texto: str) -> None:
        """Guarda só o hash da senha, nunca o texto."""
        self.senha_hash = gerar_hash(senha_texto)

    def autenticar(self, senha: str) -> bool:
        """Confere a senha em texto contra o hash guardado."""
        if not self.senha_hash:
            return False
        return conferir_senha(senha, self.senha_hash)

    def get_papel(self) -> PapelUsuario:
        return self.papel

    # --- Cartões (lista guardada, [C15]) --------------------------------
    def adicionar_cartao(self, c: "Cartao") -> None:
        """Vincula o cartão (idempotente: o mesmo objeto não entra duas vezes)."""
        if not any(x is c for x in self.cartoes):
            self.cartoes.append(c)

    def remover_cartao(self, c: "Cartao") -> None:
        self.cartoes[:] = [x for x in self.cartoes if x is not c]

    def cartao_de_credito(self) -> Optional["Cartao"]:
        """O cartão de crédito do usuário (o primeiro vinculado), ou None."""
        return next((c for c in self.cartoes if c.tipo == TipoPagamento.CARTAO_CREDITO), None)

    def possui_cartao_valido(self) -> bool:
        """RN-06: tem ao menos um cartão de crédito vinculado."""
        return self.cartao_de_credito() is not None

    def tem_pacote_minutos_ativo(self, agora: Optional[datetime] = None) -> bool:
        """Tem pacote ativo, com saldo e dentro da validade."""
        agora = como_utc(agora) or agora_utc()
        return any(
            p.usuario_email == self.email
            and p.ativo
            and p.minutos_restantes > 0
            and p.data_validade > agora
            for p in memoria.pacotes.values()
        )
