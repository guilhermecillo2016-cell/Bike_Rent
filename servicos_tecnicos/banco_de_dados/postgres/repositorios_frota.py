"""
servicos_tecnicos/banco_de_dados/postgres/repositorios_frota.py
-----------------------------------------------------------------
Repositórios PostgreSQL de Estacao e Bicicleta ([A17]), implementando as
interfaces da [A13]. Só persistência: as regras continuam nas classes.

Mapa de identidade
==================
Cada linha carregada vira UM objeto, reaproveitado enquanto a aplicação roda
(a mesma estação é sempre o mesmo objeto, como na versão em memória). Isso
mantém as associações do domínio: `Estacao.bicicletas` guarda os mesmos
objetos `Bicicleta` cujo `estacao` aponta de volta para ela.

- Carregar uma estação carrega as bicicletas dela (FK BICICLETA.ESTACAO_ID).
- Carregar uma bicicleta reconstrói o estado (padrão State) a partir da
  coluna STATUS: `Bicicleta(..., status=...)` usa `estado_de(status)`.
- `salvar()` grava na hora (dentro da unidade de trabalho em andamento, se
  houver). Se a transação for desfeita, `recarregar_tudo()` devolve aos
  objetos o que está no banco.
"""

import uuid
from typing import Optional

from sqlalchemy import insert, or_, select, true, update

from dominio.bicicleta.bicicleta import Bicicleta
from dominio.estacao.estacao import Estacao
from dominio.geolocalizacao.geolocalizacao import Geolocalizacao
from servicos_tecnicos.banco_de_dados.enums import StatusBicicleta, StatusEstacao
from servicos_tecnicos.banco_de_dados.postgres.conexao import (
    ao_desfazer,
    engine,
    unidade_de_trabalho,
)
from servicos_tecnicos.banco_de_dados.postgres.tabelas import bicicleta as t_bicicleta
from servicos_tecnicos.banco_de_dados.postgres.tabelas import estacao as t_estacao
from servicos_tecnicos.banco_de_dados.repositorios import (
    RepositorioBicicleta,
    RepositorioEstacao,
)


