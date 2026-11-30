"""
servicos_tecnicos/banco_de_dados/postgres/repositorios_usuario.py
-------------------------------------------------------------------
Repositórios PostgreSQL de Usuario, Cartao, PacoteMinutos e Pagamento
([C16]), implementando as interfaces da [A13]. Só persistência.

Usam o mesmo mapa de identidade da frota ([A17]): cada linha vira um objeto
só. Carregar um usuário traz as listas guardadas dele (cartoes e pacotes) e,
de cada pacote, os pagamentos; os construtores do domínio é que põem cada
objeto na lista do pai ([A21]).

E-mail ou CPF repetido é recusado pelo banco (UNIQUE) e vira o mesmo 400 da
versão em memória, sem expor o SQLAlchemy ao domínio.
"""

from typing import Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from dominio.erros import RequisicaoInvalida
from dominio.pacote.pacote_minutos import PacoteMinutos
from dominio.pagamento.cartao import Cartao
from dominio.pagamento.pagamento import Pagamento
from dominio.tempo import como_utc
from dominio.usuario.usuario import Usuario
from servicos_tecnicos.banco_de_dados.enums import (
    PapelUsuario,
    StatusPagamento,
    TipoPagamento,
)
from servicos_tecnicos.banco_de_dados.postgres.conexao import unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.postgres.repositorios_frota import MapaDeIdentidade
from servicos_tecnicos.banco_de_dados.postgres.tabelas import (
    cartao as t_cartao,
    pacote_minutos as t_pacote,
    pagamento as t_pagamento,
    usuario as t_usuario,
)
from servicos_tecnicos.banco_de_dados.repositorios import (
    CORRIDA_OU_PACOTE,
    CPF_JA_CADASTRADO,
    EMAIL_JA_CADASTRADO,
    RepositorioCartao,
    RepositorioPacote,
    RepositorioPagamento,
    RepositorioUsuario,
)

# restrição UNIQUE violada -> mensagem da versão em memória (usuario_service)
_DUPLICADO = {
    "uq_usuario_email": EMAIL_JA_CADASTRADO,
    "uq_usuario_cpf": CPF_JA_CADASTRADO,
}


def _restricao(erro: IntegrityError):
    return getattr(getattr(erro.orig, "diag", None), "constraint_name", None)


class CarregadorDeUsuarios:
    """Monta Usuario (com cartões, pacotes e os pagamentos dos pacotes) a
    partir das linhas, registrando tudo no mapa de identidade."""

    def __init__(self, mapa: MapaDeIdentidade):
        self.mapa = mapa

    def usuario(self, condicao) -> Optional[Usuario]:
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_usuario).where(condicao)).first()
            if linha is None:
                return None
            if linha.id in self.mapa.usuarios:
                return self.mapa.usuarios[linha.id]
            cartoes = c.execute(
                select(t_cartao).where(t_cartao.c.usuario_id == linha.id).order_by(t_cartao.c.id)
            ).all()
            pacotes = c.execute(
                select(t_pacote).where(t_pacote.c.usuario_id == linha.id).order_by(t_pacote.c.id)
            ).all()
            pagamentos = c.execute(
                select(t_pagamento)
                .where(t_pagamento.c.pacote_id.in_([p.id for p in pacotes]))
                .order_by(t_pagamento.c.id)
            ).all() if pacotes else []

        usuario = Usuario(
            linha.nome, linha.email, linha.cpf, PapelUsuario(linha.papel),
            senha_hash=linha.senha_hash, telefone=linha.telefone,
            endereco=linha.endereco, id_usuario=linha.id,
        )
        self.mapa.usuarios[linha.id] = usuario
        for lc in cartoes:
            usuario.adicionar_cartao(self.cartao(lc))
        for lp in pacotes:
            pacote = PacoteMinutos(lp.minutos_totais, como_utc(lp.data_validade),
                                   usuario=usuario, id_pacote=lp.id)  # entra em usuario.pacotes
            pacote.minutos_restantes = lp.minutos_restantes
            pacote.ativo = lp.ativo
            self.mapa.pacotes[lp.id] = pacote
        for lg in pagamentos:
            if lg.id not in self.mapa.pagamentos:
                self.pagamento(lg, pacote=self.mapa.pacotes[lg.pacote_id])
        return usuario

    @staticmethod
    def cartao(linha) -> Cartao:
        return Cartao(
            token=linha.token, ultimos_digitos=linha.ultimos_digitos, bandeira=linha.bandeira,
            nome_titular=linha.nome_titular, validade=linha.validade, tipo=linha.tipo,
            apelido=linha.apelido, id_cartao=linha.id,
        )

    def pagamento(self, linha, locacao=None, pacote=None) -> Pagamento:
        """Reconstrói o pagamento (o construtor o põe na lista do pai)."""
        pagamento = Pagamento(
            linha.valor, TipoPagamento(linha.tipo), locacao=locacao, pacote=pacote,
            token_cartao=linha.token_cartao, qr_code_pix=linha.qr_code_pix,
            expira_em=linha.expira_em, id_pagamento=linha.id,
        )
        pagamento.status = StatusPagamento(linha.status)  # estado guardado
        pagamento.data_hora = como_utc(linha.data_hora)
        self.mapa.pagamentos[linha.id] = pagamento
        return pagamento


