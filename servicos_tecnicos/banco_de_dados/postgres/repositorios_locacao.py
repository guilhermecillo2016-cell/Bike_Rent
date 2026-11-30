"""
servicos_tecnicos/banco_de_dados/postgres/repositorios_locacao.py
-------------------------------------------------------------------
Repositórios PostgreSQL de Locacao, ComprovanteViagem e ReporteAvaria
([B19]), implementando as interfaces da [A13]. Só persistência.

Mesmo mapa de identidade dos outros repositórios: a locação volta com os
objetos associados (usuário, bicicleta, estações) e com as listas guardadas
dela (pagamentos e comprovante, [A21]); quem põe cada filho na lista do pai
é o construtor do domínio.
"""

from typing import Optional

from sqlalchemy import insert, select, update

from dominio.avaria.reporte_avaria import ReporteAvaria
from dominio.comprovante.comprovante_viagem import ComprovanteViagem
from dominio.locacao.locacao import Locacao
from dominio.tempo import como_utc
from servicos_tecnicos.banco_de_dados.enums import StatusAvaria
from servicos_tecnicos.banco_de_dados.postgres.conexao import unidade_de_trabalho
from servicos_tecnicos.banco_de_dados.postgres.repositorios_usuario import (
    CarregadorDeUsuarios,
    RepositorioUsuarioPostgres,
)
from servicos_tecnicos.banco_de_dados.postgres.tabelas import (
    comprovante_viagem as t_comprovante,
    locacao as t_locacao,
    pagamento as t_pagamento,
    reporte_avaria as t_avaria,
    usuario as t_usuario,
)
from servicos_tecnicos.banco_de_dados.repositorios import (
    RepositorioAvaria,
    RepositorioComprovante,
    RepositorioLocacao,
)


def _ids(consulta) -> list[int]:
    with unidade_de_trabalho() as c:
        return list(c.execute(consulta).scalars().all())


class RepositorioLocacaoPostgres(RepositorioLocacao):
    def __init__(self, carregador: CarregadorDeUsuarios, usuarios: RepositorioUsuarioPostgres):
        self._carregar, self._usuarios = carregador, usuarios
        self._mapa = carregador.mapa

    # --- Linha -> objeto ----------------------------------------------------
    def get_by_id(self, locacao_id: int) -> Optional[Locacao]:
        if locacao_id in self._mapa.locacoes:
            return self._mapa.locacoes[locacao_id]
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_locacao).where(t_locacao.c.id == locacao_id)).first()
            if linha is None:
                return None
            pagamentos = c.execute(
                select(t_pagamento).where(t_pagamento.c.locacao_id == locacao_id).order_by(t_pagamento.c.id)
            ).all()
            comprovante = c.execute(
                select(t_comprovante).where(t_comprovante.c.locacao_id == locacao_id)
            ).first()

        locacao = Locacao(
            self._usuarios.get_by_id(linha.usuario_id),
            self._mapa.bicicleta(linha.bicicleta_id),
            self._mapa.estacao(linha.estacao_origem_id),
            data_hora_inicio=como_utc(linha.data_hora_inicio),
            id_locacao=linha.id,
        )
        locacao.estacao_destino = (
            self._mapa.estacao(linha.estacao_destino_id) if linha.estacao_destino_id else None
        )
        locacao.data_hora_fim = como_utc(linha.data_hora_fim)
        locacao.duracao_minutos = linha.duracao_minutos
        locacao.minutos_pacote = linha.minutos_pacote
        locacao.valor_total = linha.valor_total
        self._mapa.locacoes[linha.id] = locacao

        for lp in pagamentos:  # entram em locacao.pagamentos pelo construtor
            if lp.id not in self._mapa.pagamentos:
                self._carregar.pagamento(lp, locacao=locacao)
        if comprovante is not None and comprovante.id not in self._mapa.comprovantes:
            self._comprovante(comprovante, locacao)
        return locacao

    def _comprovante(self, linha, locacao: Locacao) -> ComprovanteViagem:
        pagamento = self._mapa.pagamentos.get(linha.pagamento_id) if linha.pagamento_id else None
        comprovante = ComprovanteViagem(locacao, pagamento, id_comprovante=linha.id)
        # reconstrução: o que foi emitido fica como foi guardado
        comprovante.data_emissao = como_utc(linha.data_emissao)
        comprovante.resumo_trajeto = linha.resumo_trajeto
        comprovante.tarifa_aplicada = linha.tarifa_aplicada
        self._mapa.comprovantes[linha.id] = comprovante
        return comprovante

    # --- Interface ----------------------------------------------------------
    def create(self, usuario, bicicleta, estacao_origem) -> Locacao:
        return self.salvar(Locacao(usuario, bicicleta, estacao_origem))

    def get_ativa_by_usuario(self, usuario_email: str) -> Optional[Locacao]:
        ids = _ids(
            select(t_locacao.c.id)
            .join(t_usuario, t_usuario.c.id == t_locacao.c.usuario_id)
            .where(t_usuario.c.email == usuario_email, t_locacao.c.data_hora_fim.is_(None))
            .order_by(t_locacao.c.id)
        )
        return self.get_by_id(ids[0]) if ids else None

    def list_all(self) -> list[Locacao]:
        return [self.get_by_id(i) for i in _ids(select(t_locacao.c.id).order_by(t_locacao.c.id))]

    def list_by_usuario(self, usuario, limite: int = 20, deslocamento: int = 0) -> list[Locacao]:
        """Só a página pedida vem do banco (ORDER BY ... LIMIT/OFFSET)."""
        ids = _ids(
            select(t_locacao.c.id)
            .where(t_locacao.c.usuario_id == usuario.id_usuario)
            .order_by(t_locacao.c.data_hora_inicio.desc(), t_locacao.c.id.desc())
            .limit(limite).offset(deslocamento)
        )
        return [self.get_by_id(i) for i in ids]

    def salvar(self, locacao: Locacao) -> Locacao:
        valores = {
            "data_hora_inicio": locacao.data_hora_inicio, "data_hora_fim": locacao.data_hora_fim,
            "minutos_pacote": locacao.minutos_pacote, "valor_total": locacao.valor_total,
            "duracao_minutos": locacao.duracao_minutos,
            "usuario_id": locacao.usuario.id_usuario, "bicicleta_id": locacao.bicicleta_id,
            "estacao_origem_id": locacao.estacao_origem_id,
            "estacao_destino_id": locacao.estacao_destino_id,
        }
        with unidade_de_trabalho() as c:
            if locacao.id_locacao is None:
                locacao.id_locacao = c.execute(
                    insert(t_locacao).values(**valores).returning(t_locacao.c.id)
                ).scalar_one()
            else:
                c.execute(update(t_locacao).where(t_locacao.c.id == locacao.id_locacao).values(**valores))
        self._mapa.locacoes[locacao.id_locacao] = locacao
        return locacao


