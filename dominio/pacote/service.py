"""Regras do pacote de minutos (RF-10, RN-04, RN-05 e RN-07).

O pacote é criado inativo. Cartão aprovado ativa imediatamente; PIX fica
pendente e só ativa após confirmação. Pacotes vencidos/zerados são atualizados
sob demanda, assim como o vencimento de pagamentos PIX pendentes.
"""

from datetime import datetime, timedelta

from fastapi import HTTPException, status

from dominio.dinheiro import dinheiro
from dominio.pacote.schemas import ItemCatalogo, PacoteResponse
from dominio.pagamento.service import PagamentoService
from dominio.tempo import relogio_utc
from dominio.usuario import service as usuario_service
from servicos_tecnicos.banco_de_dados.fabrica import repositorios
from servicos_tecnicos.banco_de_dados.enums import StatusPagamento, TipoPagamento


CATALOGO_PACOTES: tuple[ItemCatalogo, ...] = (
    ItemCatalogo(id=1, minutos=30, preco=15.00, validade_dias=7),
    ItemCatalogo(id=2, minutos=60, preco=27.00, validade_dias=15),
    ItemCatalogo(id=3, minutos=120, preco=50.00, validade_dias=30),
)


class PacoteService:
    def __init__(self, pagamento_service, pacote_repo=None, relogio=None):
        self.pagamento_service = pagamento_service
        self.pacote_repo = pacote_repo or repositorios().pacote
        self.relogio = relogio_utc(relogio)

    def listar_catalogo(self):
        return list(CATALOGO_PACOTES)

    def comprar_pacote(
        self,
        email,
        item_id,
        tipo=TipoPagamento.CARTAO_CREDITO,
    ):
        """Cria um pacote e cobra usando a estratégia solicitada.

        Cartão aprovado ativa na hora. PIX permanece PENDENTE, com pacote
        inativo, até o endpoint simulado confirmar o pagamento.
        """
        item = self._obter_item(item_id)
        tipo = self._normalizar_tipo_pagamento(tipo)
        usuario = usuario_service.obter_usuario(email)
        self._exigir_cartao(email, tipo)  # RN-06: antes de criar o pacote

        validade = self.relogio() + timedelta(days=item.validade_dias)
        pacote = self.pacote_repo.create(usuario, item.minutos, validade)

        pagamento = self.pagamento_service.cobrar_pacote(
            email, dinheiro(item.preco), pacote.id, tipo=tipo
        )
        if pagamento.status == StatusPagamento.APROVADO:
            pacote.ativar()
            self._salvar(pacote)

        return pacote, pagamento

    def listar_pacotes(self, email):
        pacotes = self.pacote_repo.list_by_email(email)
        for pacote in pacotes:
            self._atualizar_situacao(pacote)
            pagamento = self._ultimo_pagamento_do_pacote(pacote)
            if pagamento is not None:
                self._atualizar_status_pagamento(pagamento)
        return pacotes

    def listar_pacotes_com_status(self, email):
        """Projeção de leitura usada pelo WebClient, incluindo o status do pagamento."""
        resultado = []
        for pacote in self.listar_pacotes(email):
            pagamento = self._ultimo_pagamento_do_pacote(pacote)
            status_pagamento = pagamento.status if pagamento is not None else None
            dto = PacoteResponse.model_validate(pacote)
            resultado.append(dto.model_copy(update={"pagamento_status": status_pagamento}))
        return resultado

    def obter_pagamento_do_pacote(self, email, pacote_id):
        """Retorna o pagamento do pacote somente se o pacote pertencer ao usuário."""
        pacote = self._obter_pacote_do_usuario(email, pacote_id)
        pagamento = self._ultimo_pagamento_do_pacote(pacote)
        if pagamento is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pagamento do pacote não encontrado",
            )
        self._atualizar_status_pagamento(pagamento)
        return pagamento

    # --- Contratos para a locação ([B4]/[B5]) -------------------------
    def saldo_minutos(self, email) -> int:
        return sum(p.minutos_restantes for p in self._pacotes_validos(email))

    def abater_minutos(self, email, minutos) -> int:
        if minutos < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minutos a abater não pode ser negativo",
            )
        restante = minutos
        for pacote in sorted(
            self._pacotes_validos(email), key=lambda p: (p.data_validade, p.id)
        ):
            if restante == 0:
                break
            restante -= pacote.consumir(restante, self.relogio())
            self._salvar(pacote)
        return minutos - restante

    # --- Internos -----------------------------------------------------
    @staticmethod
    def _obter_item(item_id):
        for item in CATALOGO_PACOTES:
            if item.id == item_id:
                return item
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item do catálogo não encontrado",
        )

    @staticmethod
    def _normalizar_tipo_pagamento(tipo):
        if isinstance(tipo, TipoPagamento):
            resultado = tipo
        else:
            try:
                resultado = TipoPagamento(str(tipo).strip().upper())
            except ValueError:
                resultado = None
        if resultado not in {
            TipoPagamento.CARTAO_CREDITO,
            TipoPagamento.CARTAO_DEBITO,
            TipoPagamento.PIX,
        }:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Método inválido. Use CARTAO_CREDITO, CARTAO_DEBITO ou PIX",
            )
        return resultado

    # Cartão que cada método exige; o PIX não usa cartão.
    _EXIGIR_CARTAO = {
        TipoPagamento.CARTAO_CREDITO: "exigir_cartao_credito",
        TipoPagamento.CARTAO_DEBITO: "exigir_cartao_debito",
    }

    def _exigir_cartao(self, email, tipo):
        """400 se faltar o cartão do tipo escolhido, sem criar pacote."""
        exigir = self._EXIGIR_CARTAO.get(tipo)
        if exigir is not None:
            getattr(self.pagamento_service, exigir)(email)

    def _obter_pacote_do_usuario(self, email, pacote_id):
        # list_by_email é o contrato de repositório já utilizado pelo serviço.
        for pacote in self.pacote_repo.list_by_email(email):
            if self._id_pacote(pacote) == pacote_id:
                return pacote
        # 404 também evita revelar a existência de pacote de outro usuário.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pacote não encontrado",
        )

    @staticmethod
    def _id_pacote(pacote):
        if pacote is None:
            return None
        return getattr(pacote, "id", getattr(pacote, "id_pacote", None))

    def _ultimo_pagamento_do_pacote(self, pacote):
        listar = getattr(self.pagamento_service, "listar_pagamentos", None)
        pagamentos = listar() if listar is not None else []
        id_pacote = self._id_pacote(pacote)
        associados = [
            pagamento
            for pagamento in pagamentos
            if getattr(pagamento, "pacote_id", None) == id_pacote
            or self._id_pacote(getattr(pagamento, "pacote", None)) == id_pacote
        ]
        if not associados:
            # O diagrama também modela PacoteMinutos.pagamentos; usa essa
            # associação quando o repositório não expõe o pagamento em list_all.
            associados = list(getattr(pacote, "pagamentos", []) or [])
        if not associados:
            return None
        return max(
            associados,
            key=lambda pagamento: getattr(
                pagamento, "id", getattr(pagamento, "id_pagamento", 0)
            ),
        )

    def _atualizar_status_pagamento(self, pagamento):
        atualizar = getattr(self.pagamento_service, "atualizar_status_pix", None)
        if atualizar is not None:
            atualizar(pagamento, self.relogio())
        elif (
            getattr(pagamento, "tipo", None) == TipoPagamento.PIX
            and pagamento.status == StatusPagamento.PENDENTE
        ):
            pagamento.verificar_status_pix(self.relogio())

    def _atualizar_situacao(self, pacote):
        antes = pacote.ativo
        pacote.atualizar_situacao(self.relogio())
        if pacote.ativo != antes:
            self._salvar(pacote)

    def _salvar(self, pacote):
        salvar = getattr(self.pacote_repo, "salvar", None)
        if salvar is not None:
            salvar(pacote)

    def _pacotes_validos(self, email):
        pacotes = self.pacote_repo.list_by_email(email)
        for pacote in pacotes:
            self._atualizar_situacao(pacote)
            pagamento = self._ultimo_pagamento_do_pacote(pacote)
            if pagamento is not None:
                self._atualizar_status_pagamento(pagamento)
        return [p for p in pacotes if p.ativo]


# Fachada em nível de módulo, preservando o padrão já usado pelo projeto.
def _servico() -> PacoteService:
    return PacoteService(PagamentoService())


def listar_catalogo():
    return _servico().listar_catalogo()


def comprar_pacote(email, item_id, tipo=TipoPagamento.CARTAO_CREDITO):
    return _servico().comprar_pacote(email, item_id, tipo)


def listar_pacotes(email):
    return _servico().listar_pacotes(email)


def listar_pacotes_com_status(email):
    return _servico().listar_pacotes_com_status(email)


def obter_pagamento_do_pacote(email, pacote_id):
    return _servico().obter_pagamento_do_pacote(email, pacote_id)


def saldo_minutos(email) -> int:
    return _servico().saldo_minutos(email)


def abater_minutos(email, minutos) -> int:
    return _servico().abater_minutos(email, minutos)
