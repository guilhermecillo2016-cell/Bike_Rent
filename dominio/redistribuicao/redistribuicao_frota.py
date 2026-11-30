"""
dominio/redistribuicao/redistribuicao_frota.py
------------------------------------------------
Classe `RedistribuicaoFrota` do diagrama de classes (HU 1, RF-16, RN-10):
o operador de campo leva um lote de bicicletas de uma estação para outra.

Construtor do diagrama: RedistribuicaoFrota(operador, origem, destino).
Métodos do diagrama: adicionarBicicleta(b) e executarTransferencia().

A própria classe guarda as regras do lote. `executarTransferencia()` confere
tudo antes de mover a primeira bicicleta: se algo falhar, nenhuma sai do
lugar. A movimentação usa os métodos da `Estacao` (`remover_bicicleta` e
`alocar_bicicleta`), que são os donos da associação com as bicicletas.
Não há cobrança (RN-10).
"""

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from dominio.erros import ConflitoDeRegra, RequisicaoInvalida
from dominio.tempo import agora
from servicos_tecnicos.banco_de_dados.enums import StatusEstacao

if TYPE_CHECKING:
    from dominio.bicicleta.bicicleta import Bicicleta
    from dominio.estacao.estacao import Estacao
    from dominio.usuario.usuario import Usuario


class RedistribuicaoFrota:
    def __init__(
        self,
        operador: "Usuario",
        origem: "Estacao",
        destino: "Estacao",
        *,
        id_redistribuicao: Optional[int] = None,
    ):
        if origem is destino:
            raise RequisicaoInvalida("A origem e o destino precisam ser estações diferentes")
        self.id_redistribuicao = id_redistribuicao
        # Quando a transferência foi executada (None enquanto não foi).
        self.data_hora: Optional[datetime] = None
        self.operador = operador
        self.estacao_origem = origem
        self.estacao_destino = destino
        self.bicicletas: list["Bicicleta"] = []

    def __repr__(self) -> str:
        return (
            f"RedistribuicaoFrota(id_redistribuicao={self.id_redistribuicao!r}, "
            f"origem={self.estacao_origem.id!r}, destino={self.estacao_destino.id!r}, "
            f"bicicletas={[b.id for b in self.bicicletas]!r})"
        )

    @property
    def id(self) -> Optional[int]:
        return self.id_redistribuicao

    @property
    def executada(self) -> bool:
        return self.data_hora is not None

    def adicionarBicicleta(self, b: "Bicicleta") -> None:
        """Põe a bicicleta no lote. 400 se repetida; 409 se o lote já foi
        executado ou se a bicicleta não pode ser movida (ver `_exigir_movel`)."""
        self._exigir_nao_executada()
        if any(x is b for x in self.bicicletas):
            raise RequisicaoInvalida(f"A bicicleta {b.id} está repetida no lote")
        self._exigir_movel(b)
        self.bicicletas.append(b)

    def executarTransferencia(self) -> None:
        """Move o lote inteiro ou nenhuma bicicleta (409 explicando o motivo)."""
        self._exigir_nao_executada()
        if not self.bicicletas:
            raise RequisicaoInvalida("Informe ao menos uma bicicleta")
        # Tudo é conferido antes da primeira bicicleta sair da origem.
        for b in self.bicicletas:
            self._exigir_movel(b)
        if self.estacao_origem.status != StatusEstacao.OPERACIONAL:
            raise ConflitoDeRegra("A estação de origem não está operacional")
        if self.estacao_destino.status != StatusEstacao.OPERACIONAL:
            raise ConflitoDeRegra("A estação de destino não está operacional")
        if self.estacao_destino.vagas_disponiveis < len(self.bicicletas):
            raise ConflitoDeRegra(
                f"A estação de destino tem {self.estacao_destino.vagas_disponiveis} "
                f"vaga(s) para um lote de {len(self.bicicletas)} bicicleta(s)"
            )

        for b in self.bicicletas:
            self.estacao_origem.remover_bicicleta(b)
            self.estacao_destino.alocar_bicicleta(b)
        self.data_hora = agora()

    # --- Internos -----------------------------------------------------------
    def _exigir_nao_executada(self) -> None:
        if self.executada:
            raise ConflitoDeRegra("Esta redistribuição já foi executada")

    def _exigir_movel(self, b: "Bicicleta") -> None:
        """Só sai da origem a bicicleta que está nela e DISPONIVEL (quem diz
        se está disponível é o estado da bicicleta, padrão State)."""
        if b.estacao is not self.estacao_origem:
            raise ConflitoDeRegra(f"A bicicleta {b.id} não está na estação de origem")
        if not b.apta_para_locacao():
            raise ConflitoDeRegra(
                f"A bicicleta {b.id} não está DISPONIVEL (status {b.status})"
            )