def _ids(consulta) -> list[int]:
    with unidade_de_trabalho() as c:
        return list(c.execute(consulta).scalars().all())


class RepositorioUsuarioPostgres(RepositorioUsuario):
    def __init__(self, carregador: CarregadorDeUsuarios):
        self._carregar = carregador

    def create(self, usuario: Usuario) -> Usuario:
        return self.salvar(usuario)

    def get_by_id(self, id_usuario: int) -> Optional[Usuario]:
        return self._carregar.mapa.usuarios.get(id_usuario) or self._carregar.usuario(
            t_usuario.c.id == id_usuario)

    def get_by_email(self, email: str) -> Optional[Usuario]:
        return self._carregar.usuario(t_usuario.c.email == email)

    def get_by_cpf(self, cpf: str) -> Optional[Usuario]:
        if not cpf:
            return None
        return self._carregar.usuario(t_usuario.c.cpf == cpf)

    def list_all(self) -> list[Usuario]:
        return [self.get_by_id(i) for i in _ids(select(t_usuario.c.id).order_by(t_usuario.c.id))]

    def salvar(self, usuario: Usuario) -> Usuario:
        valores = {
            "nome": usuario.nome, "email": usuario.email, "cpf": usuario.cpf,
            "telefone": usuario.telefone, "endereco": usuario.endereco,
            "senha_hash": usuario.senha_hash, "papel": PapelUsuario(usuario.papel).value,
        }
        try:
            with unidade_de_trabalho() as c:
                if usuario.id_usuario is None:
                    usuario.id_usuario = c.execute(
                        insert(t_usuario).values(**valores).returning(t_usuario.c.id)
                    ).scalar_one()
                else:
                    c.execute(update(t_usuario).where(t_usuario.c.id == usuario.id_usuario).values(**valores))
        except IntegrityError as erro:
            restricao = _restricao(erro)
            if restricao in _DUPLICADO:
                raise RequisicaoInvalida(_DUPLICADO[restricao]) from erro
            raise
        self._carregar.mapa.usuarios[usuario.id_usuario] = usuario
        return usuario


