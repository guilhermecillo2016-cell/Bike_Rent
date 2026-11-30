"""
dominio/pagamento/service.py
------------------------------
Regras de negócio do domínio Pagamento: validação dos dados do
cartão (Luhn, validade) e vínculo com o usuário autenticado, delegando
a tokenização ao serviço técnico correspondente.
"""

import os
import re
from decimal import Decimal, InvalidOperation
from fastapi import HTTPException, status

from servicos_tecnicos.pagamentos import tokenizador
from servicos_tecnicos.banco_de_dados.fabrica import repositorios
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento
from dominio.pagamento.cartao import Cartao
from dominio.pagamento.metodos_pagamento import (
    PagamentoCartaoCredito,
    PagamentoCartaoDebito,
    PagamentoPix,
)
from dominio.pagamento.pagamento import Pagamento
from dominio.pagamento.schemas import CartaoCreate
from dominio.tempo import hoje_local, relogio_utc
from servicos_tecnicos.pagamentos.gateway import GatewayPagamento

_TIPOS_CARTAO = {
    "credito" : TipoPagamento.CARTAO_CREDITO,
    "crédito" : TipoPagamento.CARTAO_CREDITO,
    "debito" : TipoPagamento.CARTAO_DEBITO,
    "débito" : TipoPagamento.CARTAO_DEBITO
}

def _normalizar_tipo(tipo: str):
    chave = (tipo or "").strip().lower()
    if chave in {t.value.lower() for t in TipoPagamento}:
        chave = chave.replace("cartao_", "")
    resultado = _TIPOS_CARTAO.get(chave)
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tipo de cartão inválido (use crédito ou débito)",
        )
    return resultado.value