class RepositorioComprovantePostgres(RepositorioComprovante):
    def __init__(self, locacoes: RepositorioLocacaoPostgres):
        self._locacoes = locacoes
        self._mapa = locacoes._mapa

    def create(self, locacao: Locacao, pagamento=None) -> ComprovanteViagem:
        return self.salvar(ComprovanteViagem(locacao, pagamento))  # entra em locacao.comprovante

    def get_by_id(self, comprovante_id: int) -> Optional[ComprovanteViagem]:
        if comprovante_id in self._mapa.comprovantes:
            return self._mapa.comprovantes[comprovante_id]
        locacao = _ids(select(t_comprovante.c.locacao_id).where(t_comprovante.c.id == comprovante_id))
        if not locacao:
            return None
        return self._locacoes.get_by_id(locacao[0]).comprovante

    def get_by_locacao(self, locacao_id: int) -> Optional[ComprovanteViagem]:
        locacao = self._locacoes.get_by_id(locacao_id)
        return locacao.comprovante if locacao is not None else None

    def list_all(self) -> list[ComprovanteViagem]:
        ids = _ids(select(t_comprovante.c.id).order_by(t_comprovante.c.id))
        return [self.get_by_id(i) for i in ids]

    def salvar(self, comprovante: ComprovanteViagem) -> ComprovanteViagem:
        valores = {
            "data_emissao": comprovante.data_emissao, "resumo_trajeto": comprovante.resumo_trajeto,
            "tarifa_aplicada": comprovante.tarifa_aplicada, "locacao_id": comprovante.locacao_id,
            "pagamento_id": comprovante.pagamento_id,
        }
        with unidade_de_trabalho() as c:
            if comprovante.id_comprovante is None:
                comprovante.id_comprovante = c.execute(
                    insert(t_comprovante).values(**valores).returning(t_comprovante.c.id)
                ).scalar_one()
            else:
                c.execute(update(t_comprovante).where(
                    t_comprovante.c.id == comprovante.id_comprovante).values(**valores))
        self._mapa.comprovantes[comprovante.id_comprovante] = comprovante
        return comprovante


class RepositorioAvariaPostgres(RepositorioAvaria):
    def __init__(self, carregador: CarregadorDeUsuarios, usuarios: RepositorioUsuarioPostgres):
        self._usuarios = usuarios
        self._mapa = carregador.mapa

    def create(self, bicicleta, usuario, descricao: str) -> ReporteAvaria:
        return self.salvar(ReporteAvaria(bicicleta, usuario, descricao))

    def get_by_id(self, avaria_id: int) -> Optional[ReporteAvaria]:
        if avaria_id in self._mapa.avarias:
            return self._mapa.avarias[avaria_id]
        with unidade_de_trabalho() as c:
            linha = c.execute(select(t_avaria).where(t_avaria.c.id == avaria_id)).first()
        if linha is None:
            return None
        avaria = ReporteAvaria(
            self._mapa.bicicleta(linha.bicicleta_id), self._usuarios.get_by_id(linha.usuario_id),
            linha.descricao, id_reporte=linha.id,
        )
        avaria.data_hora = como_utc(linha.data_hora)
        avaria.status = StatusAvaria(linha.status)
        self._mapa.avarias[linha.id] = avaria
        return avaria

    def list_by_bicicleta(self, bicicleta_id: int) -> list[ReporteAvaria]:
        ids = _ids(select(t_avaria.c.id).where(t_avaria.c.bicicleta_id == bicicleta_id).order_by(t_avaria.c.id))
        return [self.get_by_id(i) for i in ids]

    def list_all(self) -> list[ReporteAvaria]:
        return [self.get_by_id(i) for i in _ids(select(t_avaria.c.id).order_by(t_avaria.c.id))]

    def salvar(self, avaria: ReporteAvaria) -> ReporteAvaria:
        valores = {
            "descricao": avaria.descricao, "data_hora": avaria.data_hora,
            "status": StatusAvaria(avaria.status).value, "bicicleta_id": avaria.bicicleta_id,
            "usuario_id": avaria.usuario.id_usuario,
        }
        with unidade_de_trabalho() as c:
            if avaria.id_reporte is None:
                avaria.id_reporte = c.execute(
                    insert(t_avaria).values(**valores).returning(t_avaria.c.id)
                ).scalar_one()
            else:
                c.execute(update(t_avaria).where(t_avaria.c.id == avaria.id_reporte).values(**valores))
        self._mapa.avarias[avaria.id_reporte] = avaria
        return avaria