class RepositorioCartaoPostgres(RepositorioCartao):
    """Delega para o Usuario dono (Usuario.cartoes é a fonte, [C15])."""

    def __init__(self, usuarios: RepositorioUsuarioPostgres):
        self._usuarios = usuarios

    def _cartoes(self, email: str) -> list[Cartao]:
        dono = self._usuarios.get_by_email(email)
        return list(dono.cartoes) if dono is not None else []

    def add_cartao(self, email_usuario: str, cartao: Cartao) -> Cartao:
        dono = self._usuarios.get_by_email(email_usuario)
        if dono is None:
            raise ValueError("Usuário não cadastrado: o cartão precisa de um dono")
        with unidade_de_trabalho() as c:
            cartao.id_cartao = c.execute(
                insert(t_cartao).values(
                    token=cartao.token, ultimos_digitos=cartao.ultimos_digitos,
                    bandeira=cartao.bandeira, tipo=cartao.tipo, validade=cartao.validade,
                    nome_titular=cartao.nome_titular, apelido=cartao.apelido,
                    usuario_id=dono.id_usuario,
                ).returning(t_cartao.c.id)
            ).scalar_one()
        dono.adicionar_cartao(cartao)  # idempotente
        return cartao

    def list_cartoes(self, email_usuario: str) -> list[Cartao]:
        return self._cartoes(email_usuario)

    def get_cartao(self, email_usuario: str, token: str) -> Optional[Cartao]:
        return next((c for c in self._cartoes(email_usuario) if c.token == token), None)

    def remover_cartao(self, email_usuario: str, cartao: Cartao) -> None:
        with unidade_de_trabalho() as c:
            c.execute(delete(t_cartao).where(t_cartao.c.token == cartao.token))
        dono = self._usuarios.get_by_email(email_usuario)
        if dono is not None:
            dono.remover_cartao(cartao)

    def get_credito_by_email(self, email_usuario: str) -> Optional[Cartao]:
        dono = self._usuarios.get_by_email(email_usuario)
        return dono.cartao_de_credito() if dono is not None else None

    def get_debito_by_email(self, email_usuario: str) -> Optional[Cartao]:
        return next(
            (c for c in self._cartoes(email_usuario) if c.tipo == TipoPagamento.CARTAO_DEBITO), None
        )

    def list_all(self) -> list[Cartao]:
        donos = _ids(select(t_cartao.c.usuario_id).distinct())
        cartoes = [c for i in donos for c in self._usuarios.get_by_id(i).cartoes]
        return sorted(cartoes, key=lambda c: c.id_cartao)

    def salvar(self, cartao: Cartao) -> Cartao:
        """Atualiza um cartão já vinculado (achado pelo token)."""
        with unidade_de_trabalho() as c:
            dono_id = c.execute(
                select(t_cartao.c.usuario_id).where(t_cartao.c.token == cartao.token)
            ).scalar_one_or_none()
            if dono_id is None:
                raise ValueError("Cartão não vinculado a nenhum usuário; use add_cartao")
            c.execute(
                update(t_cartao).where(t_cartao.c.token == cartao.token).values(
                    ultimos_digitos=cartao.ultimos_digitos, bandeira=cartao.bandeira,
                    tipo=cartao.tipo, validade=cartao.validade,
                    nome_titular=cartao.nome_titular, apelido=cartao.apelido,
                )
            )
        dono = self._usuarios.get_by_id(dono_id)
        for i, c in enumerate(dono.cartoes):
            if c.token == cartao.token:
                dono.cartoes[i] = cartao
                if cartao.id_cartao is None:
                    cartao.id_cartao = c.id_cartao
        return cartao


class RepositorioPacotePostgres(RepositorioPacote):
    def __init__(self, carregador: CarregadorDeUsuarios, usuarios: RepositorioUsuarioPostgres):
        self._carregar, self._usuarios = carregador, usuarios

    def create(self, usuario: Usuario, minutos_totais: int, data_validade) -> PacoteMinutos:
        pacote = PacoteMinutos(minutos_totais, data_validade, usuario=usuario)  # entra em usuario.pacotes
        return self.salvar(pacote)

    def get_by_id(self, pacote_id: int) -> Optional[PacoteMinutos]:
        if pacote_id in self._carregar.mapa.pacotes:
            return self._carregar.mapa.pacotes[pacote_id]
        dono = _ids(select(t_pacote.c.usuario_id).where(t_pacote.c.id == pacote_id))
        if not dono:
            return None
        self._usuarios.get_by_id(dono[0])
        return self._carregar.mapa.pacotes.get(pacote_id)

    def list_by_email(self, usuario_email: str) -> list[PacoteMinutos]:
        dono = self._usuarios.get_by_email(usuario_email)
        return list(dono.pacotes) if dono is not None else []

    def list_all(self) -> list[PacoteMinutos]:
        return [self.get_by_id(i) for i in _ids(select(t_pacote.c.id).order_by(t_pacote.c.id))]

    def salvar(self, pacote: PacoteMinutos) -> PacoteMinutos:
        valores = {
            "minutos_totais": pacote.minutos_totais, "minutos_restantes": pacote.minutos_restantes,
            "data_validade": pacote.data_validade, "ativo": pacote.ativo,
            "usuario_id": pacote.usuario.id_usuario,
        }
        with unidade_de_trabalho() as c:
            if pacote.id_pacote is None:
                pacote.id_pacote = c.execute(
                    insert(t_pacote).values(**valores).returning(t_pacote.c.id)
                ).scalar_one()
            else:
                c.execute(update(t_pacote).where(t_pacote.c.id == pacote.id_pacote).values(**valores))
        self._carregar.mapa.pacotes[pacote.id_pacote] = pacote
        return pacote