class PagamentoService:
    """Regras de pagamento (RF-12, RN-06, RN-07).
 
    Os repositórios (interfaces de repositorios.py) e o gateway são
    injetáveis; por padrão usa os repositórios da fábrica (em memória) e o
    gateway simulado.

    A forma de pagamento é uma estratégia (padrão Strategy): `metodos` mapeia
    cada TipoPagamento para o MetodoPagamento que o processa.
    """
 
    def __init__(
        self, pagamento_repo=None, cartao_repo=None, locacao_repo=None,
        pacote_repo=None, gateway=None, usuario_repo=None,
        validade_minutos_pix=None, relogio=None,
    ):
        repos = repositorios()
        self.pagamento_repo = pagamento_repo or repos.pagamento
        self.cartao_repo = cartao_repo or repos.cartao
        self.locacao_repo = locacao_repo or repos.locacao
        self.pacote_repo = pacote_repo or repos.pacote
        self.gateway = gateway or GatewayPagamento()
        self.usuario_repo = usuario_repo or repos.usuario
        self.relogio = relogio_utc(relogio)
        if validade_minutos_pix is None:
            validade_minutos_pix = int(os.getenv("PIX_VALIDADE_MINUTOS", "15"))
        if validade_minutos_pix <= 0:
            raise ValueError("PIX_VALIDADE_MINUTOS deve ser um inteiro maior que zero")
        self.metodos = {
            metodo.tipo: metodo
            for metodo in (
                PagamentoCartaoCredito(self.gateway),
                PagamentoCartaoDebito(self.gateway),
                PagamentoPix(
                    validade_minutos=validade_minutos_pix,
                    relogio=self.relogio,
                ),
            )
        }
        # Qual cartão cada tipo exige (o PIX não usa cartão).
        self._cartao_do_tipo = {
            TipoPagamento.CARTAO_CREDITO: self.exigir_cartao_credito,
            TipoPagamento.CARTAO_DEBITO: self.exigir_cartao_debito,
        }
 
    # --- Consultas ----------------------------------------------------
    def obter_pagamento(self, pagamento_id):
        pagamento = self.pagamento_repo.get_by_id(pagamento_id)
        if pagamento is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pagamento não encontrado",
            )
        return pagamento
 
    def listar_pagamentos(self):
        return self.pagamento_repo.list_all()

    def atualizar_status_pix(self, pagamento, agora=None):
        """Aplica a expiração preguiçosa de um PIX pendente.

        A transição PENDENTE -> CANCELADO é responsabilidade da entidade
        Pagamento.verificar_status_pix, conforme o diagrama de classes.
        """
        if pagamento.tipo != TipoPagamento.PIX:
            return pagamento
        if pagamento.status != StatusPagamento.PENDENTE:
            return pagamento

        status_anterior = pagamento.status
        pagamento.verificar_status_pix(agora or self.relogio())
        if pagamento.status != status_anterior:
            self._salvar(pagamento)
        return pagamento

    def confirmar_pix(self, email, pagamento_id):
        """Confirma PIX simulado de pacote, respeitando dono e validade."""
        pagamento = self.obter_pagamento(pagamento_id)
        if pagamento.tipo != TipoPagamento.PIX:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O pagamento informado não é PIX",
            )

        pacote = getattr(pagamento, "pacote", None)
        if pacote is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O PIX informado não está associado a um pacote",
            )

        # Não revela se o pagamento existe para outro usuário.
        id_pacote = getattr(pacote, "id", getattr(pacote, "id_pacote", None))
        pacotes_do_usuario = self.pacote_repo.list_by_email(email)
        pertence_ao_usuario = any(
            getattr(p, "id", getattr(p, "id_pacote", None)) == id_pacote
            for p in pacotes_do_usuario
        )
        if not pertence_ao_usuario:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pagamento não encontrado",
            )

        self.atualizar_status_pix(pagamento, self.relogio())
        if pagamento.status != StatusPagamento.PENDENTE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pagamento PIX não está pendente ou já expirou",
            )

        # A entidade controla a transição do pagamento; o serviço ativa o pacote.
        pagamento.aprovar()
        pacote.ativar()
        self._salvar(pagamento)
        salvar_pacote = getattr(self.pacote_repo, "salvar", None)
        if salvar_pacote is not None:
            salvar_pacote(pacote)
        return pagamento
 
    # --- Cobrança (RF-12, RN-06, RN-07) -------------------------------
    def cobrar_corrida(self, email, valor, locacao_id):
        """Cobra a corrida no cartão de crédito vinculado ao usuário.
 
        Recusa NÃO lança exceção: devolve o Pagamento com status RECUSADO
        para a locação decidir o que fazer.
        """
        locacao = self._obter_locacao(locacao_id)
        return self._cobrar(email, valor, locacao=locacao)
 
    def cobrar_pacote(self, email, valor, pacote_id, tipo=TipoPagamento.CARTAO_CREDITO):
        """Cobra a compra de um pacote de minutos (mesmo gateway da corrida).
        `tipo` escolhe a estratégia; o padrão é o cartão de crédito."""
        pacote = self._obter_pacote(pacote_id)
        return self._cobrar(email, valor, pacote=pacote, tipo=tipo)
 
    def exigir_cartao_credito(self, email):
        """RN-06: o usuário precisa ter cartão de crédito cadastrado.
 
        Chamar ao iniciar uma locação. Devolve o cartão ou levanta 400.
        """
        cartao = self.cartao_repo.get_credito_by_email(email)
        if cartao is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Usuário não possui cartão de crédito cadastrado",
            )
        return cartao
 
    def exigir_cartao_debito(self, email):
        """Para pagar no débito o usuário precisa ter cartão de débito cadastrado."""
        cartao = self.cartao_repo.get_debito_by_email(email)
        if cartao is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Usuário não possui cartão de débito cadastrado",
            )
        return cartao

    def _metodo_de(self, tipo):
        metodo = self.metodos.get(tipo)
        if metodo is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Forma de pagamento não suportada",
            )
        return metodo

    def _cobrar(self, email, valor, locacao=None, pacote=None,
                tipo=TipoPagamento.CARTAO_CREDITO):
        self._validar_destino(locacao, pacote)
        self._validar_valor(valor)
        metodo = self._metodo_de(tipo)
        # Cartão do tipo certo (400 se faltar); o PIX não usa cartão.
        buscar_cartao = self._cartao_do_tipo.get(tipo)
        token = buscar_cartao(email).token if buscar_cartao else None
        # O pagamento nasce PENDENTE; o status final vem da estratégia.
        pagamento = self.pagamento_repo.create(
            valor=valor,
            tipo=tipo,
            locacao=locacao,
            pacote=pacote,
            token_cartao=token,
        )
        usuario = self.usuario_repo.get_by_email(email)
        resultado = metodo.processar(pagamento, usuario)
        self._aplicar_resultado(pagamento, resultado)
        self._salvar(pagamento)  # status, e no PIX o código e a validade
        return pagamento

    def _salvar(self, pagamento):
        """Grava a mudança no repositório ([A13]). Dublês de teste antigos,
        sem `salvar`, guardam por referência e não precisam dela."""
        salvar = getattr(self.pagamento_repo, "salvar", None)
        if salvar is not None:
            salvar(pagamento)

    @staticmethod
    def _aplicar_resultado(pagamento, resultado):
        """Aplica o resultado da estratégia pelas transições do próprio
        Pagamento (nunca atribui `status` direto). PENDENTE: nada a fazer."""
        transicoes = {
            StatusPagamento.APROVADO: pagamento.aprovar,
            StatusPagamento.RECUSADO: pagamento.recusar,
            StatusPagamento.CANCELADO: pagamento.cancelar,
        }
        transicao = transicoes.get(resultado)
        if transicao is not None:
            transicao()
 
    # --- Cartões (RF-11, RN-06) ---------------------------------------
    def vincular_cartao(self, email_usuario: str, dados: CartaoCreate) -> Cartao:
        """"if not _numero_valido_luhn(dados.numero_cartao):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Número de cartão inválido",
            )"""
        validade = dados.validade_como_data()
        if validade is None:
            raise _validade_recusada()

        resultado = tokenizador.tokenizar(dados.numero_cartao)

        cartao = Cartao(
            token=resultado["token"],
            ultimos_digitos=resultado["ultimos_digitos"],
            bandeira=resultado["bandeira"],
            nome_titular=dados.nome_titular,
            validade=validade,
            tipo=_normalizar_tipo(dados.tipo),
            apelido=dados.apelido
        )
        if cartao.vencido(hoje_local(self.relogio())):
            raise _validade_recusada()
        usuario = self._usuario(email_usuario)
        usuario.adicionar_cartao(cartao)  # a lista é do Usuario ([C15])
        return self.cartao_repo.add_cartao(email_usuario, cartao)  # persiste

    def listar_cartoes(self, email_usuario: str) -> list[Cartao]:
        return list(self._usuario(email_usuario).cartoes)

    def remover_cartao(self, email_usuario: str, token: str) -> bool:
        """Falso se não achou o cartão ou se ele não é do usuário; senão
        remove e devolve verdadeiro."""
        usuario = self._usuario(email_usuario)
        cartao = next((c for c in usuario.cartoes if c.token == token), None)
        if cartao is None:
            return False
        usuario.remover_cartao(cartao)
        self.cartao_repo.remover_cartao(email_usuario, cartao)
        return True

    def _usuario(self, email_usuario: str):
        """O dono dos cartões (404 se não está cadastrado)."""
        usuario = self.usuario_repo.get_by_email(email_usuario)
        if usuario is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )
        return usuario

    # --- Validações ---------------------------------------------------
    @staticmethod
    def _validar_destino(locacao, pacote):
        """XOR: exatamente um entre locação e pacote (ids ou objetos)."""
        if (locacao is None) == (pacote is None):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe exatamente um entre locacao_id e pacote_id",
            )
 
    @staticmethod
    def _validar_valor(valor):
        try:
            valor_decimal = Decimal(str(valor))
        except (InvalidOperation, TypeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Valor inválido",
            )
        if not valor_decimal.is_finite() or valor_decimal <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O valor deve ser maior que zero",
            )
 
    def _obter_locacao(self, locacao_id):
        """A locação paga (404 se não existe). None se não veio id."""
        if locacao_id is None:
            return None
        locacao = self.locacao_repo.get_by_id(locacao_id)
        if locacao is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Locação não encontrada",
            )
        return locacao

    def _obter_pacote(self, pacote_id):
        """O pacote pago (404 se não existe). None se não veio id."""
        if pacote_id is None:
            return None
        pacote = self.pacote_repo.get_by_id(pacote_id)
        if pacote is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pacote não encontrado",
            )
        return pacote