class MapaDeIdentidade:
    """id -> objeto de domínio, para estações e bicicletas."""

    def __init__(self):
        self.estacoes: dict[int, Estacao] = {}
        self.bicicletas: dict[int, Bicicleta] = {}

    # --- Carregar ---------------------------------------------------------
    def estacao(self, id_: int) -> Optional[Estacao]:
        if id_ in self.estacoes:
            return self.estacoes[id_]
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_estacao).where(t_estacao.c.id == id_)).first()
            if linha is None:
                return None
            linhas_b = c.execute(
                select(t_bicicleta)
                .where(t_bicicleta.c.estacao_id == id_)
                .order_by(t_bicicleta.c.id)
            ).all()
        estacao = self._nova_estacao(linha)
        for lb in linhas_b:
            self._estacionar(self.bicicletas.get(lb.id) or self._nova_bicicleta(lb), estacao)
        return estacao

    def bicicleta(self, id_: int) -> Optional[Bicicleta]:
        if id_ in self.bicicletas:
            return self.bicicletas[id_]
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_bicicleta).where(t_bicicleta.c.id == id_)).first()
        if linha is None:
            return None
        bicicleta = self._nova_bicicleta(linha)
        if linha.estacao_id is not None:
            self._estacionar(bicicleta, self.estacao(linha.estacao_id))
        return bicicleta

    # --- Recarregar depois de um rollback -----------------------------------
    def recarregar_tudo(self) -> None:
        """Devolve a todos os objetos carregados o que está no banco (mesmos
        objetos, sem perder a identidade). Objetos criados numa transação
        desfeita saem do mapa."""
        ids_e, ids_b = list(self.estacoes), list(self.bicicletas)
        condicoes = []
        if ids_b:
            condicoes.append(t_bicicleta.c.id.in_(ids_b))
        if ids_e:
            condicoes.append(t_bicicleta.c.estacao_id.in_(ids_e))
        with engine().connect() as c:
            linhas_e = {
                l.id: l for l in c.execute(select(t_estacao).where(t_estacao.c.id.in_(ids_e)))
            } if ids_e else {}
            linhas_b = c.execute(
                select(t_bicicleta).where(or_(*condicoes)).order_by(t_bicicleta.c.id)
            ).all() if condicoes else []

        for id_, estacao in list(self.estacoes.items()):
            linha = linhas_e.get(id_)
            if linha is None:
                del self.estacoes[id_]
                continue
            self._aplicar_estacao(estacao, linha)
            estacao.bicicletas.clear()

        presentes = {l.id for l in linhas_b}
        for id_ in set(ids_b) - presentes:
            del self.bicicletas[id_]
        fora_do_mapa = []
        for linha in linhas_b:
            bicicleta = self.bicicletas.get(linha.id) or self._nova_bicicleta(linha)
            self._aplicar_bicicleta(bicicleta, linha)
            bicicleta._sair_da_estacao()
            if linha.estacao_id in self.estacoes:
                self.estacoes[linha.estacao_id].adicionar_bicicleta(bicicleta)
            elif linha.estacao_id is not None:
                fora_do_mapa.append((bicicleta, linha.estacao_id))
        for bicicleta, estacao_id in fora_do_mapa:
            self._estacionar(bicicleta, self.estacao(estacao_id))

    # --- Linha -> objeto ----------------------------------------------------
    def _nova_estacao(self, linha) -> Estacao:
        estacao = Estacao(linha.id, linha.nome, linha.endereco, linha.capacidade_total)
        self._aplicar_estacao(estacao, linha)
        self.estacoes[linha.id] = estacao
        return estacao

    def _nova_bicicleta(self, linha) -> Bicicleta:
        bicicleta = Bicicleta(
            linha.id, linha.qr_code, StatusBicicleta(linha.status), linha.bloqueio_pendente
        )
        self.bicicletas[linha.id] = bicicleta
        return bicicleta

    @staticmethod
    def _aplicar_estacao(estacao: Estacao, linha) -> None:
        estacao.nome = linha.nome
        estacao.endereco = linha.endereco
        estacao.capacidade_total = linha.capacidade_total
        estacao.status = StatusEstacao(linha.status)
        estacao.localizacao = (
            Geolocalizacao(linha.latitude, linha.longitude)
            if linha.latitude is not None and linha.longitude is not None
            else None
        )

    @staticmethod
    def _aplicar_bicicleta(bicicleta: Bicicleta, linha) -> None:
        bicicleta.qr_code = linha.qr_code
        bicicleta.status = StatusBicicleta(linha.status)  # State reconstruído
        bicicleta.bloqueio_pendente = linha.bloqueio_pendente

    @staticmethod
    def _estacionar(bicicleta: Bicicleta, estacao: Estacao) -> None:
        """Põe a bicicleta na lista da estação (reconstrução, sem regra)."""
        if bicicleta.estacao is estacao:
            return
        if bicicleta.estacao is not None:
            antiga = bicicleta.estacao
            antiga.bicicletas[:] = [b for b in antiga.bicicletas if b is not bicicleta]
            bicicleta._sair_da_estacao()
        estacao.adicionar_bicicleta(bicicleta)