class LocacaoNaoEncontrada(LookupError):
    """PAGAMENTO.LOCACAO_ID sem locação no repositório de locações."""


class RepositorioPagamentoPostgres(RepositorioPagamento):
    def __init__(self, carregador: CarregadorDeUsuarios, pacotes: RepositorioPacotePostgres):
        self._carregar, self._pacotes = carregador, pacotes

    def create(self, valor, tipo, locacao=None, pacote=None, token_cartao=None) -> Pagamento:
        pagamento = Pagamento(valor, tipo, locacao=locacao, pacote=pacote, token_cartao=token_cartao)
        return self.salvar(pagamento)

    def get_by_id(self, pagamento_id: int) -> Optional[Pagamento]:
        if pagamento_id in self._carregar.mapa.pagamentos:
            return self._carregar.mapa.pagamentos[pagamento_id]
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_pagamento).where(t_pagamento.c.id == pagamento_id)).first()
        if linha is None:
            return None
        if linha.pacote_id is not None:
            self._pacotes.get_by_id(linha.pacote_id)  # carrega o pacote com os pagamentos
            return self._carregar.mapa.pagamentos.get(pagamento_id)
        locacao = self._locacao(linha.locacao_id)  # a locação traz os pagamentos dela
        return self._carregar.mapa.pagamentos.get(pagamento_id) or self._carregar.pagamento(
            linha, locacao=locacao)

    def list_all(self) -> list[Pagamento]:
        return [self.get_by_id(i) for i in _ids(select(t_pagamento.c.id).order_by(t_pagamento.c.id))]

    def salvar(self, pagamento: Pagamento) -> Pagamento:
        valores = {
            "valor": pagamento.valor, "tipo": TipoPagamento(pagamento.tipo).value,
            "status": StatusPagamento(pagamento.status).value,
            "token_cartao": pagamento.token_cartao, "qr_code_pix": pagamento.qr_code_pix,
            "expira_em": pagamento.expira_em, "data_hora": pagamento.data_hora,
            "locacao_id": pagamento.locacao_id, "pacote_id": pagamento.pacote_id,
        }
        try:
            with unidade_de_trabalho() as c:
                if pagamento.id_pagamento is None:
                    pagamento.id_pagamento = c.execute(
                        insert(t_pagamento).values(**valores).returning(t_pagamento.c.id)
                    ).scalar_one()
                else:
                    c.execute(update(t_pagamento).where(t_pagamento.c.id == pagamento.id_pagamento).values(**valores))
        except IntegrityError as erro:
            if _restricao(erro) == "ck_pagamento_corrida_ou_pacote":
                raise RequisicaoInvalida(CORRIDA_OU_PACOTE) from erro  # mesmo 400 da memória
            raise
        self._carregar.mapa.pagamentos[pagamento.id_pagamento] = pagamento
        return pagamento

    @staticmethod
    def _locacao(locacao_id: int):
        from servicos_tecnicos.banco_de_dados.fabrica import repositorios

        locacao = repositorios().locacao.get_by_id(locacao_id)
        if locacao is None:
            raise LocacaoNaoEncontrada(f"Locação {locacao_id} não encontrada")
        return locacao