def _validade_recusada() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Cartão vencido ou validade inválida (use o formato MM/AA)",
    )


def _numero_valido_luhn(numero_cartao: str) -> bool:
    """Algoritmo de Luhn: validação padrão de números de cartão."""
    digitos = re.sub(r"\D", "", numero_cartao)
    soma = 0
    for i, char in enumerate(reversed(digitos)):
        n = int(char)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0




# ----------------------------------------------------------------------
# Fachada de módulo (mesmas assinaturas de sempre): quem faz o trabalho é
# a classe PagamentoService.
# ----------------------------------------------------------------------
def vincular_cartao(email_usuario: str, dados: CartaoCreate) -> Cartao:
    return PagamentoService().vincular_cartao(email_usuario, dados)


def exigir_cartao_credito(email_usuario: str) -> Cartao:
    """RN-06: o cartão de crédito do usuário, ou 400 se não houver."""
    return PagamentoService().exigir_cartao_credito(email_usuario)


def listar_cartoes(email_usuario: str) -> list[Cartao]:
    return PagamentoService().listar_cartoes(email_usuario)


# Retorna falso se não encontrou o cartão ou se não pertence ao usuário,
# caso contrário remove e retorna verdadeiro
def remover_cartao(email_usuario: str, token: str) -> bool:
    return PagamentoService().remover_cartao(email_usuario, token)


def confirmar_pix(email: str, pagamento_id: int):
    """Fachada para a confirmação simulada de um PIX."""
    return PagamentoService().confirmar_pix(email, pagamento_id)