class RepositorioEstacaoPostgres(RepositorioEstacao):
    def __init__(self, mapa: MapaDeIdentidade):
        self._mapa = mapa

    def create(self, nome, endereco, latitude, longitude, capacidade_total) -> Estacao:
        estacao = Estacao(
            None, nome, endereco, capacidade_total,
            localizacao=Geolocalizacao(latitude, longitude),
        )
        return self.salvar(estacao)

    def get_by_id(self, estacao_id: int) -> Optional[Estacao]:
        return self._mapa.estacao(estacao_id)

    def list_all(self) -> list[Estacao]:
        with unidade_de_trabalho() as c:
            ids = c.execute(select(t_estacao.c.id).order_by(t_estacao.c.id)).scalars().all()
        return [self._mapa.estacao(i) for i in ids]

    def salvar(self, estacao: Estacao) -> Estacao:
        """Grava a estação e a lista `bicicletas` (fonte da verdade), que no
        banco é a FK BICICLETA.ESTACAO_ID."""
        valores = {
            "nome": estacao.nome,
            "endereco": estacao.endereco,
            "capacidade_total": estacao.capacidade_total,
            "status": StatusEstacao(estacao.status).value,
            "latitude": estacao.latitude,
            "longitude": estacao.longitude,
        }
        with unidade_de_trabalho() as c:
            ao_desfazer(self._mapa.recarregar_tudo)
            if estacao.id_estacao is None:
                estacao.id_estacao = c.execute(
                    insert(t_estacao).values(**valores).returning(t_estacao.c.id)
                ).scalar_one()
            else:
                c.execute(
                    update(t_estacao).where(t_estacao.c.id == estacao.id_estacao).values(**valores)
                )
            self._mapa.estacoes[estacao.id_estacao] = estacao

            aqui = [b.id for b in estacao.bicicletas if b.id is not None]
            c.execute(
                update(t_bicicleta)
                .where(
                    t_bicicleta.c.estacao_id == estacao.id_estacao,
                    t_bicicleta.c.id.not_in(aqui) if aqui else true(),
                )
                .values(estacao_id=None)
            )
            if aqui:
                c.execute(
                    update(t_bicicleta)
                    .where(t_bicicleta.c.id.in_(aqui))
                    .values(estacao_id=estacao.id_estacao)
                )
        return estacao


class RepositorioBicicletaPostgres(RepositorioBicicleta):
    def __init__(self, mapa: MapaDeIdentidade):
        self._mapa = mapa

    def _novo_qr_code(self) -> str:
        """Código aleatório e único (o banco também garante: UNIQUE)."""
        while True:
            qr_code = "BIKE-" + uuid.uuid4().hex[:12].upper()
            if self.get_by_qr(qr_code) is None:
                return qr_code

    def create(self, estacao: Optional[Estacao]) -> Bicicleta:
        """Cria a bicicleta já estacionada em `estacao` (ou solta, se None)."""
        bicicleta = Bicicleta(None, self._novo_qr_code())
        with unidade_de_trabalho():
            ao_desfazer(self._mapa.recarregar_tudo)
            if estacao is not None:
                estacao.adicionar_bicicleta(bicicleta)
            self.salvar(bicicleta)
        return bicicleta

    def get_by_id(self, bicicleta_id: int) -> Optional[Bicicleta]:
        return self._mapa.bicicleta(bicicleta_id)

    def get_by_qr(self, qr_code: str) -> Optional[Bicicleta]:
        with unidade_de_trabalho() as c:
            id_ = c.execute(
                select(t_bicicleta.c.id).where(t_bicicleta.c.qr_code == qr_code)
            ).scalar_one_or_none()
        return None if id_ is None else self._mapa.bicicleta(id_)

    def list_by_estacao(self, estacao_id: int) -> list[Bicicleta]:
        estacao = self._mapa.estacao(estacao_id)
        if estacao is None:
            return []
        return sorted(estacao.bicicletas, key=lambda b: b.id)

    def list_all(self) -> list[Bicicleta]:
        with unidade_de_trabalho() as c:
            ids = c.execute(select(t_bicicleta.c.id).order_by(t_bicicleta.c.id)).scalars().all()
        return [self._mapa.bicicleta(i) for i in ids]

    def salvar(self, bicicleta: Bicicleta) -> Bicicleta:
        valores = {
            "qr_code": bicicleta.qr_code,
            "status": StatusBicicleta(bicicleta.status).value,
            "bloqueio_pendente": bicicleta.bloqueio_pendente,
            "estacao_id": bicicleta.estacao_id,
        }
        with unidade_de_trabalho() as c:
            ao_desfazer(self._mapa.recarregar_tudo)
            if bicicleta.id_bicicleta is None:
                bicicleta.id_bicicleta = c.execute(
                    insert(t_bicicleta).values(**valores).returning(t_bicicleta.c.id)
                ).scalar_one()
            else:
                c.execute(
                    update(t_bicicleta)
                    .where(t_bicicleta.c.id == bicicleta.id_bicicleta)
                    .values(**valores)
                )
            self._mapa.bicicletas[bicicleta.id_bicicleta] = bicicleta
        return bicicleta
